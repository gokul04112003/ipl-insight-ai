import json
from typing import Optional

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Header, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.auction.auction_manager import auction_ws_manager
from app.auction.auction_schemas import (
    CategorySelectionRequest,
    ConfirmAuctionSetRequest,
    CreateAuctionRoomRequest,
    GenerateAuctionSetsRequest,
    HostAssignTeamRequest,
    JoinRoomRequest,
    PlaceBidRequest,
    ReadyToggleRequest,
    ResetAuctionRequest,
    SelectTeamRequest,
    SendChatMessageRequest,
    UpdateAiSettingsRequest,
    UpdateRoomModeRequest,
)
from app.auction.auction_service import AuctionService
from app.auction.auction_sets import MegaAuctionSetService
from app.auction.bidding_engine import BiddingEngine
from app.auction.chat_service import AuctionChatService
from app.core.security import get_optional_current_user, is_authorized_admin, is_user_admin
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.database.connection import get_db, session_scope
from app.database.repositories import IPLRepository
from app.models.db_models import UserModel
from app.schemas.api_schemas import AuctionSimulateRequest
from ml_engine.recommendation.team_matcher import (
    compute_franchise_squad_metrics,
    compute_venue_compatibility,
)

router = APIRouter(prefix="/auction", tags=["Auction"])


def _estimate_base_value_cr(impact_score: float, recent_form: float, matches: int) -> float:
    composite = 0.60 * impact_score + 0.40 * recent_form
    sample_factor = min(1.0, (matches / 15.0) ** 0.4)
    val = ((composite / 100.0) ** 2.1) * 18.5 * sample_factor
    return round(float(np.clip(val, 0.5, 19.5)), 2)


# ---------------------------------------------------------------------------
# Existing Strategy Simulator Endpoints (Preserved)
# ---------------------------------------------------------------------------

@router.get("/pool")
def get_auction_pool(db: Session = Depends(get_db)):
    repo = IPLRepository(db)
    _, players = repo.list_players(sort_by="impact_score", limit=60)
    pool = []
    for p in players:
        if p.matches < 5:
            continue
        pool.append(
            {
                "player_id": p.player_id,
                "name": p.name,
                "full_name": p.full_name or p.name,
                "nationality": p.nationality or "India",
                "is_overseas": bool(p.is_overseas),
                "age": p.age,
                "role": p.role,
                "current_team": p.current_team,
                "auction_available": bool(p.auction_available if p.auction_available is not None else 1),
                "base_price_cr": float(p.base_price_cr or 1.0),
                "matches": p.matches,
                "impact_score": p.impact_score,
                "recent_form_score": p.recent_form_score,
                "estimated_value_cr": _estimate_base_value_cr(
                    p.impact_score, p.recent_form_score, p.matches
                ),
            }
        )
    return {"players": pool[:40]}


