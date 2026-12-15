import json
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.auction.ai_bidding_agent import estimate_expected_value_cr
from app.auction.auction_repository import AuctionRepository
from app.auction.category_classifier import VALID_CATEGORY_IDS, classify_player_full
from app.models.db_models import (
    AiPlayerRankingModel,
    AuctionQueueModel,
    AuctionResultModel,
    AuctionRoomModel,
    AuctionSetModel,
    AuctionSetPlayerModel,
    PlayerModel,
    PlayerRoleModel,
    PlayerStatisticsModel,
    PlayerStatusModel,
    UserModel,
)
from app.services.ranking_service import PlayerRankingService

SET_DEFINITIONS: List[Dict[str, Any]] = [
    {"set_code": "SET_01", "set_order": 1, "set_name": "SET 01 – MARQUEE PLAYERS"},
    {"set_code": "SET_02", "set_order": 2, "set_name": "SET 02 – CAPPED BATTERS"},
    {"set_code": "SET_03", "set_order": 3, "set_name": "SET 03 – UNCAPPED BATTERS"},
    {"set_code": "SET_04", "set_order": 4, "set_name": "SET 04 – WICKETKEEPERS"},
    {"set_code": "SET_05", "set_order": 5, "set_name": "SET 05 – ALL-ROUNDERS"},
    {"set_code": "SET_06", "set_order": 6, "set_name": "SET 06 – CAPPED FAST BOWLERS"},
    {"set_code": "SET_07", "set_order": 7, "set_name": "SET 07 – UNCAPPED FAST BOWLERS"},
    {"set_code": "SET_08", "set_order": 8, "set_name": "SET 08 – CAPPED SPIN BOWLERS"},
    {"set_code": "SET_09", "set_order": 9, "set_name": "SET 09 – UNCAPPED SPIN BOWLERS"},
    {"set_code": "SET_10", "set_order": 10, "set_name": "SET 10 – ACCELERATED ROUND"},
]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize_mega_player_entry(
    p: PlayerModel,
    rank_row: Optional[AiPlayerRankingModel],
    role_row: Optional[PlayerRoleModel],
    status_row: Optional[PlayerStatusModel],
    stats_row: Optional[PlayerStatisticsModel],
    set_code: str,
    set_name: str,
    set_id: str,
    sequence_no: int,
) -> Dict[str, Any]:
    cls_info = classify_player_full(p)
    primary_cat = role_row.primary_role if role_row else cls_info["primary_category"]
    subcat = role_row.subcategory if role_row else cls_info["subcategory"]
    tags = json.loads(role_row.secondary_roles_json or "[]") if role_row else cls_info["category_tags"]
    nat = status_row.nationality if status_row else cls_info["nationality"]
    nat_group = status_row.nationality_group if status_row else cls_info["nationality_group"]
    is_os = bool(status_row.is_overseas) if status_row else cls_info["is_overseas"]
    capped = status_row.capped_status if status_row else cls_info["capped_status"]
    base_cr = float(p.base_price_cr or 1.0)
    if base_cr <= 0:
        base_cr = 0.5

    payload: Dict[str, Any] = {
        "player_id": p.player_id,
        "name": p.name,
        "full_name": p.full_name or p.name,
        "image_url": p.image_url,
        "nationality": nat,
        "nationality_group": nat_group,
        "is_overseas": is_os,
        "capped_status": capped,
        "status_source": status_row.status_source if status_row else cls_info["status_source"],
        "age": p.age,
        "role": p.role,
        "display_role": "Batter" if primary_cat == "Batsman" else primary_cat,
        "primary_category": primary_cat,
        "subcategory": subcat,
        "category_tags": tags,
        "previous_team": p.current_team or "IPL Pool",
        "matches": int(p.matches or 0),
        "runs": int(p.runs or 0),
        "batting_average": round(float(p.batting_average or 0.0), 1),
        "strike_rate": round(float(p.strike_rate or 0.0), 1),
        "wickets": int(p.wickets or 0),
        "economy": round(float(p.economy or 0.0), 2),
        "bowling_average": round(float(p.bowling_average or 0.0), 1),
        "impact_score": round(float(p.impact_score or 0.0), 1),
        "recent_form_score": round(float(p.recent_form_score or 0.0), 1),
        "consistency_score": round(float(p.consistency_score or 0.0), 1),
        "base_price_cr": base_cr,
        "recent_matches": int(stats_row.recent_matches) if stats_row else 0,
        "recent_runs": int(stats_row.recent_runs) if stats_row else 0,
        "recent_wickets": int(stats_row.recent_wickets) if stats_row else 0,
        "recent_strike_rate": float(stats_row.recent_strike_rate) if stats_row else 0.0,
        "recent_economy": float(stats_row.recent_economy) if stats_row else 0.0,
        "ai_rank": int(rank_row.ranking_position) if rank_row else 999,
        "role_rank": int(rank_row.role_rank) if rank_row else 999,
        "overall_score": round(float(rank_row.overall_score), 2) if rank_row else round(float(p.impact_score or 0.0), 2),
        "role_score": round(float(rank_row.role_score), 2) if rank_row else round(float(p.impact_score or 0.0), 2),
        "ranking_breakdown": json.loads(rank_row.breakdown_json or "{}") if rank_row else {},
        "ranking_explanation": rank_row.ranking_explanation if rank_row else "",
        "model_version": rank_row.model_version if rank_row else "aurora-ai-ranker-v2.0",
        "data_freshness": rank_row.data_freshness if rank_row else p.updated_at,
        "set_id": set_id,
        "set_code": set_code,
        "set_name": set_name,
        "sequence_no": sequence_no,
    }
    payload["expected_value_cr"] = estimate_expected_value_cr(payload)
    return payload


