import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.db_models import AuctionChatMessageModel, AuctionParticipantModel, AuctionRoomModel

MAX_CHAT_MESSAGE_LENGTH = 280
CHAT_RATE_WINDOW_SECONDS = 8.0
CHAT_RATE_MAX_MESSAGES = 6

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def serialize_chat_message(row: AuctionChatMessageModel) -> Dict[str, Any]:
    return {
        "id": row.id,
        "room_id": row.room_id,
        "participant_id": row.participant_id,
        "sender_name": row.sender_name,
        "team_code": row.team_code,
        "message_type": row.message_type,
        "message": row.message,
        "client_msg_id": row.client_msg_id,
        "created_at": row.created_at,
    }


def clear_room_chat_rate_limits(room_id: str) -> None:
    with _RATE_LOCK:
        stale = [k for k in _RATE_BUCKETS if k[0] == room_id]
        for k in stale:
            _RATE_BUCKETS.pop(k, None)


class AuctionChatService:
    """
    Room-scoped real-time chat & system notification service.
    Strictly isolated from BiddingEngine: chat messages never trigger or alter bids.
    """

    def __init__(self, db: Session):
        self.db = db

    def list_messages(self, room_id: str, limit: int = 120) -> List[Dict[str, Any]]:
        room = self.db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == room_id).first()
        if not room:
            raise HTTPException(status_code=404, detail="Auction room not found.")
        rows = (
            self.db.query(AuctionChatMessageModel)
            .filter(AuctionChatMessageModel.room_id == room_id)
            .order_by(desc(AuctionChatMessageModel.id))
            .limit(max(1, min(limit, 300)))
            .all()
        )
        return [serialize_chat_message(r) for r in reversed(rows)]

    def _enforce_rate_limit(self, room_id: str, participant_id: str) -> None:
        now = time.monotonic()
        key = (room_id, participant_id)
        with _RATE_LOCK:
            bucket = _RATE_BUCKETS[key]
            while bucket and (now - bucket[0]) > CHAT_RATE_WINDOW_SECONDS:
                bucket.popleft()
            if len(bucket) >= CHAT_RATE_MAX_MESSAGES:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="You are sending chat messages too quickly. Please wait a moment.",
                )
            bucket.append(now)

    def send_participant_message(
        self,
        *,
        room_id: str,
        participant: AuctionParticipantModel,
        raw_message: str,
        message_type: str = "user",
        client_msg_id: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        if participant.room_id != room_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Participant does not belong to this auction room.",
            )

        cleaned = _CONTROL_CHAR_RE.sub("", str(raw_message or "")).strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Chat message cannot be empty.",
            )
        if len(cleaned) > MAX_CHAT_MESSAGE_LENGTH:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Chat message exceeds {MAX_CHAT_MESSAGE_LENGTH} character limit.",
            )

        req_type = (message_type or "user").strip().lower()
        if req_type not in {"user", "host_announcement"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid chat message type.",
            )
        if req_type == "host_announcement" and (participant.role or "").lower() != "host":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the room host can send host announcements.",
            )

        clean_client_id = client_msg_id.strip()[:120] if client_msg_id and client_msg_id.strip() else None
        if clean_client_id:
            existing = (
                self.db.query(AuctionChatMessageModel)
                .filter(
                    AuctionChatMessageModel.room_id == room_id,
                    AuctionChatMessageModel.client_msg_id == clean_client_id,
                )
                .first()
            )
            if existing:
                return serialize_chat_message(existing), True

        self._enforce_rate_limit(room_id, participant.participant_id)

        row = AuctionChatMessageModel(
            room_id=room_id,
            participant_id=participant.participant_id,
            sender_name=participant.username,
            team_code=participant.assigned_team,
            message_type=req_type,
            message=cleaned,
            client_msg_id=clean_client_id,
            created_at=_utcnow_iso(),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return serialize_chat_message(row), False

    def record_system_message(
        self,
        *,
        room_id: str,
        message: str,
        team_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        text_msg = _CONTROL_CHAR_RE.sub("", str(message or "")).strip()[:MAX_CHAT_MESSAGE_LENGTH]
        row = AuctionChatMessageModel(
            room_id=room_id,
            participant_id=None,
            sender_name="Auction Desk",
            team_code=team_code,
            message_type="system",
            message=text_msg,
            client_msg_id=None,
            created_at=_utcnow_iso(),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return serialize_chat_message(row)
