import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.auction.ai_bidding_agent import (
    TEAM_BIDDING_STRATEGIES,
    estimate_expected_value_cr,
    recommend_players_for_team,
)
from app.auction.auction_repository import AuctionRepository
from app.auction.auction_schemas import (
    CategorySelectionRequest,
    CreateAuctionRoomRequest,
    UpdateAiSettingsRequest,
    UpdateRoomModeRequest,
)
from app.auction.category_classifier import (
    CATEGORY_TAXONOMY,
    SUBCATEGORY_TO_PARENT,
    VALID_CATEGORY_IDS,
    build_category_catalog,
    classify_player_categories,
    classify_player_full,
    parse_selected_categories_json,
    player_matches_selection,
)
from app.auction.auction_sets import MegaAuctionSetService
from app.auction.auction_validator import (
    generate_secure_token,
    hash_password,
    hash_token,
    validate_invite_access,
)
from app.auction.bidding_engine import BiddingEngine, _remaining_seconds, get_room_lock
from app.auction.chat_service import (
    clear_room_chat_rate_limits,
    serialize_chat_message,
)
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.models.db_models import (
    AiPlayerRankingModel,
    AuctionBidModel,
    AuctionChatMessageModel,
    AuctionParticipantModel,
    AuctionQueueModel,
    AuctionResultModel,
    AuctionRoomModel,
    AuctionSetModel,
    AuctionSetPlayerModel,
    PlayerModel,
    PlayerStatisticsModel,
    UserModel,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _norm_id(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _compute_base_price_fallback(p: PlayerModel) -> float:
    if p.base_price_cr and p.base_price_cr > 0:
        return float(p.base_price_cr)
    if p.impact_score >= 62 and p.matches >= 15:
        return 2.0
    if p.impact_score >= 52 and p.matches >= 10:
        return 1.5
    if p.impact_score >= 42:
        return 1.0
    return 0.5


def _serialize_queue_player(p: PlayerModel) -> Dict[str, Any]:
    base_cr = _compute_base_price_fallback(p)
    cat_info = classify_player_full(p)
    payload = {
        "player_id": p.player_id,
        "name": p.name,
        "full_name": p.full_name or p.name,
        "image_url": getattr(p, "image_url", None),
        "nationality": cat_info["nationality"],
        "nationality_group": cat_info["nationality_group"],
        "is_overseas": cat_info["is_overseas"],
        "capped_status": cat_info["capped_status"],
        "status_source": cat_info["status_source"],
        "age": p.age,
        "role": p.role,
        "display_role": cat_info["display_role"],
        "primary_category": cat_info["primary_category"],
        "subcategory": cat_info["subcategory"],
        "category_tags": cat_info["category_tags"],
        "previous_team": p.current_team or "IPL Pool",
        "matches": int(p.matches or 0),
        "runs": int(p.runs or 0),
        "batting_average": round(float(p.batting_average or 0.0), 1),
        "strike_rate": round(float(p.strike_rate or 0.0), 1),
        "wickets": int(p.wickets or 0),
        "economy": round(float(p.economy or 0.0), 2),
        "impact_score": round(float(p.impact_score or 0.0), 1),
        "recent_form_score": round(float(p.recent_form_score or 0.0), 1),
        "base_price_cr": base_cr,
    }
    payload["expected_value_cr"] = estimate_expected_value_cr(payload)
    return payload


class AuctionService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AuctionRepository(db)
        self.engine = BiddingEngine(db)

    def create_room(
        self, req: CreateAuctionRoomRequest, creator_user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        now = _utcnow()
        now_iso = now.isoformat()
        room_id = f"room-{generate_secure_token(6).lower()}"
        host_participant_id = f"p-{generate_secure_token(6).lower()}"

        raw_invite_token = generate_secure_token(24)
        invite_hash = hash_token(raw_invite_token)
        raw_session_token = generate_secure_token(24)
        session_hash = hash_token(raw_session_token)
        expires_at = (now + timedelta(hours=req.expire_hours)).isoformat()

        all_default_cats = [c["id"] for c in CATEGORY_TAXONOMY]
        if req.selected_categories is None and req.selected_subcategories is None:
            init_cats = list(all_default_cats)
            init_subs: List[str] = []
        else:
            init_cats = [c.strip() for c in (req.selected_categories or []) if c and c.strip()]
            init_subs = [s.strip() for s in (req.selected_subcategories or []) if s and s.strip()]
            bad_cats = [c for c in init_cats if c not in VALID_CATEGORY_IDS]
            bad_subs = [s for s in init_subs if s not in SUBCATEGORY_TO_PARENT]
            if bad_cats or bad_subs:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid category/subcategory selection: {bad_cats + bad_subs}",
                )

        # Build verified, strictly category-filtered player queue
        queue: List[Dict[str, Any]] = []
        if init_cats or init_subs:
            if req.player_ids:
                candidates = (
                    self.db.query(PlayerModel)
                    .filter(PlayerModel.player_id.in_(req.player_ids))
                    .order_by(desc(PlayerModel.impact_score))
                    .all()
                )
            else:
                q = self.db.query(PlayerModel).filter(PlayerModel.matches >= 5)
                if req.auction_type == "Mini Auction":
                    q = q.filter(PlayerModel.auction_available == 1)
                candidates = q.order_by(desc(PlayerModel.impact_score)).all()

            seen_pids = set()
            for p in candidates:
                if p.player_id in seen_pids:
                    continue
                serialized = _serialize_queue_player(p)
                if player_matches_selection(serialized, init_cats, init_subs):
                    seen_pids.add(p.player_id)
                    queue.append(serialized)
                    if not req.player_ids and len(queue) >= req.pool_size:
                        break

            if not queue:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No eligible verified players available for the selected categories.",
                )

        selected_payload_json = json.dumps({"categories": init_cats, "subcategories": init_subs})

        # Initialize independent state for all 10 IPL franchises
        team_states: Dict[str, Dict[str, Any]] = {}
        custom_budgets = req.team_budgets or {}
        for code, name in ACTIVE_FRANCHISES.items():
            budget = float(custom_budgets.get(code, req.default_purse_cr))
            strat = TEAM_BIDDING_STRATEGIES.get(code, {})
            team_states[code] = {
                "team_code": code,
                "team_name": name,
                "initial_purse_cr": round(budget, 2),
                "remaining_purse_cr": round(budget, 2),
                "overseas_count": 0,
                "squad": [],
                "strategy": strat.get("label", "Balanced Bidding"),
            }

        host_team = None
        if req.host_team and req.host_team.upper().strip() in ACTIVE_FRANCHISES and req.game_mode != "AI_VS_AI":
            host_team = req.host_team.upper().strip()

        valid_selected_ai = sorted(
            {
                c.upper().strip()
                for c in (req.ai_selected_teams or [])
                if c.upper().strip() in ACTIVE_FRANCHISES and c.upper().strip() != host_team
            }
        )

        # Keep AI settings and game_mode strictly consistent on creation
        if req.game_mode == "AI_VS_AI":
            if "ai_bidding_enabled" in req.model_fields_set and not req.ai_bidding_enabled:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="AI vs AI mode requires AI bidding to be enabled. Choose Human vs AI, Multiplayer, or Full Simulator for manual bidding.",
                )
            resolved_ai_enabled = True
            resolved_ai_unassigned = bool(req.ai_unassigned_enabled or not valid_selected_ai)
        else:
            resolved_ai_enabled = bool(req.ai_bidding_enabled)
            resolved_ai_unassigned = bool(req.ai_unassigned_enabled) if resolved_ai_enabled else False

        creator_uid = _norm_id(creator_user_id) or None

        room = AuctionRoomModel(
            room_id=room_id,
            title=req.title,
            season=req.season,
            auction_type=req.auction_type,
            game_mode=req.game_mode,
            status="waiting",
            created_by_user_id=creator_uid,
            host_participant_id=host_participant_id,
            host_name=req.host_name,
            invite_token_hash=invite_hash,
            invite_expires_at=expires_at,
            invite_revoked=0,
            password_hash=hash_password(req.password),
            max_participants=req.max_participants,
            default_purse_cr=req.default_purse_cr,
            squad_limit=req.squad_limit,
            overseas_limit=req.overseas_limit,
            bid_increment_cr=req.bid_increment_cr,
            timer_seconds=req.timer_seconds,
            anti_snipe_seconds=req.anti_snipe_seconds,
            current_player_index=0,
            current_player_id=queue[0]["player_id"] if queue else None,
            current_bid_cr=0.0,
            current_highest_team=None,
            current_highest_participant_id=None,
            timer_ends_at=None,
            ai_bidding_enabled=1 if resolved_ai_enabled else 0,
            ai_unassigned_enabled=1 if resolved_ai_unassigned else 0,
            ai_selected_teams_json=json.dumps(valid_selected_ai),
            ai_paused=0,
            bid_sequence=0,
            selected_categories_json=selected_payload_json,
            category_player_pool_json=json.dumps(queue),
            category_selection_locked=0,
            category_selection_updated_at=now_iso,
            unsold_round_number=0,
            player_queue_json=json.dumps(queue),
            team_states_json=json.dumps(team_states),
            created_at=now_iso,
            updated_at=now_iso,
        )
        host_participant = AuctionParticipantModel(
            room_id=room_id,
            participant_id=host_participant_id,
            user_id=creator_uid,
            username=req.host_name,
            role="host",
            assigned_team=host_team,
            is_ready=1,
            is_connected=1,
            session_token_hash=session_hash,
            joined_at=now_iso,
            last_seen_at=now_iso,
        )
        self.db.add(room)
        self.db.flush()
        self.db.add(host_participant)
        self.db.commit()

        state = self.get_room_state(room_id, viewer_participant=host_participant)
        state["invite_token"] = raw_invite_token
        state["session_token"] = raw_session_token
        state["participant_id"] = host_participant_id
        return state

    def authenticate_participant(
        self, room_id: str, session_token: Optional[str]
    ) -> AuctionParticipantModel:
        if not session_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing auction participant session token.",
            )
        p = self.repo.get_participant_by_session_hash(room_id, hash_token(session_token))
        if not p:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired auction session token.",
            )
        return p

    def authenticate_participant_or_user(
        self,
        room_id: str,
        session_token: Optional[str] = None,
        current_user: Optional[UserModel] = None,
    ) -> AuctionParticipantModel:
        """
        Authenticates a room participant via cryptographic X-Auction-Token OR via
        the server-verified authenticated user's registered participant record in `room_id`.
        """
        auth_uid = _norm_id(current_user.user_id) if current_user is not None else ""
        if session_token:
            p = self.repo.get_participant_by_session_hash(room_id, hash_token(session_token))
            if p:
                p_uid = _norm_id(p.user_id)
                if auth_uid and p_uid and p_uid != auth_uid:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Participant session belongs to a different user account.",
                    )
                return p
            if not auth_uid:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired auction session token.",
                )

        if auth_uid:
            participants = self.repo.list_participants(room_id)
            by_uid = next((p for p in participants if _norm_id(p.user_id) == auth_uid), None)
            if by_uid:
                return by_uid
            room = self.repo.get_room(room_id)
            if room and _norm_id(room.created_by_user_id) == auth_uid:
                host_p = self.repo.get_participant_by_id(room_id, room.host_participant_id)
                if host_p and (not _norm_id(host_p.user_id) or _norm_id(host_p.user_id) == auth_uid):
                    return host_p
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You have not joined this auction room as a participant.",
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing auction participant session token.",
        )

    def restore_participant_session(
        self,
        room_id: str,
        session_token: Optional[str] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        """
        Verifies or restores a valid room participant session token without creating duplicates.
        Rotates/issues a fresh session_token when an authenticated participant opens the room
        from a new browser or after localStorage loss.
        """
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Auction room not found.")

        participant = self.authenticate_participant_or_user(
            room_id, session_token=session_token, current_user=current_user
        )
        lock = get_room_lock(room_id)
        with lock:
            now_iso = _utcnow().isoformat()
            participant.last_seen_at = now_iso
            participant.is_connected = 1
            issued_token: Optional[str] = None
            valid_existing = bool(
                session_token
                and participant.session_token_hash == hash_token(session_token)
            )
            if not valid_existing:
                issued_token = generate_secure_token(24)
                participant.session_token_hash = hash_token(issued_token)
                if current_user is not None and not _norm_id(participant.user_id):
                    participant.user_id = _norm_id(current_user.user_id)
            self.db.commit()

        payload: Dict[str, Any] = {
            "room_id": room_id,
            "participant_id": participant.participant_id,
            "username": participant.username,
            "role": participant.role,
            "is_host": participant.role == "host",
            "assigned_team": participant.assigned_team,
            "session_restored": True,
        }
        if issued_token:
            payload["session_token"] = issued_token
        return payload

    def get_invite_preview(self, invite_token: str) -> Dict[str, Any]:
        room = self.repo.get_room_by_invite_hash(hash_token(invite_token))
        validate_invite_access(room, password=None) if not room or not room.password_hash else None
        if not room:
            raise HTTPException(status_code=404, detail="Invalid invitation token.")
        if int(room.invite_revoked or 0) == 1:
            raise HTTPException(status_code=403, detail="Invitation link has been revoked.")
        if room.invite_expires_at:
            exp = datetime.fromisoformat(room.invite_expires_at)
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if _utcnow() > exp:
                raise HTTPException(status_code=410, detail="Invitation link has expired.")

        participants = self.repo.list_participants(room.room_id)
        occupied = sorted([p.assigned_team for p in participants if p.assigned_team])
        return {
            "room_id": room.room_id,
            "title": room.title,
            "season": room.season,
            "auction_type": room.auction_type,
            "game_mode": room.game_mode,
            "status": room.status,
            "host_name": room.host_name,
            "requires_password": bool(room.password_hash),
            "participant_count": len(participants),
            "max_participants": room.max_participants,
            "occupied_teams": occupied,
            "expires_at": room.invite_expires_at,
        }

    def join_via_invite(
        self,
        invite_token: str,
        username: str,
        password: Optional[str] = None,
        preferred_team: Optional[str] = None,
        joiner_user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        room = self.repo.get_room_by_invite_hash(hash_token(invite_token))
        validate_invite_access(room, password=password)

        lock = get_room_lock(room.room_id)
        with lock:
            participants = self.repo.list_participants(room.room_id)
            clean_uid = _norm_id(joiner_user_id)
            if clean_uid:
                existing_member = next(
                    (p for p in participants if _norm_id(p.user_id) == clean_uid), None
                )
                if existing_member:
                    now_iso = _utcnow().isoformat()
                    raw_session = generate_secure_token(24)
                    existing_member.session_token_hash = hash_token(raw_session)
                    existing_member.last_seen_at = now_iso
                    existing_member.is_connected = 1
                    if preferred_team and not existing_member.assigned_team:
                        t_code = preferred_team.upper().strip()
                        if t_code not in ACTIVE_FRANCHISES:
                            raise HTTPException(status_code=400, detail="Invalid franchise code.")
                        occupied = {p.assigned_team for p in participants if p.assigned_team}
                        if t_code in occupied:
                            raise HTTPException(status_code=409, detail=f"{t_code} is already claimed.")
                        existing_member.assigned_team = t_code
                    self.db.commit()
                    state = self.get_room_state(room.room_id, viewer_participant=existing_member)
                    state["session_token"] = raw_session
                    state["participant_id"] = existing_member.participant_id
                    state["session_restored"] = True
                    return state

            clean_name = " ".join(username.strip().split())
            if any(p.username.lower() == clean_name.lower() for p in participants):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Username '{clean_name}' is already in this room.",
                )
            if len(participants) >= room.max_participants:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Auction room has reached maximum participant capacity.",
                )

            assigned_team = None
            if preferred_team:
                t_code = preferred_team.upper().strip()
                if t_code not in ACTIVE_FRANCHISES:
                    raise HTTPException(status_code=400, detail="Invalid franchise code.")
                occupied = {p.assigned_team for p in participants if p.assigned_team}
                if t_code in occupied:
                    raise HTTPException(status_code=409, detail=f"{t_code} is already claimed.")
                assigned_team = t_code

            now_iso = _utcnow().isoformat()
            pid = f"p-{generate_secure_token(6).lower()}"
            raw_session = generate_secure_token(24)
            participant = AuctionParticipantModel(
                room_id=room.room_id,
                participant_id=pid,
                user_id=_norm_id(joiner_user_id) or None,
                username=clean_name,
                role="player",
                assigned_team=assigned_team,
                is_ready=0,
                is_connected=1,
                session_token_hash=hash_token(raw_session),
                joined_at=now_iso,
                last_seen_at=now_iso,
            )
            self.db.add(participant)
            self.db.commit()

            state = self.get_room_state(room.room_id, viewer_participant=participant)
            state["session_token"] = raw_session
            state["participant_id"] = pid
            return state

    def select_team(
        self,
        room_id: str,
        participant: AuctionParticipantModel,
        team_code: Optional[str],
    ) -> Dict[str, Any]:
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")
            if room.status != "waiting" and participant.role != "host" and participant.assigned_team:
                raise HTTPException(status_code=400, detail="Cannot switch teams after auction starts.")

            if team_code is None or not team_code.strip():
                participant.assigned_team = None
                self.db.commit()
                return self.get_room_state(room_id, viewer_participant=participant)

            t_code = team_code.upper().strip()
            if t_code not in ACTIVE_FRANCHISES:
                raise HTTPException(status_code=400, detail=f"Unknown franchise '{t_code}'.")

            others = self.repo.list_participants(room_id)
            for other in others:
                if other.participant_id != participant.participant_id and other.assigned_team == t_code:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"{t_code} is already claimed by {other.username}.",
                    )

            participant.assigned_team = t_code
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=participant)

    def host_assign_team(
        self,
        room_id: str,
        host: AuctionParticipantModel,
        target_participant_id: str,
        team_code: Optional[str],
    ) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can manage team assignments.")
        target = self.repo.get_participant_by_id(room_id, target_participant_id)
        if not target:
            raise HTTPException(status_code=404, detail="Participant not found.")
        return self.select_team(room_id, target, team_code)

    def set_ready(
        self,
        room_id: str,
        participant: AuctionParticipantModel,
        is_ready: bool,
    ) -> Dict[str, Any]:
        if is_ready and not participant.assigned_team:
            raise HTTPException(
                status_code=400,
                detail="Select an IPL franchise before marking ready.",
            )
        participant.is_ready = 1 if is_ready else 0
        self.db.commit()
        return self.get_room_state(room_id, viewer_participant=participant)

    def remove_participant(
        self,
        room_id: str,
        host: AuctionParticipantModel,
        target_participant_id: str,
    ) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the host can remove participants.")
        if target_participant_id == host.participant_id:
            raise HTTPException(status_code=400, detail="Host cannot remove themselves.")
        target = self.repo.get_participant_by_id(room_id, target_participant_id)
        if not target:
            raise HTTPException(status_code=404, detail="Participant not found.")
        self.db.delete(target)
        self.db.commit()
        return self.get_room_state(room_id, viewer_participant=host)

    def revoke_or_rotate_invite(
        self,
        room_id: str,
        host: Optional[AuctionParticipantModel] = None,
        revoke_only: bool = False,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Room not found.")

        auth_uid = _norm_id(current_user.user_id) if current_user else ""
        auth_role = _norm_id(current_user.role).lower() if current_user else ""
        is_admin = auth_role == "admin"
        is_creator = bool(auth_uid and _norm_id(room.created_by_user_id) == auth_uid)
        is_host_token = host is not None and _norm_id(host.role).lower() == "host"
        if not (is_admin or is_creator or is_host_token):
            raise HTTPException(status_code=403, detail="Only the room creator/host or an administrator can manage invite tokens.")

        new_raw = None
        if revoke_only:
            room.invite_revoked = 1
        else:
            new_raw = generate_secure_token(24)
            room.invite_token_hash = hash_token(new_raw)
            room.invite_revoked = 0
        room.updated_at = _utcnow().isoformat()
        self.db.commit()
        return {"room_id": room_id, "revoked": bool(room.invite_revoked), "invite_token": new_raw}

    def open_arena(self, room_id: str, host: AuctionParticipantModel) -> Dict[str, Any]:
        """
        Transitions host and ready participants from Waiting Lobby into the Live Auction screen
        WITHOUT starting bidding or locking category selection yet.
        """
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can open the live auction arena.")
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")
            if room.status == "completed":
                raise HTTPException(status_code=400, detail="Auction already completed; reset to replay.")

            participants = self.repo.list_participants(room_id)
            if room.game_mode == "MULTIPLAYER":
                unassigned = [p.username for p in participants if not p.assigned_team]
                if unassigned:
                    raise HTTPException(
                        status_code=400,
                        detail=f"All participants must claim a franchise before entering arena: {', '.join(unassigned)}.",
                    )
                unready = [p.username for p in participants if p.role != "host" and not p.is_ready]
                if unready:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Waiting for participants to mark ready: {', '.join(unready)}.",
                    )
            elif room.game_mode == "HUMAN_VS_AI":
                if not any(p.assigned_team for p in participants):
                    raise HTTPException(
                        status_code=400,
                        detail="Select a human franchise before entering the live arena.",
                    )

            return self.get_room_state(room_id, viewer_participant=host)

    def start_auction(self, room_id: str, host: AuctionParticipantModel) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can start the auction.")
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")
            if room.status == "completed":
                raise HTTPException(status_code=400, detail="Auction already completed; reset to replay.")

            participants = self.repo.list_participants(room_id)
            if room.game_mode == "MULTIPLAYER":
                unassigned = [p.username for p in participants if not p.assigned_team]
                if unassigned:
                    raise HTTPException(
                        status_code=400,
                        detail=f"All participants must claim a franchise before starting: {', '.join(unassigned)}.",
                    )
                unready = [p.username for p in participants if p.role != "host" and not p.is_ready]
                if unready:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Waiting for participants to mark ready: {', '.join(unready)}.",
                    )
            elif room.game_mode == "HUMAN_VS_AI":
                if not any(p.assigned_team for p in participants):
                    raise HTTPException(
                        status_code=400,
                        detail="Select a human franchise before starting Human vs AI mode.",
                    )

            sel_cats, sel_subs = parse_selected_categories_json(room.selected_categories_json)
            if not sel_cats and not sel_subs:
                raise HTTPException(
                    status_code=400,
                    detail="Select at least one player category before starting the auction.",
                )

            raw_queue = json.loads(room.player_queue_json or "[]")
            sold_ids = self.repo.get_sold_player_ids(room_id)
            seen_ids = set()
            valid_queue: List[Dict[str, Any]] = []
            for item in raw_queue:
                pid = item.get("player_id")
                if not pid or pid in seen_ids or pid in sold_ids:
                    continue
                enriched = {**item, **classify_player_categories(item)} if not item.get("primary_category") else item
                if player_matches_selection(enriched, sel_cats, sel_subs):
                    seen_ids.add(pid)
                    valid_queue.append(enriched)

            if not valid_queue:
                raise HTTPException(
                    status_code=400,
                    detail="No eligible unauctioned players match the selected categories.",
                )

            if len(valid_queue) != len(raw_queue):
                room.player_queue_json = json.dumps(valid_queue)
                room.category_player_pool_json = json.dumps(valid_queue)
                room.current_player_index = 0
                room.current_player_id = valid_queue[0]["player_id"]
            elif room.current_player_index >= len(valid_queue):
                room.current_player_index = 0
                room.current_player_id = valid_queue[0]["player_id"]
            else:
                room.current_player_id = valid_queue[room.current_player_index]["player_id"]

            now = _utcnow()
            room.status = "live"
            room.category_selection_locked = 1
            room.timer_ends_at = (now + timedelta(seconds=room.timer_seconds)).isoformat()
            room.updated_at = now.isoformat()
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=host)

    def pause_auction(self, room_id: str, host: AuctionParticipantModel) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can pause the auction.")
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Room not found.")
        room.status = "paused"
        room.timer_ends_at = None
        room.updated_at = _utcnow().isoformat()
        self.db.commit()
        return self.get_room_state(room_id, viewer_participant=host)

    def resume_auction(self, room_id: str, host: AuctionParticipantModel) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can resume the auction.")
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Room not found.")
        if room.status == "completed":
            raise HTTPException(status_code=400, detail="Completed auction cannot be resumed.")
        now = _utcnow()
        room.status = "live"
        room.timer_ends_at = (now + timedelta(seconds=room.timer_seconds)).isoformat()
        room.updated_at = now.isoformat()
        self.db.commit()
        return self.get_room_state(room_id, viewer_participant=host)

    def end_auction(
        self,
        room_id: str,
        host: Optional[AuctionParticipantModel] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Room not found.")
        is_admin = current_user is not None and current_user.role == "admin"
        is_creator = bool(
            current_user is not None
            and room.created_by_user_id
            and room.created_by_user_id == current_user.user_id
        )
        is_host_token = host is not None and host.role == "host"
        if not (is_admin or is_creator or is_host_token):
            raise HTTPException(status_code=403, detail="Only the room creator/host or an administrator can end the auction.")
        room.status = "completed"
        room.timer_ends_at = None
        room.updated_at = _utcnow().isoformat()
        self.db.commit()
        return self.get_room_state(room_id, viewer_participant=host)

    def reset_auction(self, room_id: str, host: AuctionParticipantModel, confirm: bool) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can reset the auction.")
        if not confirm:
            raise HTTPException(status_code=400, detail="Reset confirmation is required.")
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")
            queue = json.loads(room.player_queue_json)
            team_states = json.loads(room.team_states_json)
            for t in team_states.values():
                t["remaining_purse_cr"] = t["initial_purse_cr"]
                t["overseas_count"] = 0
                t["squad"] = []

            self.db.query(AuctionBidModel).filter(AuctionBidModel.room_id == room_id).delete()
            self.db.query(AuctionResultModel).filter(AuctionResultModel.room_id == room_id).delete()
            self.db.query(AuctionChatMessageModel).filter(AuctionChatMessageModel.room_id == room_id).delete()
            self.db.query(AuctionQueueModel).filter(AuctionQueueModel.room_id == room_id).update(
                {"pool_status": "PENDING"}, synchronize_session=False
            )
            room_sets = self.db.query(AuctionSetModel).filter(AuctionSetModel.room_id == room_id).all()
            if room_sets:
                s_ids = [s.set_id for s in room_sets]
                self.db.query(AuctionSetPlayerModel).filter(
                    AuctionSetPlayerModel.set_id.in_(s_ids)
                ).update({"status": "PENDING"}, synchronize_session=False)
            clear_room_chat_rate_limits(room_id)

            room.status = "waiting"
            room.current_player_index = 0
            room.current_player_id = queue[0]["player_id"] if queue else None
            room.current_bid_cr = 0.0
            room.current_highest_team = None
            room.current_highest_participant_id = None
            room.timer_ends_at = None
            room.bid_sequence = 0
            room.ai_paused = 0
            room.category_selection_locked = 0
            room.unsold_round_number = 0
            room.team_states_json = json.dumps(team_states)
            room.updated_at = _utcnow().isoformat()
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=host)

    def get_category_catalog(self) -> Dict[str, Any]:
        players = (
            self.db.query(PlayerModel)
            .filter(PlayerModel.matches >= 5)
            .order_by(desc(PlayerModel.impact_score))
            .all()
        )
        return build_category_catalog(players)

    def update_room_categories(
        self,
        room_id: str,
        req: CategorySelectionRequest,
        host: Optional[AuctionParticipantModel] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")

            auth_uid = _norm_id(current_user.user_id) if current_user else ""
            auth_role = _norm_id(current_user.role).lower() if current_user else ""
            is_allowed = (
                auth_role == "admin"
                or (auth_uid and _norm_id(room.created_by_user_id) == auth_uid)
                or (host is not None and _norm_id(host.role).lower() == "host")
            )
            if not is_allowed:
                raise HTTPException(
                    status_code=403,
                    detail="Only the room host can configure player categories.",
                )

            if int(room.category_selection_locked or 0) == 1 or room.status in ("live", "paused"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Category selection is locked once the live auction starts.",
                )

            clean_cats = [c.strip() for c in req.selected_categories if c and c.strip()]
            clean_subs = [s.strip() for s in req.selected_subcategories if s and s.strip()]
            invalid_cats = [c for c in clean_cats if c not in VALID_CATEGORY_IDS]
            invalid_subs = [s for s in clean_subs if s not in SUBCATEGORY_TO_PARENT]
            if invalid_cats or invalid_subs:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid category/subcategory selection: {invalid_cats + invalid_subs}",
                )

            now_iso = _utcnow().isoformat()
            sel_payload = {
                "categories": clean_cats,
                "subcategories": clean_subs,
            }

            if not clean_cats and not clean_subs:
                self.db.query(AuctionQueueModel).filter(
                    AuctionQueueModel.room_id == room_id
                ).delete(synchronize_session=False)
                room.selected_categories_json = json.dumps(sel_payload)
                room.category_player_pool_json = "[]"
                room.player_queue_json = "[]"
                room.current_player_index = 0
                room.current_player_id = None
                room.category_selection_updated_at = now_iso
                room.updated_at = now_iso
                self.db.commit()
                return self.get_room_state(room_id, viewer_participant=host, current_user=current_user)

            q = self.db.query(PlayerModel).filter(PlayerModel.matches >= 5)
            if room.auction_type == "Mini Auction":
                q = q.filter(PlayerModel.auction_available == 1)
            all_players = q.order_by(desc(PlayerModel.impact_score)).all()

            sold_ids = self.repo.get_sold_player_ids(room_id)
            seen_ids = set()
            matched_queue: List[Dict[str, Any]] = []
            max_cap = req.max_pool_size

            for p in all_players:
                if p.player_id in sold_ids or p.player_id in seen_ids:
                    continue
                serialized = _serialize_queue_player(p)
                if player_matches_selection(serialized, clean_cats, clean_subs):
                    seen_ids.add(p.player_id)
                    matched_queue.append(serialized)
                    if max_cap and len(matched_queue) >= max_cap:
                        break

            if not matched_queue:
                raise HTTPException(
                    status_code=400,
                    detail="No eligible unauctioned players match the selected categories.",
                )

            self.db.query(AuctionQueueModel).filter(
                AuctionQueueModel.room_id == room_id
            ).delete(synchronize_session=False)
            room.selected_categories_json = json.dumps(sel_payload)
            room.category_player_pool_json = json.dumps(matched_queue)
            room.player_queue_json = json.dumps(matched_queue)
            room.current_player_index = 0
            room.current_player_id = matched_queue[0]["player_id"]
            room.category_selection_updated_at = now_iso
            room.updated_at = now_iso
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=host, current_user=current_user)

    def start_unsold_round(
        self,
        room_id: str,
        host: Optional[AuctionParticipantModel] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")

            auth_uid = _norm_id(current_user.user_id) if current_user else ""
            auth_role = _norm_id(current_user.role).lower() if current_user else ""
            is_allowed = (
                auth_role == "admin"
                or (auth_uid and _norm_id(room.created_by_user_id) == auth_uid)
                or (host is not None and _norm_id(host.role).lower() == "host")
            )
            if not is_allowed:
                raise HTTPException(
                    status_code=403,
                    detail="Only the room host can launch the unsold player round.",
                )

            sold_ids = self.repo.get_sold_player_ids(room_id)
            unsold_rows = (
                self.db.query(AuctionResultModel)
                .filter(
                    AuctionResultModel.room_id == room_id,
                    AuctionResultModel.status == "UNSOLD",
                )
                .order_by(AuctionResultModel.id)
                .all()
            )
            unsold_ids = [r.player_id for r in unsold_rows if r.player_id not in sold_ids]
            if not unsold_ids:
                raise HTTPException(
                    status_code=400,
                    detail="No unsold players are available for an accelerated round.",
                )

            sel_cats, sel_subs = parse_selected_categories_json(room.selected_categories_json)
            existing_pool = {
                p["player_id"]: p
                for p in json.loads(room.category_player_pool_json or room.player_queue_json or "[]")
            }
            requeued: List[Dict[str, Any]] = []
            seen = set()
            for pid in unsold_ids:
                if pid in seen or pid in sold_ids:
                    continue
                seen.add(pid)
                candidate = existing_pool.get(pid)
                if candidate is None:
                    p_row = self.db.query(PlayerModel).filter(PlayerModel.player_id == pid).first()
                    if p_row:
                        candidate = _serialize_queue_player(p_row)
                if candidate and (
                    not (sel_cats or sel_subs) or player_matches_selection(candidate, sel_cats, sel_subs)
                ):
                    requeued.append(candidate)

            if not requeued:
                raise HTTPException(status_code=400, detail="Unable to build unsold player round queue.")

            # Remove prior UNSOLD markers so re-auctioned lots transition cleanly back to Pending -> SOLD/UNSOLD
            (
                self.db.query(AuctionResultModel)
                .filter(
                    AuctionResultModel.room_id == room_id,
                    AuctionResultModel.status == "UNSOLD",
                    AuctionResultModel.player_id.in_([p["player_id"] for p in requeued]),
                )
                .delete(synchronize_session=False)
            )

            now = _utcnow()
            room.unsold_round_number = int(room.unsold_round_number or 0) + 1
            room.player_queue_json = json.dumps(requeued)
            room.current_player_index = 0
            room.current_player_id = requeued[0]["player_id"]
            room.current_bid_cr = 0.0
            room.current_highest_team = None
            room.current_highest_participant_id = None
            room.category_selection_locked = 1
            room.status = "live"
            room.timer_ends_at = (now + timedelta(seconds=room.timer_seconds)).isoformat()
            room.bid_sequence = int(room.bid_sequence or 0) + 1
            room.updated_at = now.isoformat()
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=host, current_user=current_user)

    def get_team_recommendations(
        self,
        room_id: str,
        team_code: Optional[str] = None,
        limit: int = 5,
    ) -> Dict[str, Any]:
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Auction room not found.")

        queue = json.loads(room.player_queue_json or "[]")
        team_states = json.loads(room.team_states_json or "{}")
        sold_ids = self.repo.get_sold_player_ids(room_id)
        pending = [
            p
            for p in queue[room.current_player_index :]
            if p.get("player_id") not in sold_ids
        ]

        if team_code:
            code = team_code.upper().strip()
            if code not in team_states:
                raise HTTPException(status_code=404, detail=f"Franchise '{code}' not found in room.")
            return recommend_players_for_team(
                room_id=room_id,
                team_code=code,
                team_state=team_states[code],
                candidate_players=pending,
                squad_limit=room.squad_limit,
                overseas_limit=room.overseas_limit,
                limit=limit,
            )

        all_recs = {
            code: recommend_players_for_team(
                room_id=room_id,
                team_code=code,
                team_state=t_state,
                candidate_players=pending,
                squad_limit=room.squad_limit,
                overseas_limit=room.overseas_limit,
                limit=limit,
            )
            for code, t_state in team_states.items()
        }
        return {"room_id": room_id, "recommendations_by_team": all_recs}

    def update_ai_settings(
        self,
        room_id: str,
        host: AuctionParticipantModel,
        payload: UpdateAiSettingsRequest,
    ) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(status_code=403, detail="Only the room host can update AI bidding settings.")
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")
            participants = self.repo.list_participants(room_id)
            human_teams = {p.assigned_team for p in participants if p.assigned_team}

            if payload.ai_bidding_enabled is not None:
                if room.game_mode == "AI_VS_AI" and not payload.ai_bidding_enabled:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Cannot disable AI bidding in AI vs AI mode. Pause AI or switch room mode to enable manual bidding.",
                    )
                room.ai_bidding_enabled = 1 if payload.ai_bidding_enabled else 0
            if payload.ai_unassigned_enabled is not None:
                room.ai_unassigned_enabled = 1 if payload.ai_unassigned_enabled else 0
            if payload.ai_paused is not None:
                room.ai_paused = 1 if payload.ai_paused else 0
            if payload.ai_selected_teams is not None:
                # Never allow AI on human-controlled franchises
                cleaned = sorted(
                    {
                        c.upper().strip()
                        for c in payload.ai_selected_teams
                        if c.upper().strip() in ACTIVE_FRANCHISES and c.upper().strip() not in human_teams
                    }
                )
                room.ai_selected_teams_json = json.dumps(cleaned)

            room.updated_at = _utcnow().isoformat()
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=host)

    def update_room_mode(
        self,
        room_id: str,
        host: AuctionParticipantModel,
        payload: UpdateRoomModeRequest,
    ) -> Dict[str, Any]:
        if host.role != "host":
            raise HTTPException(
                status_code=403,
                detail="Only the room host can update room game mode.",
            )
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Room not found.")

            is_misconfigured_ai_only = (
                room.game_mode == "AI_VS_AI" and not int(room.ai_bidding_enabled or 0)
            )
            if room.status != "waiting" and not is_misconfigured_ai_only:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Room game mode can only be changed before the live auction starts.",
                )

            participants = self.repo.list_participants(room_id)
            room.game_mode = payload.game_mode

            if payload.game_mode == "AI_VS_AI":
                for p in participants:
                    p.assigned_team = None
                room.ai_bidding_enabled = 1
                selected_ai = json.loads(room.ai_selected_teams_json or "[]")
                room.ai_unassigned_enabled = (
                    1
                    if (
                        payload.ai_unassigned_enabled is True
                        or (payload.ai_unassigned_enabled is None and not selected_ai)
                    )
                    else 0
                )
            else:
                if payload.ai_bidding_enabled is not None:
                    room.ai_bidding_enabled = 1 if payload.ai_bidding_enabled else 0
                elif is_misconfigured_ai_only:
                    room.ai_bidding_enabled = 0
                if payload.ai_unassigned_enabled is not None:
                    room.ai_unassigned_enabled = 1 if payload.ai_unassigned_enabled else 0
                elif not int(room.ai_bidding_enabled or 0):
                    room.ai_unassigned_enabled = 0

                if payload.host_team:
                    t_code = payload.host_team.upper().strip()
                    if t_code not in ACTIVE_FRANCHISES:
                        raise HTTPException(status_code=400, detail=f"Unknown franchise '{t_code}'.")
                    occupied_by_other = any(
                        p.participant_id != host.participant_id and p.assigned_team == t_code
                        for p in participants
                    )
                    if occupied_by_other:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=f"{t_code} is already claimed by another participant.",
                        )
                    host.assigned_team = t_code
                    selected_ai = [
                        c
                        for c in json.loads(room.ai_selected_teams_json or "[]")
                        if str(c).upper().strip() != t_code
                    ]
                    room.ai_selected_teams_json = json.dumps(selected_ai)

            room.updated_at = _utcnow().isoformat()
            self.db.commit()
            return self.get_room_state(room_id, viewer_participant=host)

    def delete_room(
        self,
        room_id: str,
        current_user: Optional[UserModel] = None,
        actor: Optional[AuctionParticipantModel] = None,
        is_admin_token: bool = False,
    ) -> Dict[str, Any]:
        """
        Permanently deletes an auction room and all room-scoped dependent records
        inside a single transaction.
        Authorization priority (strictly verified on server):
          1. Admin role (`current_user.role == "admin"` case-insensitive or server `is_admin_token`)
          2. Verified Room Creator / Host user ID matching `room.created_by_user_id`
             or host participant's `user_id` in `auction_participants`
          3. Verified Host Session (`actor.role == "host"` matching `room.host_participant_id`)
             when room has no conflicting creator user ID
        Normal participants and non-owner users are rejected with 403.
        Unauthenticated requests are rejected with 401.
        """
        clean_id = _norm_id(room_id)
        if not clean_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Auction room ID is required.",
            )

        auth_uid = _norm_id(current_user.user_id) if current_user is not None else ""
        auth_role = _norm_id(current_user.role).lower() if current_user is not None else ""
        is_admin = (auth_role == "admin") or bool(is_admin_token)

        if not is_admin and not auth_uid and actor is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to delete this auction room.",
            )

        lock = get_room_lock(clean_id)
        with lock:
            room = self.repo.get_room(clean_id, for_update=True)
            if not room:
                raise HTTPException(status_code=404, detail="Auction room not found.")

            if not is_admin:
                participants = self.repo.list_participants(clean_id)
                host_pid = _norm_id(room.host_participant_id)
                host_rows = [
                    p
                    for p in participants
                    if _norm_id(p.participant_id) == host_pid or _norm_id(p.role).lower() == "host"
                ]
                creator_uid = _norm_id(room.created_by_user_id)
                host_uids = {_norm_id(p.user_id) for p in host_rows if _norm_id(p.user_id)}
                owner_uids = ({creator_uid} if creator_uid else set()) | host_uids

                actor_is_room_host = bool(
                    actor is not None
                    and _norm_id(actor.role).lower() == "host"
                    and _norm_id(actor.participant_id) == host_pid
                )

                if auth_uid:
                    matches_owner = auth_uid in owner_uids
                    matches_unclaimed_host_session = actor_is_room_host and not owner_uids
                    if not (matches_owner or matches_unclaimed_host_session):
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Permission denied. Only the room creator/host or an administrator can delete this auction room.",
                        )
                else:
                    if not actor_is_room_host:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Normal participants cannot delete auction rooms. Only the room creator/host or an administrator can delete this room.",
                        )
                    actor_uid = _norm_id(actor.user_id) if actor else ""
                    if owner_uids and actor_uid and actor_uid not in owner_uids:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Permission denied. Room ownership mismatch.",
                        )

            if _norm_id(room.status).lower() == "live":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot delete a live auction. Please end or cancel the auction before deletion.",
                )

            room_title = room.title
            try:
                deleted_bids = (
                    self.db.query(AuctionBidModel)
                    .filter(AuctionBidModel.room_id == clean_id)
                    .delete(synchronize_session=False)
                )
                deleted_results = (
                    self.db.query(AuctionResultModel)
                    .filter(AuctionResultModel.room_id == clean_id)
                    .delete(synchronize_session=False)
                )
                deleted_participants = (
                    self.db.query(AuctionParticipantModel)
                    .filter(AuctionParticipantModel.room_id == clean_id)
                    .delete(synchronize_session=False)
                )
                deleted_chats = (
                    self.db.query(AuctionChatMessageModel)
                    .filter(AuctionChatMessageModel.room_id == clean_id)
                    .delete(synchronize_session=False)
                )
                self.db.query(AuctionQueueModel).filter(
                    AuctionQueueModel.room_id == clean_id
                ).delete(synchronize_session=False)
                room_set_ids = [
                    r[0]
                    for r in self.db.query(AuctionSetModel.set_id)
                    .filter(AuctionSetModel.room_id == clean_id)
                    .all()
                ]
                if room_set_ids:
                    self.db.query(AuctionSetPlayerModel).filter(
                        AuctionSetPlayerModel.set_id.in_(room_set_ids)
                    ).delete(synchronize_session=False)
                    self.db.query(AuctionSetModel).filter(
                        AuctionSetModel.room_id == clean_id
                    ).delete(synchronize_session=False)
                clear_room_chat_rate_limits(clean_id)
                self.db.query(AuctionRoomModel).filter(
                    AuctionRoomModel.room_id == clean_id
                ).delete(synchronize_session=False)
                self.db.commit()
            except Exception as exc:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to delete auction room: {exc}",
                )

            return {
                "status": "deleted",
                "room_id": clean_id,
                "title": room_title,
                "deleted_counts": {
                    "bids": deleted_bids,
                    "results": deleted_results,
                    "participants": deleted_participants,
                    "chat_messages": deleted_chats,
                },
            }

    def get_room_state(
        self,
        room_id: str,
        viewer_participant: Optional[AuctionParticipantModel] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Auction room not found.")

        sel_categories, sel_subcategories = parse_selected_categories_json(room.selected_categories_json)
        included_cats = set(sel_categories) | {
            SUBCATEGORY_TO_PARENT[s] for s in sel_subcategories if s in SUBCATEGORY_TO_PARENT
        }

        queue = json.loads(room.player_queue_json or "[]")
        for idx, item in enumerate(queue):
            if not item.get("primary_category"):
                cat_info = classify_player_categories(item)
                queue[idx] = {**item, **cat_info}

        if sel_categories or sel_subcategories:
            pool_raw = [
                p for p in json.loads(room.category_player_pool_json or "[]")
                if player_matches_selection(
                    {**p, **classify_player_categories(p)} if not p.get("primary_category") else p,
                    sel_categories,
                    sel_subcategories,
                )
            ]
        else:
            pool_raw = []
        for idx, item in enumerate(pool_raw):
            if not item.get("primary_category"):
                pool_raw[idx] = {**item, **classify_player_categories(item)}

        team_states = json.loads(room.team_states_json)
        participants = self.repo.list_participants(room_id)
        if viewer_participant is None and current_user is not None:
            auth_uid = _norm_id(current_user.user_id)
            if auth_uid:
                viewer_participant = next(
                    (p for p in participants if _norm_id(p.user_id) == auth_uid),
                    None,
                )
                if viewer_participant is None and _norm_id(room.created_by_user_id) == auth_uid:
                    viewer_participant = next(
                        (p for p in participants if _norm_id(p.participant_id) == _norm_id(room.host_participant_id)),
                        None,
                    )
        bids = self.repo.list_bids(room_id, limit=60)
        results = self.repo.list_results(room_id)
        chat_rows = self.repo.list_chat_messages(room_id, limit=120)

        result_by_pid = {r.player_id: r.status for r in results}
        cat_stats: Dict[str, Dict[str, Any]] = {
            cat_id: {
                "included": cat_id in included_cats,
                "total": 0,
                "sold": 0,
                "unsold": 0,
                "pending": 0,
            }
            for cat_id in ("Batsman", "Wicketkeeper", "Fast Bowler", "Spin Bowler", "All-Rounder")
        }
        for item in pool_raw:
            p_cat = item.get("primary_category", "Batsman")
            if p_cat not in cat_stats:
                continue
            if not cat_stats[p_cat]["included"]:
                continue
            cat_stats[p_cat]["total"] += 1
            st = result_by_pid.get(item["player_id"])
            if st == "SOLD":
                cat_stats[p_cat]["sold"] += 1
            elif st == "UNSOLD":
                cat_stats[p_cat]["unsold"] += 1
            else:
                cat_stats[p_cat]["pending"] += 1

        sold_total = sum(v["sold"] for v in cat_stats.values())
        unsold_total = sum(v["unsold"] for v in cat_stats.values())
        pending_total = sum(v["pending"] for v in cat_stats.values())

        current_player = (
            queue[room.current_player_index]
            if 0 <= room.current_player_index < len(queue)
            else None
        )
        if current_player and (not included_cats or not player_matches_selection(current_player, sel_categories, sel_subcategories)):
            current_player = None

        # Enrich current_player and pool items with AI ranking, capped status, & image URLs
        pool_pids = {p.get("player_id") for p in pool_raw if p.get("player_id")}
        if current_player and current_player.get("player_id"):
            pool_pids.add(current_player["player_id"])
        rank_by_pid = (
            {
                r.player_id: r
                for r in self.db.query(AiPlayerRankingModel)
                .filter(AiPlayerRankingModel.player_id.in_(pool_pids))
                .all()
            }
            if pool_pids
            else {}
        )
        stats_by_pid = (
            {
                st.player_id: st
                for st in self.db.query(PlayerStatisticsModel)
                .filter(PlayerStatisticsModel.player_id.in_(pool_pids))
                .all()
            }
            if pool_pids
            else {}
        )
        img_by_pid = (
            {
                pl.player_id: pl.image_url
                for pl in self.db.query(PlayerModel.player_id, PlayerModel.image_url)
                .filter(PlayerModel.player_id.in_(pool_pids))
                .all()
            }
            if pool_pids
            else {}
        )
        if current_player:
            cpid = current_player["player_id"]
            rk = rank_by_pid.get(cpid)
            st_row = stats_by_pid.get(cpid)
            full_cls = classify_player_full(current_player)
            current_player = {
                **current_player,
                "image_url": current_player.get("image_url") or img_by_pid.get(cpid),
                "capped_status": current_player.get("capped_status") or full_cls["capped_status"],
                "nationality_group": current_player.get("nationality_group") or full_cls["nationality_group"],
                "display_role": current_player.get("display_role") or full_cls["display_role"],
                "ai_rank": current_player.get("ai_rank") or (rk.ranking_position if rk else None),
                "role_rank": current_player.get("role_rank") or (rk.role_rank if rk else None),
                "overall_score": current_player.get("overall_score") or (rk.overall_score if rk else None),
                "ranking_explanation": current_player.get("ranking_explanation") or (rk.ranking_explanation if rk else None),
                "ranking_breakdown": current_player.get("ranking_breakdown") or (json.loads(rk.breakdown_json) if rk else None),
                "recent_matches": current_player.get("recent_matches") or (st_row.recent_matches if st_row else 0),
                "recent_runs": current_player.get("recent_runs") or (st_row.recent_runs if st_row else 0),
                "recent_wickets": current_player.get("recent_wickets") or (st_row.recent_wickets if st_row else 0),
            }

        auction_sets = MegaAuctionSetService(self.db).list_sets(room_id)
        current_set_info = (
            {
                "set_id": current_player.get("set_id"),
                "set_code": current_player.get("set_code"),
                "set_name": current_player.get("set_name"),
            }
            if current_player and current_player.get("set_code")
            else None
        )
        min_next_bid = None
        if current_player:
            min_next_bid = (
                float(current_player["base_price_cr"])
                if not room.current_highest_team
                else round(float(room.current_bid_cr) + float(room.bid_increment_cr), 2)
            )

        human_teams = {p.assigned_team: p.username for p in participants if p.assigned_team}
        selected_ai = set(json.loads(room.ai_selected_teams_json or "[]"))
        ai_enabled = bool(room.ai_bidding_enabled) and not bool(room.ai_paused)
        enriched_teams = []
        for code in ACTIVE_FRANCHISES.keys():
            ts = team_states.get(code, {})
            owner = human_teams.get(code)
            is_ai_active = (
                ai_enabled
                and not owner
                and (bool(room.ai_unassigned_enabled) or code in selected_ai)
            )
            enriched_teams.append(
                {
                    **ts,
                    "controller": "HUMAN" if owner else ("AI" if is_ai_active else "MANUAL"),
                    "ai_active": is_ai_active,
                    "owner_username": owner,
                    "squad_count": len(ts.get("squad", [])),
                }
            )

        return {
            "room_id": room.room_id,
            "title": room.title,
            "season": room.season,
            "auction_type": room.auction_type,
            "game_mode": room.game_mode,
            "status": room.status,
            "host_participant_id": room.host_participant_id,
            "created_by_user_id": room.created_by_user_id,
            "host_name": room.host_name,
            "max_participants": room.max_participants,
            "default_purse_cr": room.default_purse_cr,
            "squad_limit": room.squad_limit,
            "overseas_limit": room.overseas_limit,
            "bid_increment_cr": room.bid_increment_cr,
            "timer_seconds": room.timer_seconds,
            "anti_snipe_seconds": room.anti_snipe_seconds,
            "ai_bidding_enabled": bool(room.ai_bidding_enabled),
            "ai_unassigned_enabled": bool(room.ai_unassigned_enabled),
            "ai_selected_teams": sorted(selected_ai),
            "ai_paused": bool(room.ai_paused),
            "bid_sequence": int(room.bid_sequence or 0),
            "invite_revoked": bool(room.invite_revoked),
            "invite_expires_at": room.invite_expires_at,
            "selected_categories": sel_categories,
            "selected_subcategories": sel_subcategories,
            "category_selection_locked": bool(room.category_selection_locked),
            "category_selection_updated_at": room.category_selection_updated_at,
            "unsold_round_number": int(room.unsold_round_number or 0),
            "category_progress": {
                "total": len(pool_raw),
                "sold": sold_total,
                "unsold": unsold_total,
                "pending": pending_total,
                "can_start_unsold_round": unsold_total > 0,
                "by_category": [
                    {"category": k, **v} for k, v in cat_stats.items()
                ],
            },
            "category_player_pool": [
                {
                    "player_id": p["player_id"],
                    "name": p.get("full_name") or p["name"],
                    "image_url": p.get("image_url") or img_by_pid.get(p["player_id"]),
                    "role": p.get("role"),
                    "display_role": p.get("display_role") or ("Batter" if p.get("primary_category") == "Batsman" else p.get("primary_category")),
                    "primary_category": p.get("primary_category"),
                    "subcategory": p.get("subcategory"),
                    "is_overseas": bool(p.get("is_overseas")),
                    "nationality": p.get("nationality") or "India",
                    "nationality_group": p.get("nationality_group") or ("Overseas" if p.get("is_overseas") else "Indian"),
                    "capped_status": p.get("capped_status") or classify_player_full(p)["capped_status"],
                    "previous_team": p.get("previous_team") or "IPL Pool",
                    "matches": int(p.get("matches", 0) or 0),
                    "runs": int(p.get("runs", 0) or 0),
                    "batting_average": float(p.get("batting_average", 0.0) or 0.0),
                    "strike_rate": float(p.get("strike_rate", 0.0) or 0.0),
                    "wickets": int(p.get("wickets", 0) or 0),
                    "economy": float(p.get("economy", 0.0) or 0.0),
                    "base_price_cr": p.get("base_price_cr", 1.0),
                    "impact_score": p.get("impact_score", 0.0),
                    "ai_rank": p.get("ai_rank") or (rank_by_pid[p["player_id"]].ranking_position if p["player_id"] in rank_by_pid else None),
                    "overall_score": p.get("overall_score") or (rank_by_pid[p["player_id"]].overall_score if p["player_id"] in rank_by_pid else None),
                    "set_code": p.get("set_code"),
                    "set_name": p.get("set_name"),
                    "sequence_no": p.get("sequence_no"),
                    "pool_status": result_by_pid.get(p["player_id"], "PENDING"),
                }
                for p in pool_raw
            ],
            "auction_sets": auction_sets,
            "current_set": current_set_info,
            "current_player_index": room.current_player_index,
            "total_players": len(queue),
            "current_player": current_player,
            "current_bid_cr": float(room.current_bid_cr or 0.0),
            "current_highest_team": room.current_highest_team,
            "min_next_bid_cr": min_next_bid,
            "timer_ends_at": room.timer_ends_at,
            "remaining_seconds": round(_remaining_seconds(room.timer_ends_at), 1)
            if room.status == "live"
            else 0.0,
            "teams": enriched_teams,
            "participants": [
                {
                    "participant_id": p.participant_id,
                    "username": p.username,
                    "role": p.role,
                    "assigned_team": p.assigned_team,
                    "is_ready": bool(p.is_ready),
                    "is_connected": bool(p.is_connected),
                }
                for p in participants
            ],
            "bids": [
                {
                    "id": b.id,
                    "player_id": b.player_id,
                    "player_name": b.player_name,
                    "team_code": b.team_code,
                    "bidder_name": b.bidder_name,
                    "is_ai": bool(b.is_ai),
                    "bid_amount_cr": b.bid_amount_cr,
                    "bid_sequence": int(b.bid_sequence or 0),
                    "created_at": b.created_at,
                }
                for b in bids
            ],
            "results": [
                {
                    "player_id": r.player_id,
                    "player_name": r.player_name,
                    "role": r.role,
                    "is_overseas": bool(r.is_overseas),
                    "status": r.status,
                    "winning_team": r.winning_team,
                    "winning_bid_cr": r.winning_bid_cr,
                    "base_price_cr": r.base_price_cr,
                    "finalized_at": r.finalized_at,
                }
                for r in results
            ],
            "chat_messages": [serialize_chat_message(m) for m in chat_rows],
            "viewer": {
                "participant_id": viewer_participant.participant_id if viewer_participant else None,
                "username": (
                    viewer_participant.username
                    if viewer_participant
                    else (current_user.username if current_user else None)
                ),
                "is_host": bool(
                    (viewer_participant and viewer_participant.role == "host")
                    or (
                        current_user is not None
                        and (
                            _norm_id(current_user.role).lower() == "admin"
                            or (_norm_id(room.created_by_user_id) and _norm_id(room.created_by_user_id) == _norm_id(current_user.user_id))
                        )
                    )
                ),
                "assigned_team": viewer_participant.assigned_team if viewer_participant else None,
                "is_ready": bool(viewer_participant.is_ready) if viewer_participant else False,
            },
        }
