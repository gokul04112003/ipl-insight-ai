import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional, Set, Tuple

from fastapi import WebSocket

from app.auction.auction_service import AuctionService
from app.auction.bidding_engine import BiddingEngine, _remaining_seconds
from app.auction.chat_service import AuctionChatService, clear_room_chat_rate_limits
from app.database.connection import session_scope
from app.models.db_models import AuctionParticipantModel
from app.utils.logger import get_logger

logger = get_logger("app.auction.manager")


class AuctionConnectionManager:
    """
    Manages WebSocket room subscriptions, real-time broadcasts, and synchronized
    server-side countdown & AI agent bidding loops.
    """

    def __init__(self):
        self._connections: Dict[str, Set[Tuple[WebSocket, Optional[str]]]] = {}
        self._room_tasks: Dict[str, asyncio.Task] = {}
        self._last_bid_ts: Dict[str, float] = {}

    async def connect(
        self, room_id: str, websocket: WebSocket, participant_id: Optional[str] = None
    ) -> Optional[dict]:
        await websocket.accept()
        conns = self._connections.setdefault(room_id, set())
        already_connected = bool(
            participant_id and any(pid == participant_id for _, pid in conns)
        )
        conns.add((websocket, participant_id))
        join_sys_msg: Optional[dict] = None
        if participant_id:
            with session_scope() as db:
                p = (
                    db.query(AuctionParticipantModel)
                    .filter(
                        AuctionParticipantModel.room_id == room_id,
                        AuctionParticipantModel.participant_id == participant_id,
                    )
                    .first()
                )
                if p:
                    was_disconnected = int(p.is_connected or 0) == 0
                    p.is_connected = 1
                    p.last_seen_at = datetime.now(timezone.utc).isoformat()
                    db.commit()
                    if not already_connected and was_disconnected:
                        join_sys_msg = AuctionChatService(db).record_system_message(
                            room_id=room_id,
                            message=f"{p.username} joined the live auction room.",
                            team_code=p.assigned_team,
                        )
        return join_sys_msg

    def disconnect(
        self, room_id: str, websocket: WebSocket, participant_id: Optional[str] = None
    ) -> Optional[dict]:
        conns = self._connections.get(room_id)
        if conns:
            conns.discard((websocket, participant_id))
            if not conns:
                self._connections.pop(room_id, None)
        still_connected = bool(
            participant_id
            and any(pid == participant_id for _, pid in self._connections.get(room_id, set()))
        )
        disconnect_sys_msg: Optional[dict] = None
        if participant_id and not still_connected:
            try:
                with session_scope() as db:
                    p = (
                        db.query(AuctionParticipantModel)
                        .filter(
                            AuctionParticipantModel.room_id == room_id,
                            AuctionParticipantModel.participant_id == participant_id,
                        )
                        .first()
                    )
                    if p:
                        p.is_connected = 0
                        p.last_seen_at = datetime.now(timezone.utc).isoformat()
                        db.commit()
                        disconnect_sys_msg = AuctionChatService(db).record_system_message(
                            room_id=room_id,
                            message=f"{p.username} disconnected from the room.",
                            team_code=p.assigned_team,
                        )
            except Exception as exc:
                logger.warning("Disconnect status update skipped: %s", exc)
        return disconnect_sys_msg

    async def broadcast_to_others(
        self, room_id: str, exclude_ws: WebSocket, payload: dict
    ) -> None:
        conns = [item for item in self._connections.get(room_id, set()) if item[0] is not exclude_ws]
        dead: list[Tuple[WebSocket, Optional[str]]] = []
        for ws, pid in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append((ws, pid))
        for item in dead:
            self.disconnect(room_id, item[0], item[1])

    def mark_bid_activity(self, room_id: str) -> None:
        self._last_bid_ts[room_id] = datetime.now(timezone.utc).timestamp()

    async def broadcast(self, room_id: str, payload: dict) -> None:
        conns = list(self._connections.get(room_id, set()))
        dead: list[Tuple[WebSocket, Optional[str]]] = []
        for ws, pid in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append((ws, pid))
        for item in dead:
            self.disconnect(room_id, item[0], item[1])

    async def broadcast_room_state(self, room_id: str, event_name: str = "room_state") -> None:
        try:
            with session_scope() as db:
                state = AuctionService(db).get_room_state(room_id)
            await self.broadcast(room_id, {"event": event_name, "state": state})
        except Exception as exc:
            logger.warning("Broadcast room state failed for %s: %s", room_id, exc)

    def ensure_room_loop(self, room_id: str) -> None:
        existing = self._room_tasks.get(room_id)
        if existing and not existing.done():
            return
        try:
            loop = asyncio.get_running_loop()
            self._room_tasks[room_id] = loop.create_task(self._run_room_loop(room_id))
        except RuntimeError:
            pass

    async def cleanup_room(self, room_id: str) -> None:
        """Stops any background ticker and closes lingering WebSocket connections for a deleted room."""
        task = self._room_tasks.pop(room_id, None)
        if task and not task.done():
            task.cancel()
        self._last_bid_ts.pop(room_id, None)
        clear_room_chat_rate_limits(room_id)
        conns = list(self._connections.pop(room_id, set()))
        for ws, _pid in conns:
            try:
                await ws.send_json({"event": "room_deleted", "room_id": room_id})
                await ws.close(code=1000)
            except Exception:
                pass

    async def _run_room_loop(self, room_id: str) -> None:
        logger.info("Started live auction ticker for room %s", room_id)
        try:
            while True:
                await asyncio.sleep(1.0)
                with session_scope() as db:
                    svc = AuctionService(db)
                    room = svc.repo.get_room(room_id)
                    if not room or room.status in {"waiting", "paused", "completed"}:
                        if not room or room.status == "completed":
                            break
                        continue

                    rem = _remaining_seconds(room.timer_ends_at)
                    if rem <= 0.0:
                        finalized = BiddingEngine(db).finalize_current_player(room_id)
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
                        next_p = finalized.get("next_player")
                        if next_p:
                            next_name = next_p.get("full_name") or next_p.get("name")
                            next_cat = next_p.get("primary_category") or next_p.get("role") or "Player"
                            chat_svc.record_system_message(
                                room_id=room_id,
                                message=f"New player introduced: {next_name} ({next_cat}) — Base ₹{float(next_p.get('base_price_cr') or 1.0):.2f} Cr",
                            )
                        state = svc.get_room_state(room_id)
                        await self.broadcast(
                            room_id,
                            {
                                "event": "player_finalized",
                                "finalized": finalized,
                                "state": state,
                            },
                        )
                        if finalized.get("auction_completed"):
                            break
                        continue

                    # Only evaluate AI bidding when explicitly enabled and unpaused
                    if int(room.ai_bidding_enabled or 0) == 1 and int(room.ai_paused or 0) == 0:
                        now_ts = datetime.now(timezone.utc).timestamp()
                        last_ts = self._last_bid_ts.get(room_id, 0.0)
                        if now_ts - last_ts >= 1.25:
                            ai_event = BiddingEngine(db).run_single_ai_bid_step(room_id)
                            if ai_event:
                                self._last_bid_ts[room_id] = now_ts
                                AuctionChatService(db).record_system_message(
                                    room_id=room_id,
                                    message=(
                                        f"New highest bid: {ai_event['team_code']} at ₹{float(ai_event['bid_amount_cr']):.2f} Cr "
                                        f"for {ai_event['player_name']}"
                                    ),
                                    team_code=ai_event["team_code"],
                                )
                                state = svc.get_room_state(room_id)
                                await self.broadcast(
                                    room_id,
                                    {
                                        "event": "bid_placed",
                                        "bid": ai_event,
                                        "state": state,
                                    },
                                )
                                continue

                    await self.broadcast(
                        room_id,
                        {
                            "event": "timer_tick",
                            "remaining_seconds": round(rem, 1),
                            "timer_ends_at": room.timer_ends_at,
                        },
                    )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Auction ticker error in room %s: %s", room_id, exc)
        finally:
            self._room_tasks.pop(room_id, None)


auction_ws_manager = AuctionConnectionManager()
