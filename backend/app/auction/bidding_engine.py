import json
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.auction.ai_bidding_agent import select_next_ai_bidder
from app.auction.auction_repository import AuctionRepository
from app.auction.auction_validator import validate_bid_rules
from app.auction.category_classifier import parse_selected_categories_json, player_matches_selection
from app.models.db_models import (
    AuctionBidModel,
    AuctionQueueModel,
    AuctionResultModel,
    AuctionRoomModel,
    AuctionSetModel,
    AuctionSetPlayerModel,
)

_ROOM_LOCKS: Dict[str, RLock] = {}
_LOCK_GUARD = RLock()


def get_room_lock(room_id: str) -> RLock:
    with _LOCK_GUARD:
        if room_id not in _ROOM_LOCKS:
            _ROOM_LOCKS[room_id] = RLock()
        return _ROOM_LOCKS[room_id]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _remaining_seconds(timer_ends_at: Optional[str]) -> float:
    if not timer_ends_at:
        return 0.0
    end_dt = datetime.fromisoformat(timer_ends_at)
    if end_dt.tzinfo is None:
        end_dt = end_dt.replace(tzinfo=timezone.utc)
    return max(0.0, (end_dt - _utcnow()).total_seconds())


class BiddingEngine:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AuctionRepository(db)

    def _get_current_player(self, room: AuctionRoomModel, queue: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if 0 <= room.current_player_index < len(queue):
            return queue[room.current_player_index]
        return None

    def place_bid(
        self,
        room_id: str,
        team_code: str,
        requested_amount_cr: Optional[float] = None,
        participant_id: Optional[str] = None,
        bidder_name: str = "AI Agent",
        is_human: bool = True,
        participant_assigned_team: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        expected_sequence: Optional[int] = None,
    ) -> Dict[str, Any]:
        lock = get_room_lock(room_id)
        with lock:
            try:
                room = self.repo.get_room(room_id, for_update=True)
                if not room:
                    raise HTTPException(status_code=404, detail="Auction room not found.")

                # Idempotent duplicate-request protection
                clean_idem = idempotency_key.strip() if idempotency_key else None
                if clean_idem:
                    existing_bid = (
                        self.db.query(AuctionBidModel)
                        .filter(
                            AuctionBidModel.room_id == room_id,
                            AuctionBidModel.idempotency_key == clean_idem,
                        )
                        .first()
                    )
                    if existing_bid:
                        return {
                            "event": "bid_placed",
                            "duplicate": True,
                            "room_id": room_id,
                            "player_id": existing_bid.player_id,
                            "player_name": existing_bid.player_name,
                            "team_code": existing_bid.team_code,
                            "bidder_name": existing_bid.bidder_name,
                            "is_ai": bool(existing_bid.is_ai),
                            "bid_amount_cr": existing_bid.bid_amount_cr,
                            "bid_sequence": int(existing_bid.bid_sequence or 0),
                            "timer_extended": False,
                            "timer_ends_at": room.timer_ends_at,
                            "remaining_seconds": round(_remaining_seconds(room.timer_ends_at), 1),
                            "created_at": existing_bid.created_at,
                        }

                # Optimistic sequence check if client supplied expected_sequence
                current_seq = int(room.bid_sequence or 0)
                if expected_sequence is not None and expected_sequence != current_seq:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Auction bid state advanced before your request arrived. Please review the latest price.",
                    )

                queue = json.loads(room.player_queue_json)
                team_states = json.loads(room.team_states_json)
                current_player = self._get_current_player(room, queue)
                sel_cats, sel_subs = parse_selected_categories_json(room.selected_categories_json)
                if current_player and (
                    not (sel_cats or sel_subs)
                    or not player_matches_selection(current_player, sel_cats, sel_subs)
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Current player does not belong to the room's selected categories.",
                    )
                sold_ids = self.repo.get_sold_player_ids(room_id)

                t_code = team_code.upper().strip()
                t_state = team_states.get(t_code, {})

                # Enforce AI bidding rules server-side even on direct AI invocations
                if not is_human:
                    if not int(room.ai_bidding_enabled or 0) or int(room.ai_paused or 0):
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="AI bidding is disabled or paused for this room.",
                        )

                bid_amount = validate_bid_rules(
                    room_status=room.status,
                    game_mode=room.game_mode,
                    squad_limit=room.squad_limit,
                    overseas_limit=room.overseas_limit,
                    bid_increment_cr=room.bid_increment_cr,
                    current_player=current_player,
                    current_bid_cr=room.current_bid_cr,
                    current_highest_team=room.current_highest_team,
                    team_code=t_code,
                    team_state=t_state,
                    requested_amount_cr=requested_amount_cr,
                    already_sold_player_ids=sold_ids,
                    is_human=is_human,
                    participant_assigned_team=participant_assigned_team,
                )

                now = _utcnow()
                now_iso = now.isoformat()
                next_seq = current_seq + 1
                room.bid_sequence = next_seq
                room.current_bid_cr = bid_amount
                room.current_highest_team = t_code
                room.current_highest_participant_id = participant_id

                # Anti-sniping timer extension
                rem = _remaining_seconds(room.timer_ends_at)
                extended = False
                if rem < room.anti_snipe_seconds:
                    room.timer_ends_at = (now + timedelta(seconds=room.anti_snipe_seconds)).isoformat()
                    extended = True
                room.updated_at = now_iso

                bid_row = AuctionBidModel(
                    room_id=room_id,
                    player_id=current_player["player_id"],
                    player_name=current_player.get("full_name") or current_player["name"],
                    team_code=t_code,
                    participant_id=participant_id,
                    bidder_name=bidder_name,
                    is_ai=0 if is_human else 1,
                    bid_amount_cr=bid_amount,
                    bid_sequence=next_seq,
                    idempotency_key=clean_idem,
                    created_at=now_iso,
                )
                self.db.add(bid_row)
                self.db.commit()
                self.db.refresh(bid_row)

                return {
                    "event": "bid_placed",
                    "duplicate": False,
                    "room_id": room_id,
                    "player_id": current_player["player_id"],
                    "player_name": bid_row.player_name,
                    "team_code": t_code,
                    "bidder_name": bidder_name,
                    "is_ai": not is_human,
                    "bid_amount_cr": bid_amount,
                    "bid_sequence": next_seq,
                    "timer_extended": extended,
                    "timer_ends_at": room.timer_ends_at,
                    "remaining_seconds": round(_remaining_seconds(room.timer_ends_at), 1),
                    "created_at": now_iso,
                }
            except HTTPException:
                self.db.rollback()
                raise
            except Exception as exc:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Bid transaction failed: {exc}",
                )

    def finalize_current_player(self, room_id: str, force_unsold: bool = False) -> Dict[str, Any]:
        """
        Atomically awards the current player to the highest valid bidder (or marks UNSOLD),
        deducts purse, updates squad ownership, records AuctionResultModel, and advances
        to the next player in the queue.
        """
        lock = get_room_lock(room_id)
        with lock:
            try:
                room = self.repo.get_room(room_id, for_update=True)
                if not room:
                    raise HTTPException(status_code=404, detail="Auction room not found.")

                queue = json.loads(room.player_queue_json)
                team_states = json.loads(room.team_states_json)
                current_player = self._get_current_player(room, queue)
                if not current_player:
                    room.status = "completed"
                    room.timer_ends_at = None
                    self.db.commit()
                    return {"event": "auction_completed", "room_id": room_id}

                pid = current_player["player_id"]
                existing_result = (
                    self.db.query(AuctionResultModel)
                    .filter(AuctionResultModel.room_id == room_id, AuctionResultModel.player_id == pid)
                    .first()
                )
                now = _utcnow()
                now_iso = now.isoformat()

                if existing_result:
                    result_payload = {
                        "event": "player_finalized",
                        "status": existing_result.status,
                        "player_id": pid,
                        "player_name": existing_result.player_name,
                        "winning_team": existing_result.winning_team,
                        "winning_bid_cr": existing_result.winning_bid_cr,
                    }
                else:
                    winner = None if force_unsold else room.current_highest_team
                    winning_bid = float(room.current_bid_cr or 0.0) if winner else 0.0
                    pname = current_player.get("full_name") or current_player["name"]
                    base_price = float(current_player.get("base_price_cr", 1.0))

                    if winner and winner in team_states:
                        t_state = team_states[winner]
                        already_owned = any(
                            any(m.get("player_id") == pid for m in ts.get("squad", []))
                            for ts in team_states.values()
                        )
                        if (
                            not already_owned
                            and t_state["remaining_purse_cr"] >= winning_bid - 1e-6
                            and len(t_state["squad"]) < room.squad_limit
                            and (not current_player.get("is_overseas") or t_state["overseas_count"] < room.overseas_limit)
                        ):
                            t_state["remaining_purse_cr"] = round(t_state["remaining_purse_cr"] - winning_bid, 2)
                            t_state["squad"].append(
                                {
                                    "player_id": pid,
                                    "name": pname,
                                    "role": current_player["role"],
                                    "primary_category": current_player.get("primary_category"),
                                    "subcategory": current_player.get("subcategory"),
                                    "is_overseas": bool(current_player.get("is_overseas")),
                                    "price_cr": winning_bid,
                                }
                            )
                            if current_player.get("is_overseas"):
                                t_state["overseas_count"] = int(t_state.get("overseas_count", 0)) + 1
                            outcome_status = "SOLD"
                        else:
                            winner = None
                            winning_bid = 0.0
                            outcome_status = "UNSOLD"
                    else:
                        winner = None
                        winning_bid = 0.0
                        outcome_status = "UNSOLD"

                    res_row = AuctionResultModel(
                        room_id=room_id,
                        player_id=pid,
                        player_name=pname,
                        role=current_player["role"],
                        is_overseas=1 if current_player.get("is_overseas") else 0,
                        status=outcome_status,
                        winning_team=winner,
                        winning_bid_cr=winning_bid,
                        base_price_cr=base_price,
                        finalized_at=now_iso,
                    )
                    self.db.add(res_row)
                    self.db.query(AuctionQueueModel).filter(
                        AuctionQueueModel.room_id == room_id,
                        AuctionQueueModel.player_id == pid,
                    ).update({"pool_status": outcome_status}, synchronize_session=False)
                    room_set_ids = [
                        r[0]
                        for r in self.db.query(AuctionSetModel.set_id)
                        .filter(AuctionSetModel.room_id == room_id)
                        .all()
                    ]
                    if room_set_ids:
                        self.db.query(AuctionSetPlayerModel).filter(
                            AuctionSetPlayerModel.set_id.in_(room_set_ids),
                            AuctionSetPlayerModel.player_id == pid,
                        ).update({"status": outcome_status}, synchronize_session=False)
                    result_payload = {
                        "event": "player_finalized",
                        "status": outcome_status,
                        "player_id": pid,
                        "player_name": pname,
                        "winning_team": winner,
                        "winning_bid_cr": winning_bid,
                        "role": current_player["role"],
                    }

                next_idx = room.current_player_index + 1
                sel_cats, sel_subs = parse_selected_categories_json(room.selected_categories_json)
                sold_ids = self.repo.get_sold_player_ids(room_id)
                while next_idx < len(queue):
                    cand = queue[next_idx]
                    c_pid = cand.get("player_id")
                    if c_pid and c_pid not in sold_ids and (
                        not (sel_cats or sel_subs)
                        or player_matches_selection(cand, sel_cats, sel_subs)
                    ):
                        break
                    next_idx += 1

                room.team_states_json = json.dumps(team_states)
                room.current_player_index = next_idx
                room.current_bid_cr = 0.0
                room.current_highest_team = None
                room.current_highest_participant_id = None
                room.bid_sequence = int(room.bid_sequence or 0) + 1
                room.updated_at = now_iso

                if next_idx < len(queue):
                    next_p = queue[next_idx]
                    room.current_player_id = next_p["player_id"]
                    room.timer_ends_at = (
                        (now + timedelta(seconds=room.timer_seconds)).isoformat()
                        if room.status == "live"
                        else None
                    )
                    result_payload["next_player_id"] = next_p["player_id"]
                    result_payload["next_player"] = next_p
                    result_payload["auction_completed"] = False
                else:
                    room.current_player_id = None
                    room.status = "completed"
                    room.timer_ends_at = None
                    result_payload["auction_completed"] = True

                self.db.commit()
                return result_payload
            except HTTPException:
                self.db.rollback()
                raise
            except Exception as exc:
                self.db.rollback()
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to finalize auction player: {exc}",
                )

    def get_eligible_ai_teams(self, room: AuctionRoomModel, team_states: Dict[str, Any]) -> List[str]:
        """
        Determines which teams are strictly permitted to place AI bids:
        - Returns [] when AI bidding is disabled or paused.
        - Never includes any human-controlled franchise.
        - Respects ai_unassigned_enabled and ai_selected_teams_json.
        """
        if not int(room.ai_bidding_enabled or 0) or int(room.ai_paused or 0):
            return []

        participants = self.repo.list_participants(room.room_id)
        human_teams = {p.assigned_team for p in participants if p.assigned_team}
        selected_ai = {str(c).upper().strip() for c in json.loads(room.ai_selected_teams_json or "[]")}

        eligible: List[str] = []
        for code in team_states.keys():
            if code in human_teams:
                continue
            if int(room.ai_unassigned_enabled or 0) == 1 or code in selected_ai:
                eligible.append(code)
        return eligible

    def run_single_ai_bid_step(self, room_id: str) -> Optional[Dict[str, Any]]:
        """Runs one AI agent bidding turn ONLY if AI bidding is explicitly enabled and eligible."""
        lock = get_room_lock(room_id)
        with lock:
            room = self.repo.get_room(room_id)
            if not room or room.status != "live":
                return None
            if not int(room.ai_bidding_enabled or 0) or int(room.ai_paused or 0):
                return None

            queue = json.loads(room.player_queue_json)
            team_states = json.loads(room.team_states_json)
            current_player = self._get_current_player(room, queue)
            if not current_player:
                return None

            ai_teams = self.get_eligible_ai_teams(room, team_states)
            if not ai_teams:
                return None

            remaining_queue = queue[room.current_player_index :]
            choice = select_next_ai_bidder(
                room_id=room_id,
                team_states=team_states,
                ai_teams=ai_teams,
                current_player=current_player,
                current_bid_cr=room.current_bid_cr,
                current_highest_team=room.current_highest_team,
                bid_increment_cr=room.bid_increment_cr,
                remaining_queue=remaining_queue,
                squad_limit=room.squad_limit,
                overseas_limit=room.overseas_limit,
            )
            if not choice:
                return None

            ai_team, next_amount = choice
            return self.place_bid(
                room_id=room_id,
                team_code=ai_team,
                requested_amount_cr=next_amount,
                participant_id=None,
                bidder_name=f"{ai_team} AI Agent",
                is_human=False,
            )