@router.post("/simulate")
def simulate_auction(payload: AuctionSimulateRequest, db: Session = Depends(get_db)):
    code = payload.team_code.upper().strip()
    if code not in ACTIVE_FRANCHISES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Franchise '{payload.team_code}' not found.",
        )

    repo = IPLRepository(db)
    snapshots = repo.get_squad_snapshots()
    squad_df = pd.DataFrame(
        [
            {
                "team_code": s.team_code,
                "team_name": s.team_name,
                "season": s.season,
                "snapshot_timestamp": s.snapshot_timestamp,
                "player_id": s.player_id,
                "role": s.role,
                "source_attribution": s.source_attribution,
            }
            for s in snapshots
        ]
    )
    franchise_metrics = compute_franchise_squad_metrics(squad_df)[code]

    _, candidates = repo.list_players(
        role=payload.target_role, sort_by="impact_score", limit=1000
    )

    scored = []
    for p in candidates:
        if p.matches < 8:
            continue
        p_series = pd.Series(
            {
                "strike_rate": p.strike_rate,
                "boundary_pct": p.boundary_pct,
                "economy": p.economy,
                "dot_ball_pct": p.dot_ball_pct,
                "balls_bowled": p.balls_bowled,
                "batting_average": p.batting_average,
                "consistency_score": p.consistency_score,
            }
        )
        venue_fit = compute_venue_compatibility(
            p_series,
            effective_role=p.role,
            franchise_bias=franchise_metrics["venue_bias"],
            selected_venue_profile="balanced",
        )
        need_deficit = franchise_metrics["role_deficits"].get(p.role, 0.0)
        role_need = float(np.clip(72.0 + need_deficit * 145.0, 40.0, 98.0))
        suitability = round(
            0.38 * p.impact_score + 0.30 * role_need + 0.18 * venue_fit + 0.14 * p.recent_form_score,
            1,
        )
        base_val = _estimate_base_value_cr(p.impact_score, p.recent_form_score, p.matches)
        urgency_mult = 1.15 if p.role == franchise_metrics["top_need_role"] else 0.95
        raw_bid = base_val * urgency_mult
        max_bid = round(min(payload.remaining_purse_cr * 0.42, max(0.75, raw_bid)), 2)

        scored.append(
            {
                "player_id": p.player_id,
                "name": p.full_name or p.name,
                "role": p.role,
                "current_team": p.current_team,
                "suitability_score": suitability,
                "predicted_impact": round(p.impact_score, 1),
                "recommended_max_bid_cr": max_bid,
                "priority_tier": "Marquee Target" if suitability >= 76 else "Value Target",
            }
        )

    scored.sort(key=lambda x: (x["suitability_score"], x["predicted_impact"]), reverse=True)

    selected = []
    running_spend = 0.0
    for item in scored:
        if len(selected) >= payload.limit:
            break
        if running_spend + item["recommended_max_bid_cr"] <= payload.remaining_purse_cr:
            selected.append(item)
            running_spend += item["recommended_max_bid_cr"]

    return {
        "team_code": code,
        "team_name": ACTIVE_FRANCHISES[code],
        "remaining_purse_cr": payload.remaining_purse_cr,
        "projected_spend_cr": round(running_spend, 2),
        "strategy_note": (
            f"Prioritizes {franchise_metrics['top_need_role']} depth for {franchise_metrics['home_venue'].split(',')[0]} "
            f"while staying within ₹{payload.remaining_purse_cr:.1f} Cr purse."
        ),
        "recommendations": selected,
    }


# ---------------------------------------------------------------------------
# Interactive Auction Game & Multiplayer Room Endpoints
# ---------------------------------------------------------------------------

def _record_player_intro_chat(db: Session, room_id: str, player: Optional[dict]) -> None:
    if not player:
        return
    name = player.get("full_name") or player.get("name") or "Player"
    cat = player.get("primary_category") or player.get("role") or "Player"
    base_cr = float(player.get("base_price_cr") or 1.0)
    AuctionChatService(db).record_system_message(
        room_id=room_id,
        message=f"New player introduced: {name} ({cat}) — Base ₹{base_cr:.2f} Cr",
    )


def _record_finalized_chat(db: Session, room_id: str, finalized: dict) -> None:
    chat_svc = AuctionChatService(db)
    if finalized.get("status") == "SOLD":
        chat_svc.record_system_message(
            room_id=room_id,
            message=(
                f"SOLD! {finalized.get('player_name')} acquired by "
                f"{finalized.get('winning_team')} for ₹{float(finalized.get('winning_bid_cr') or 0):.2f} Cr."
            ),
            team_code=finalized.get("winning_team"),
        )
    else:
        chat_svc.record_system_message(
            room_id=room_id,
            message=f"{finalized.get('player_name')} marked UNSOLD.",
        )
    _record_player_intro_chat(db, room_id, finalized.get("next_player"))


@router.get("/categories")
def list_player_categories(db: Session = Depends(get_db)):
    return AuctionService(db).get_category_catalog()