class MegaAuctionSetService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AuctionRepository(db)

    def _assert_host_if_room(
        self,
        room_id: Optional[str],
        host_participant: Optional[Any],
        current_user: Optional[UserModel],
        check_lock: bool = True,
    ) -> Optional[AuctionRoomModel]:
        if not room_id:
            return None
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Auction room not found.")
        auth_uid = str(current_user.user_id).strip() if current_user else ""
        auth_role = str(current_user.role).strip().lower() if current_user else ""
        is_allowed = (
            auth_role == "admin"
            or (auth_uid and str(room.created_by_user_id or "").strip() == auth_uid)
            or (host_participant is not None and str(host_participant.role).lower() == "host")
        )
        if not is_allowed:
            raise HTTPException(
                status_code=403,
                detail="Only the room host can configure or confirm auction sets.",
            )
        if check_lock and (int(room.category_selection_locked or 0) == 1 or room.status in ("live", "paused")):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Auction sets are locked once bidding begins.",
            )
        return room

    def generate_sets(
        self,
        *,
        room_id: Optional[str] = None,
        top_k: int = 10,
        accelerated_limit: int = 25,
        include_set_codes: Optional[List[str]] = None,
        host_participant: Optional[Any] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        room = self._assert_host_if_room(room_id, host_participant, current_user, check_lock=True)
        PlayerRankingService(self.db).ensure_populated()

        # Fetch all eligible ranked players ordered by AI overall ranking
        joined = (
            self.db.query(
                PlayerModel,
                AiPlayerRankingModel,
                PlayerRoleModel,
                PlayerStatusModel,
                PlayerStatisticsModel,
            )
            .join(AiPlayerRankingModel, AiPlayerRankingModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerRoleModel, PlayerRoleModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerStatusModel, PlayerStatusModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerStatisticsModel, PlayerStatisticsModel.player_id == PlayerModel.player_id)
            .filter(PlayerModel.matches >= 5)
            .order_by(AiPlayerRankingModel.ranking_position.asc())
            .all()
        )
        if not joined:
            raise HTTPException(status_code=400, detail="No ranked players available to build auction sets.")

        sold_ids = self.repo.get_sold_player_ids(room_id) if room_id else set()
        candidates = []
        for p, rk, rl, st, stat in joined:
            if p.player_id in sold_ids:
                continue
            if room and room.auction_type == "Mini Auction" and int(p.auction_available or 0) == 0:
                continue
            cls_info = classify_player_full(p)
            primary_cat = rl.primary_role if rl else cls_info["primary_category"]
            nat_group = st.nationality_group if st else cls_info["nationality_group"]
            capped = st.capped_status if st else cls_info["capped_status"]
            candidates.append(
                {
                    "player": p,
                    "rank": rk,
                    "role": rl,
                    "status": st,
                    "stats": stat,
                    "primary_category": primary_cat,
                    "nationality_group": nat_group,
                    "capped_status": capped,
                    "ai_rank": int(rk.ranking_position),
                    "overall_score": float(rk.overall_score),
                }
            )

        selected_codes = {c.upper().strip() for c in include_set_codes} if include_set_codes else None
        used_pids: Set[str] = set()

        def pick_group(predicate, limit: int) -> List[dict]:
            picks = []
            for item in candidates:
                pid = item["player"].player_id
                if pid in used_pids:
                    continue
                if predicate(item):
                    picks.append(item)
                    if len(picks) >= limit:
                        break
            for item in picks:
                used_pids.add(item["player"].player_id)
            return picks

        def mix_by_ai_rank(items: List[dict]) -> List[dict]:
            return sorted(items, key=lambda x: (x["ai_rank"], -x["overall_score"]))

        # Clear any unconfirmed generated sets for this room before creating fresh batch
        if room_id:
            self.db.query(AuctionSetModel).filter(AuctionSetModel.room_id == room_id).delete(
                synchronize_session=False
            )
            self.db.flush()

        now_iso = _utcnow_iso()
        generated_sets_out: List[Dict[str, Any]] = []

        for sdef in SET_DEFINITIONS:
            code = sdef["set_code"]
            if selected_codes is not None and code not in selected_codes:
                continue

            if code == "SET_01":
                picked = pick_group(lambda x: x["capped_status"] == "Capped", top_k)
                if len(picked) < top_k:
                    picked += pick_group(lambda _x: True, top_k - len(picked))
                picked = mix_by_ai_rank(picked)
            elif code == "SET_02":
                ind = pick_group(lambda x: x["primary_category"] == "Batsman" and x["capped_status"] == "Capped" and x["nationality_group"] == "Indian", top_k)
                ovs = pick_group(lambda x: x["primary_category"] == "Batsman" and x["capped_status"] == "Capped" and x["nationality_group"] == "Overseas", top_k)
                picked = mix_by_ai_rank(ind + ovs)
            elif code == "SET_03":
                picked = mix_by_ai_rank(
                    pick_group(lambda x: x["primary_category"] == "Batsman" and x["capped_status"] == "Uncapped", top_k)
                )
            elif code == "SET_04":
                grp_picks: List[dict] = []
                for ng in ("Indian", "Overseas"):
                    for cs in ("Capped", "Uncapped"):
                        grp_picks.extend(
                            pick_group(
                                lambda x, _ng=ng, _cs=cs: x["primary_category"] == "Wicketkeeper"
                                and x["nationality_group"] == _ng
                                and x["capped_status"] == _cs,
                                top_k,
                            )
                        )
                picked = mix_by_ai_rank(grp_picks)
            elif code == "SET_05":
                grp_picks = []
                for ng in ("Indian", "Overseas"):
                    for cs in ("Capped", "Uncapped"):
                        grp_picks.extend(
                            pick_group(
                                lambda x, _ng=ng, _cs=cs: x["primary_category"] == "All-Rounder"
                                and x["nationality_group"] == _ng
                                and x["capped_status"] == _cs,
                                top_k,
                            )
                        )
                picked = mix_by_ai_rank(grp_picks)
            elif code == "SET_06":
                ind = pick_group(lambda x: x["primary_category"] == "Fast Bowler" and x["capped_status"] == "Capped" and x["nationality_group"] == "Indian", top_k)
                ovs = pick_group(lambda x: x["primary_category"] == "Fast Bowler" and x["capped_status"] == "Capped" and x["nationality_group"] == "Overseas", top_k)
                picked = mix_by_ai_rank(ind + ovs)
            elif code == "SET_07":
                picked = mix_by_ai_rank(
                    pick_group(lambda x: x["primary_category"] == "Fast Bowler" and x["capped_status"] == "Uncapped", top_k)
                )
            elif code == "SET_08":
                ind = pick_group(lambda x: x["primary_category"] == "Spin Bowler" and x["capped_status"] == "Capped" and x["nationality_group"] == "Indian", top_k)
                ovs = pick_group(lambda x: x["primary_category"] == "Spin Bowler" and x["capped_status"] == "Capped" and x["nationality_group"] == "Overseas", top_k)
                picked = mix_by_ai_rank(ind + ovs)
            elif code == "SET_09":
                picked = mix_by_ai_rank(
                    pick_group(lambda x: x["primary_category"] == "Spin Bowler" and x["capped_status"] == "Uncapped", top_k)
                )
            else:  # SET_10 ACCELERATED ROUND
                picked = mix_by_ai_rank(pick_group(lambda _x: True, max(1, accelerated_limit)))

            set_id = f"set-{secrets.token_hex(5)}"
            set_row = AuctionSetModel(
                set_id=set_id,
                room_id=room_id,
                set_code=code,
                set_order=sdef["set_order"],
                set_name=sdef["set_name"],
                top_k=top_k,
                status="pending",
                total_players=len(picked),
                confirmed_at=None,
                created_at=now_iso,
            )
            self.db.add(set_row)
            self.db.flush()

            set_players_out = []
            for seq_idx, item in enumerate(picked, start=1):
                p = item["player"]
                sp = AuctionSetPlayerModel(
                    set_id=set_id,
                    player_id=p.player_id,
                    sequence_order=seq_idx,
                    ai_rank=item["ai_rank"],
                    overall_score=item["overall_score"],
                    nationality_group=item["nationality_group"],
                    capped_status=item["capped_status"],
                    primary_role=item["primary_category"],
                    status="PENDING",
                )
                self.db.add(sp)
                set_players_out.append(
                    _serialize_mega_player_entry(
                        p=p,
                        rank_row=item["rank"],
                        role_row=item["role"],
                        status_row=item["status"],
                        stats_row=item["stats"],
                        set_code=code,
                        set_name=sdef["set_name"],
                        set_id=set_id,
                        sequence_no=seq_idx,
                    )
                )

            generated_sets_out.append(
                {
                    "set_id": set_id,
                    "room_id": room_id,
                    "set_code": code,
                    "set_order": sdef["set_order"],
                    "set_name": sdef["set_name"],
                    "top_k": top_k,
                    "status": "pending",
                    "total_players": len(set_players_out),
                    "indian_count": sum(1 for x in set_players_out if not x["is_overseas"]),
                    "overseas_count": sum(1 for x in set_players_out if x["is_overseas"]),
                    "players": set_players_out,
                }
            )

        self.db.commit()
        return {
            "room_id": room_id,
            "top_k": top_k,
            "total_sets": len(generated_sets_out),
            "total_players": sum(s["total_players"] for s in generated_sets_out),
            "sets": generated_sets_out,
        }

    def list_sets(self, room_id: Optional[str] = None) -> List[Dict[str, Any]]:
        q = self.db.query(AuctionSetModel)
        if room_id:
            q = q.filter(AuctionSetModel.room_id == room_id)
        sets = q.order_by(AuctionSetModel.set_order.asc(), AuctionSetModel.created_at.asc()).all()
        return [self.get_set_detail(s.set_id) for s in sets]

    def get_set_detail(self, set_id: str) -> Dict[str, Any]:
        s = self.db.query(AuctionSetModel).filter(AuctionSetModel.set_id == set_id).first()
        if not s:
            raise HTTPException(status_code=404, detail="Auction set not found.")
        rows = (
            self.db.query(
                AuctionSetPlayerModel,
                PlayerModel,
                AiPlayerRankingModel,
                PlayerRoleModel,
                PlayerStatusModel,
                PlayerStatisticsModel,
            )
            .join(PlayerModel, PlayerModel.player_id == AuctionSetPlayerModel.player_id)
            .outerjoin(AiPlayerRankingModel, AiPlayerRankingModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerRoleModel, PlayerRoleModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerStatusModel, PlayerStatusModel.player_id == PlayerModel.player_id)
            .outerjoin(PlayerStatisticsModel, PlayerStatisticsModel.player_id == PlayerModel.player_id)
            .filter(AuctionSetPlayerModel.set_id == set_id)
            .order_by(AuctionSetPlayerModel.sequence_order.asc())
            .all()
        )
        players_out = []
        for sp, p, rk, rl, st, stat in rows:
            entry = _serialize_mega_player_entry(
                p=p,
                rank_row=rk,
                role_row=rl,
                status_row=st,
                stats_row=stat,
                set_code=s.set_code,
                set_name=s.set_name,
                set_id=s.set_id,
                sequence_no=sp.sequence_order,
            )
            entry["pool_status"] = sp.status
            players_out.append(entry)

        sold_cnt = sum(1 for x in players_out if x["pool_status"] == "SOLD")
        unsold_cnt = sum(1 for x in players_out if x["pool_status"] == "UNSOLD")
        rem_cnt = sum(1 for x in players_out if x["pool_status"] == "PENDING")
        done_cnt = sold_cnt + unsold_cnt
        pct = round((done_cnt / len(players_out)) * 100, 1) if players_out else 0.0

        return {
            "set_id": s.set_id,
            "room_id": s.room_id,
            "set_code": s.set_code,
            "set_order": s.set_order,
            "set_name": s.set_name,
            "top_k": s.top_k,
            "status": s.status,
            "total_players": len(players_out),
            "sold_count": sold_cnt,
            "unsold_count": unsold_cnt,
            "remaining_count": rem_cnt,
            "progress_pct": pct,
            "indian_count": sum(1 for x in players_out if not x["is_overseas"]),
            "overseas_count": sum(1 for x in players_out if x["is_overseas"]),
            "confirmed_at": s.confirmed_at,
            "created_at": s.created_at,
            "players": players_out,
        }

    def confirm_sets_for_room(
        self,
        set_id: str,
        *,
        confirm_all_room_sets: bool = True,
        selected_set_ids: Optional[List[str]] = None,
        host_participant: Optional[Any] = None,
        current_user: Optional[UserModel] = None,
    ) -> Dict[str, Any]:
        target_set = self.db.query(AuctionSetModel).filter(AuctionSetModel.set_id == set_id).first()
        if not target_set:
            raise HTTPException(status_code=404, detail="Auction set not found.")
        room_id = target_set.room_id
        if not room_id:
            target_set.status = "confirmed"
            target_set.confirmed_at = _utcnow_iso()
            self.db.commit()
            return self.get_set_detail(set_id)

        room = self._assert_host_if_room(room_id, host_participant, current_user, check_lock=True)
        now_iso = _utcnow_iso()

        if selected_set_ids:
            chosen_ids = set(selected_set_ids)
            all_room_sets = (
                self.db.query(AuctionSetModel)
                .filter(AuctionSetModel.room_id == room_id)
                .order_by(AuctionSetModel.set_order.asc())
                .all()
            )
            sets_to_confirm = [s for s in all_room_sets if s.set_id in chosen_ids and s.total_players > 0]
            for s in all_room_sets:
                if s.set_id in chosen_ids:
                    s.status = "confirmed"
                    s.confirmed_at = now_iso
                else:
                    s.status = "pending"
                    s.confirmed_at = None
        elif confirm_all_room_sets:
            sets_to_confirm = (
                self.db.query(AuctionSetModel)
                .filter(AuctionSetModel.room_id == room_id, AuctionSetModel.total_players > 0)
                .order_by(AuctionSetModel.set_order.asc())
                .all()
            )
            for s in sets_to_confirm:
                s.status = "confirmed"
                s.confirmed_at = now_iso
        else:
            target_set.status = "confirmed"
            target_set.confirmed_at = now_iso
            sets_to_confirm = (
                self.db.query(AuctionSetModel)
                .filter(
                    AuctionSetModel.room_id == room_id,
                    AuctionSetModel.status == "confirmed",
                    AuctionSetModel.total_players > 0,
                )
                .order_by(AuctionSetModel.set_order.asc())
                .all()
            )

        if not sets_to_confirm:
            raise HTTPException(status_code=400, detail="No eligible players found in confirmed auction sets.")

        sold_ids = self.repo.get_sold_player_ids(room_id)
        self.db.query(AuctionQueueModel).filter(AuctionQueueModel.room_id == room_id).delete(
            synchronize_session=False
        )
        self.db.flush()

        seen_pids: Set[str] = set()
        queue_payloads: List[Dict[str, Any]] = []
        included_categories: Set[str] = set()
        seq = 0

        for s in sets_to_confirm:
            detail = self.get_set_detail(s.set_id)
            for p_entry in detail["players"]:
                pid = p_entry["player_id"]
                if pid in seen_pids or pid in sold_ids:
                    continue
                seen_pids.add(pid)
                seq += 1
                p_entry["sequence_no"] = seq
                if p_entry["primary_category"] in VALID_CATEGORY_IDS:
                    included_categories.add(p_entry["primary_category"])
                queue_payloads.append(p_entry)
                self.db.add(
                    AuctionQueueModel(
                        room_id=room_id,
                        set_id=s.set_id,
                        set_code=s.set_code,
                        set_name=s.set_name,
                        player_id=pid,
                        sequence_no=seq,
                        ai_rank=int(p_entry.get("ai_rank") or seq),
                        overall_score=float(p_entry.get("overall_score") or 0.0),
                        pool_status="PENDING",
                        payload_json=json.dumps(p_entry),
                        created_at=now_iso,
                    )
                )

        if not queue_payloads:
            raise HTTPException(status_code=400, detail="Confirmed sets contain zero eligible players.")

        room.selected_categories_json = json.dumps(
            {
                "categories": sorted(included_categories),
                "subcategories": [],
                "mega_sets": [s.set_code for s in sets_to_confirm],
            }
        )
        room.category_player_pool_json = json.dumps(queue_payloads)
        room.player_queue_json = json.dumps(queue_payloads)
        room.current_player_index = 0
        room.current_player_id = queue_payloads[0]["player_id"]
        room.category_selection_updated_at = now_iso
        room.updated_at = now_iso
        self.db.commit()

        return {
            "room_id": room_id,
            "confirmed_sets": [s.set_code for s in sets_to_confirm],
            "total_queued_players": len(queue_payloads),
        }

    def get_room_queue(self, room_id: str) -> Dict[str, Any]:
        room = self.repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Auction room not found.")
        rows = (
            self.db.query(AuctionQueueModel)
            .filter(AuctionQueueModel.room_id == room_id)
            .order_by(AuctionQueueModel.sequence_no.asc())
            .all()
        )
        if rows:
            items = [json.loads(r.payload_json) for r in rows]
        else:
            items = json.loads(room.player_queue_json or "[]")
        return {
            "room_id": room_id,
            "status": room.status,
            "current_player_index": room.current_player_index,
            "total_players": len(items),
            "queue": items,
        }