@router.get("/rooms")
def list_auction_rooms(db: Session = Depends(get_db)):
    svc = AuctionService(db)
    rooms = svc.repo.list_rooms(limit=100)
    return {
        "rooms": [
            {
                "room_id": r.room_id,
                "title": r.title,
                "season": r.season,
                "auction_type": r.auction_type,
                "game_mode": r.game_mode,
                "status": r.status,
                "host_name": r.host_name,
                "host_participant_id": r.host_participant_id,
                "created_by_user_id": r.created_by_user_id,
                "default_purse_cr": r.default_purse_cr,
                "created_at": r.created_at,
            }
            for r in rooms
        ]
    }


@router.post("/rooms")
def create_auction_room(
    payload: CreateAuctionRoomRequest,
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return AuctionService(db).create_room(
        payload, creator_user_id=current_user.user_id if current_user else None
    )


@router.get("/invite/{invite_token}")
def preview_invite(invite_token: str, db: Session = Depends(get_db)):
    return AuctionService(db).get_invite_preview(invite_token)


@router.post("/invite/{invite_token}/join")
async def join_auction_room(
    invite_token: str,
    payload: JoinRoomRequest,
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    state = svc.join_via_invite(
        invite_token=invite_token,
        username=payload.username,
        password=payload.password,
        preferred_team=payload.preferred_team,
        joiner_user_id=current_user.user_id if current_user else None,
    )
    sys_msg = AuctionChatService(db).record_system_message(
        room_id=state["room_id"],
        message=f"{payload.username.strip()} joined the auction room.",
        team_code=(payload.preferred_team.upper().strip() if payload.preferred_team else None),
    )
    refreshed = svc.get_room_state(state["room_id"], current_user=current_user)
    refreshed["participant_id"] = state["participant_id"]
    refreshed["session_token"] = state["session_token"]
    await auction_ws_manager.broadcast(
        state["room_id"], {"event": "chat_message", "message": sys_msg}
    )
    await auction_ws_manager.broadcast_room_state(state["room_id"], "participant_update")
    return refreshed


@router.get("/rooms/{room_id}")
def get_room_state(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    viewer = None
    if x_auction_token:
        try:
            viewer = svc.authenticate_participant(room_id, x_auction_token)
        except HTTPException:
            if current_user is None:
                raise
    return svc.get_room_state(room_id, viewer_participant=viewer, current_user=current_user)


@router.post("/rooms/{room_id}/session")
def restore_or_verify_session(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return AuctionService(db).restore_participant_session(
        room_id, session_token=x_auction_token, current_user=current_user
    )


@router.get("/rooms/{room_id}/current-player")
def get_current_player(room_id: str, db: Session = Depends(get_db)):
    state = AuctionService(db).get_room_state(room_id)
    return {
        "room_id": room_id,
        "status": state["status"],
        "current_player": state["current_player"],
        "current_bid_cr": state["current_bid_cr"],
        "current_highest_team": state["current_highest_team"],
        "min_next_bid_cr": state["min_next_bid_cr"],
        "remaining_seconds": state["remaining_seconds"],
    }


@router.post("/rooms/{room_id}/select-team")
async def select_team(
    room_id: str,
    payload: SelectTeamRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    participant = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.select_team(room_id, participant, payload.team_code)
    await auction_ws_manager.broadcast_room_state(room_id, "participant_update")
    return state


@router.post("/rooms/{room_id}/ready")
async def toggle_ready(
    room_id: str,
    payload: ReadyToggleRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    participant = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.set_ready(room_id, participant, payload.is_ready)
    await auction_ws_manager.broadcast_room_state(room_id, "participant_update")
    return state


@router.post("/rooms/{room_id}/host/assign-team")
async def host_assign_team(
    room_id: str,
    payload: HostAssignTeamRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.host_assign_team(room_id, host, payload.participant_id, payload.team_code)
    await auction_ws_manager.broadcast_room_state(room_id, "participant_update")
    return state


@router.delete("/rooms/{room_id}/participants/{participant_id}")
async def remove_participant(
    room_id: str,
    participant_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.remove_participant(room_id, host, participant_id)
    await auction_ws_manager.broadcast_room_state(room_id, "participant_update")
    return state


@router.post("/rooms/{room_id}/invite/revoke")
def revoke_invite(
    room_id: str,
    regenerate: bool = Query(default=False),
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = None
    if x_auction_token:
        try:
            host = svc.authenticate_participant(room_id, x_auction_token)
        except HTTPException:
            if current_user is None:
                raise
    if host is None and current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to manage invite links.",
        )
    return svc.revoke_or_rotate_invite(
        room_id, host=host, revoke_only=not regenerate, current_user=current_user
    )


@router.post("/rooms/{room_id}/categories")
async def configure_room_categories(
    room_id: str,
    payload: CategorySelectionRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.update_room_categories(
        room_id, payload, host=host, current_user=current_user
    )
    cats_label = ", ".join(state.get("selected_categories") or []) or "None"
    AuctionChatService(db).record_system_message(
        room_id=room_id,
        message=(
            f"Host updated player pool: {cats_label} "
            f"({int(state.get('total_players') or 0)} eligible players)."
        ),
    )
    state = svc.get_room_state(room_id, viewer_participant=host, current_user=current_user)
    await auction_ws_manager.broadcast_room_state(room_id, "categories_updated")
    return state


@router.post("/rooms/{room_id}/unsold-round")
async def launch_unsold_round(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.start_unsold_round(room_id, host=host, current_user=current_user)
    _record_player_intro_chat(db, room_id, state.get("current_player"))
    state = svc.get_room_state(room_id, viewer_participant=host, current_user=current_user)
    auction_ws_manager.ensure_room_loop(room_id)
    await auction_ws_manager.broadcast_room_state(room_id, "unsold_round_started")
    return state


@router.get("/rooms/{room_id}/recommendations")
def get_room_recommendations(
    room_id: str,
    team_code: Optional[str] = Query(default=None),
    limit: int = Query(default=5, ge=1, le=15),
    db: Session = Depends(get_db),
):
    return AuctionService(db).get_team_recommendations(room_id, team_code=team_code, limit=limit)


@router.post("/rooms/{room_id}/open-arena")
async def open_live_arena(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.open_arena(room_id, host)
    await auction_ws_manager.broadcast_room_state(room_id, "arena_opened")
    return state


@router.post("/rooms/{room_id}/start")
async def start_auction(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.start_auction(room_id, host)
    _record_player_intro_chat(db, room_id, state.get("current_player"))
    state = svc.get_room_state(room_id, viewer_participant=host, current_user=current_user)
    auction_ws_manager.ensure_room_loop(room_id)
    await auction_ws_manager.broadcast_room_state(room_id, "auction_started")
    return state


@router.post("/rooms/{room_id}/pause")
async def pause_auction(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.pause_auction(room_id, host)
    await auction_ws_manager.broadcast_room_state(room_id, "auction_paused")
    return state


@router.post("/rooms/{room_id}/resume")
async def resume_auction(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.resume_auction(room_id, host)
    auction_ws_manager.ensure_room_loop(room_id)
    await auction_ws_manager.broadcast_room_state(room_id, "auction_resumed")
    return state


@router.post("/rooms/{room_id}/end")
async def end_auction(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = None
    if x_auction_token:
        try:
            host = svc.authenticate_participant(room_id, x_auction_token)
        except HTTPException:
            if current_user is None:
                raise
    if host is None and current_user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    state = svc.end_auction(room_id, host=host, current_user=current_user)
    await auction_ws_manager.broadcast_room_state(room_id, "auction_completed")
    return state


@router.post("/rooms/{room_id}/reset")
async def reset_auction(
    room_id: str,
    payload: ResetAuctionRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.reset_auction(room_id, host, payload.confirm)
    await auction_ws_manager.broadcast_room_state(room_id, "auction_reset")
    return state


@router.delete("/rooms/{room_id}")
async def delete_auction_room(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    x_api_token: Optional[str] = Header(default=None),
    x_admin_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    is_admin_token = is_authorized_admin(x_api_token or x_admin_token)
    is_admin = is_user_admin(current_user) or is_admin_token
    actor = None
    if not is_admin and x_auction_token:
        try:
            actor = svc.authenticate_participant(room_id, x_auction_token)
        except HTTPException:
            if current_user is None:
                raise
    result = svc.delete_room(
        room_id,
        current_user=current_user,
        actor=actor,
        is_admin_token=is_admin_token,
    )
    await auction_ws_manager.cleanup_room(room_id.strip())
    return result


@router.patch("/rooms/{room_id}/ai-settings")
async def update_ai_settings(
    room_id: str,
    payload: UpdateAiSettingsRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.update_ai_settings(room_id, host, payload)
    await auction_ws_manager.broadcast_room_state(room_id, "ai_settings_updated")
    return state


@router.patch("/rooms/{room_id}/mode")
async def update_room_mode(
    room_id: str,
    payload: UpdateRoomModeRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.update_room_mode(room_id, host, payload)
    await auction_ws_manager.broadcast_room_state(room_id, "room_mode_updated")
    return state


@router.post("/rooms/{room_id}/bids")
async def place_bid(
    room_id: str,
    payload: PlaceBidRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    participant = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    target_team = (payload.team_code or participant.assigned_team or "").upper().strip()
    bid_event = BiddingEngine(db).place_bid(
        room_id=room_id,
        team_code=target_team,
        requested_amount_cr=payload.bid_amount_cr,
        participant_id=participant.participant_id,
        bidder_name=participant.username,
        is_human=True,
        participant_assigned_team=participant.assigned_team,
        idempotency_key=payload.idempotency_key,
        expected_sequence=payload.expected_sequence,
    )
    auction_ws_manager.mark_bid_activity(room_id)
    if not bid_event.get("duplicate"):
        AuctionChatService(db).record_system_message(
            room_id=room_id,
            message=(
                f"New highest bid: {bid_event['team_code']} at ₹{float(bid_event['bid_amount_cr']):.2f} Cr "
                f"for {bid_event['player_name']}"
            ),
            team_code=bid_event["team_code"],
        )
    state = svc.get_room_state(room_id, viewer_participant=participant)
    if not bid_event.get("duplicate"):
        broadcast_state = svc.get_room_state(room_id)
        await auction_ws_manager.broadcast(
            room_id, {"event": "bid_placed", "bid": bid_event, "state": broadcast_state}
        )
    return {"bid": bid_event, "state": state}


@router.post("/rooms/{room_id}/ai-step")
async def trigger_ai_bid_step(room_id: str, db: Session = Depends(get_db)):
    svc = AuctionService(db)
    bid_event = BiddingEngine(db).run_single_ai_bid_step(room_id)
    if bid_event:
        auction_ws_manager.mark_bid_activity(room_id)
        AuctionChatService(db).record_system_message(
            room_id=room_id,
            message=(
                f"New highest bid: {bid_event['team_code']} at ₹{float(bid_event['bid_amount_cr']):.2f} Cr "
                f"for {bid_event['player_name']}"
            ),
            team_code=bid_event["team_code"],
        )
    state = svc.get_room_state(room_id)
    if bid_event:
        await auction_ws_manager.broadcast(room_id, {"event": "bid_placed", "bid": bid_event, "state": state})
    return {"bid": bid_event, "state": state}


@router.post("/rooms/{room_id}/finalize")
async def finalize_sold_player(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    if host.role != "host":
        raise HTTPException(status_code=403, detail="Only the host can manually finalize a lot.")
    finalized = BiddingEngine(db).finalize_current_player(room_id, force_unsold=False)
    _record_finalized_chat(db, room_id, finalized)
    state = svc.get_room_state(room_id, viewer_participant=host)
    broadcast_state = svc.get_room_state(room_id)
    await auction_ws_manager.broadcast(
        room_id, {"event": "player_finalized", "finalized": finalized, "state": broadcast_state}
    )
    return {"finalized": finalized, "state": state}


@router.post("/rooms/{room_id}/mark-unsold")
async def mark_player_unsold(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    if host.role != "host":
        raise HTTPException(status_code=403, detail="Only the host can mark a player unsold.")
    finalized = BiddingEngine(db).finalize_current_player(room_id, force_unsold=True)
    _record_finalized_chat(db, room_id, finalized)
    state = svc.get_room_state(room_id, viewer_participant=host)
    broadcast_state = svc.get_room_state(room_id)
    await auction_ws_manager.broadcast(
        room_id, {"event": "player_finalized", "finalized": finalized, "state": broadcast_state}
    )
    return {"finalized": finalized, "state": state}


@router.get("/rooms/{room_id}/chat")
def get_room_chat_messages(
    room_id: str,
    limit: int = Query(default=120, ge=1, le=300),
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    if x_auction_token or current_user is not None:
        try:
            svc.authenticate_participant_or_user(
                room_id, session_token=x_auction_token, current_user=current_user
            )
        except HTTPException:
            # Allow authenticated observers or room reads when room exists unless token invalid
            if x_auction_token:
                raise
    return {
        "room_id": room_id,
        "messages": AuctionChatService(db).list_messages(room_id, limit=limit),
    }


@router.post("/rooms/{room_id}/chat")
async def post_room_chat_message(
    room_id: str,
    payload: SendChatMessageRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    participant = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    msg_dict, is_duplicate = AuctionChatService(db).send_participant_message(
        room_id=room_id,
        participant=participant,
        raw_message=payload.message,
        message_type=payload.message_type,
        client_msg_id=payload.client_msg_id,
    )
    if not is_duplicate:
        await auction_ws_manager.broadcast(
            room_id, {"event": "chat_message", "message": msg_dict}
        )
    return {"message": msg_dict, "duplicate": is_duplicate}


@router.post("/sets/generate")
async def generate_auction_sets(
    payload: GenerateAuctionSetsRequest,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    host = None
    if payload.room_id:
        host = AuctionService(db).authenticate_participant_or_user(
            payload.room_id, session_token=x_auction_token, current_user=current_user
        )
    return MegaAuctionSetService(db).generate_sets(
        room_id=payload.room_id,
        top_k=payload.top_k,
        accelerated_limit=payload.accelerated_limit,
        include_set_codes=payload.include_set_codes,
        host_participant=host,
        current_user=current_user,
    )


@router.get("/sets")
def list_auction_sets(
    room_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    sets = MegaAuctionSetService(db).list_sets(room_id=room_id)
    return {"room_id": room_id, "total_sets": len(sets), "sets": sets}


@router.get("/sets/{set_id}")
def get_auction_set(set_id: str, db: Session = Depends(get_db)):
    return MegaAuctionSetService(db).get_set_detail(set_id)


@router.post("/sets/{set_id}/confirm")
async def confirm_auction_set(
    set_id: str,
    payload: ConfirmAuctionSetRequest = ConfirmAuctionSetRequest(),
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    set_svc = MegaAuctionSetService(db)
    target = set_svc.get_set_detail(set_id)
    room_id = target.get("room_id")
    host = None
    if room_id:
        host = AuctionService(db).authenticate_participant_or_user(
            room_id, session_token=x_auction_token, current_user=current_user
        )
    summary = set_svc.confirm_sets_for_room(
        set_id,
        confirm_all_room_sets=payload.confirm_all_room_sets,
        selected_set_ids=payload.selected_set_ids,
        host_participant=host,
        current_user=current_user,
    )
    if room_id:
        AuctionChatService(db).record_system_message(
            room_id=room_id,
            message=(
                f"Host confirmed Mega Auction Sets ({len(summary['confirmed_sets'])} sets, "
                f"{summary['total_queued_players']} AI-ranked players)."
            ),
        )
        state = AuctionService(db).get_room_state(room_id, viewer_participant=host, current_user=current_user)
        await auction_ws_manager.broadcast_room_state(room_id, "categories_updated")
        return {**summary, "state": state}
    return summary


@router.get("/rooms/{room_id}/queue")
def get_room_queue(room_id: str, db: Session = Depends(get_db)):
    return MegaAuctionSetService(db).get_room_queue(room_id)


@router.post("/rooms/{room_id}/queue/next")
async def advance_room_queue_next(
    room_id: str,
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    if host.role != "host":
        raise HTTPException(status_code=403, detail="Only the host can advance the auction queue.")
    finalized = BiddingEngine(db).finalize_current_player(room_id, force_unsold=False)
    _record_finalized_chat(db, room_id, finalized)
    state = svc.get_room_state(room_id, viewer_participant=host)
    broadcast_state = svc.get_room_state(room_id)
    await auction_ws_manager.broadcast(
        room_id, {"event": "player_finalized", "finalized": finalized, "state": broadcast_state}
    )
    return {"finalized": finalized, "state": state}


@router.post("/rooms/{room_id}/queue/reset")
async def reset_room_queue(
    room_id: str,
    payload: ResetAuctionRequest = ResetAuctionRequest(),
    x_auction_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    svc = AuctionService(db)
    host = svc.authenticate_participant_or_user(
        room_id, session_token=x_auction_token, current_user=current_user
    )
    state = svc.reset_auction(room_id, host, payload.confirm)
    await auction_ws_manager.broadcast_room_state(room_id, "auction_reset")
    return state


@router.get("/rooms/{room_id}/bids")
def get_room_bids(
    room_id: str,
    player_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    bids = AuctionService(db).repo.list_bids(room_id, player_id=player_id, limit=limit)
    return {
        "room_id": room_id,
        "bids": [
            {
                "id": b.id,
                "player_id": b.player_id,
                "player_name": b.player_name,
                "team_code": b.team_code,
                "bidder_name": b.bidder_name,
                "is_ai": bool(b.is_ai),
                "bid_amount_cr": b.bid_amount_cr,
                "created_at": b.created_at,
            }
            for b in bids
        ],
    }


@router.get("/rooms/{room_id}/purse")
def get_team_purses(room_id: str, db: Session = Depends(get_db)):
    state = AuctionService(db).get_room_state(room_id)
    return {
        "room_id": room_id,
        "teams": [
            {
                "team_code": t["team_code"],
                "team_name": t["team_name"],
                "initial_purse_cr": t["initial_purse_cr"],
                "remaining_purse_cr": t["remaining_purse_cr"],
                "squad_count": t["squad_count"],
                "overseas_count": t["overseas_count"],
                "controller": t["controller"],
            }
            for t in state["teams"]
        ],
    }


@router.get("/rooms/{room_id}/squads")
def get_room_squads(room_id: str, db: Session = Depends(get_db)):
    state = AuctionService(db).get_room_state(room_id)
    return {"room_id": room_id, "teams": state["teams"]}


@router.get("/rooms/{room_id}/results")
def get_auction_results(room_id: str, db: Session = Depends(get_db)):
    state = AuctionService(db).get_room_state(room_id)
    return {
        "room_id": room_id,
        "title": state["title"],
        "status": state["status"],
        "results": state["results"],
        "teams": state["teams"],
    }


async def auction_websocket_endpoint(websocket: WebSocket, room_id: str, token: Optional[str] = None):
    participant_id = None
    viewer = None
    with session_scope() as db:
        svc = AuctionService(db)
        if token:
            try:
                viewer = svc.authenticate_participant(room_id, token)
                participant_id = viewer.participant_id
            except HTTPException:
                await websocket.close(code=4401)
                return
        state = svc.get_room_state(room_id, viewer_participant=viewer)

    join_sys_msg = await auction_ws_manager.connect(room_id, websocket, participant_id=participant_id)
    await websocket.send_json({"event": "room_state", "state": state})
    if join_sys_msg:
        await auction_ws_manager.broadcast_to_others(
            room_id, websocket, {"event": "chat_message", "message": join_sys_msg}
        )
    if state["status"] == "live":
        auction_ws_manager.ensure_room_loop(room_id)

    try:
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except Exception:
                continue
            action = msg.get("action")
            if action == "ping":
                await websocket.send_json({"event": "pong"})
            elif action == "chat_message" and participant_id:
                with session_scope() as db:
                    svc = AuctionService(db)
                    participant = svc.repo.get_participant_by_id(room_id, participant_id)
                    if not participant:
                        await websocket.send_json({"event": "chat_error", "detail": "Invalid participant session."})
                        continue
                    try:
                        msg_dict, is_duplicate = AuctionChatService(db).send_participant_message(
                            room_id=room_id,
                            participant=participant,
                            raw_message=str(msg.get("message") or ""),
                            message_type=str(msg.get("message_type") or "user"),
                            client_msg_id=msg.get("client_msg_id"),
                        )
                        if not is_duplicate:
                            await auction_ws_manager.broadcast(
                                room_id, {"event": "chat_message", "message": msg_dict}
                            )
                    except HTTPException as exc:
                        await websocket.send_json(
                            {
                                "event": "chat_error",
                                "detail": exc.detail,
                                "client_msg_id": msg.get("client_msg_id"),
                            }
                        )
            elif action == "place_bid" and participant_id:
                with session_scope() as db:
                    svc = AuctionService(db)
                    participant = svc.repo.get_participant_by_id(room_id, participant_id)
                    if not participant:
                        continue
                    target_team = (msg.get("team_code") or participant.assigned_team or "").upper().strip()
                    try:
                        bid_event = BiddingEngine(db).place_bid(
                            room_id=room_id,
                            team_code=target_team,
                            requested_amount_cr=msg.get("bid_amount_cr"),
                            participant_id=participant.participant_id,
                            bidder_name=participant.username,
                            is_human=True,
                            participant_assigned_team=participant.assigned_team,
                            idempotency_key=msg.get("idempotency_key"),
                            expected_sequence=msg.get("expected_sequence"),
                        )
                        auction_ws_manager.mark_bid_activity(room_id)
                        if not bid_event.get("duplicate"):
                            AuctionChatService(db).record_system_message(
                                room_id=room_id,
                                message=(
                                    f"New highest bid: {bid_event['team_code']} at ₹{float(bid_event['bid_amount_cr']):.2f} Cr "
                                    f"for {bid_event['player_name']}"
                                ),
                                team_code=bid_event["team_code"],
                            )
                        new_state = svc.get_room_state(room_id)
                        if not bid_event.get("duplicate"):
                            await auction_ws_manager.broadcast(
                                room_id, {"event": "bid_placed", "bid": bid_event, "state": new_state}
                            )
                    except HTTPException as exc:
                        await websocket.send_json({"event": "error", "detail": exc.detail})
    except WebSocketDisconnect:
        disconnect_sys_msg = auction_ws_manager.disconnect(room_id, websocket, participant_id=participant_id)
        if disconnect_sys_msg:
            await auction_ws_manager.broadcast(
                room_id, {"event": "chat_message", "message": disconnect_sys_msg}
            )
        await auction_ws_manager.broadcast_room_state(room_id, "participant_update")
