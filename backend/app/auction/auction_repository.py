from typing import List, Optional
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.db_models import (
    AuctionBidModel,
    AuctionChatMessageModel,
    AuctionParticipantModel,
    AuctionResultModel,
    AuctionRoomModel,
)


class AuctionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_room(self, room_id: str, for_update: bool = False) -> Optional[AuctionRoomModel]:
        q = self.db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == room_id)
        if for_update:
            q = q.with_for_update()
        return q.first()

    def get_room_by_invite_hash(self, token_hash: str) -> Optional[AuctionRoomModel]:
        return (
            self.db.query(AuctionRoomModel)
            .filter(AuctionRoomModel.invite_token_hash == token_hash)
            .first()
        )

    def list_rooms(self, limit: int = 25) -> List[AuctionRoomModel]:
        return (
            self.db.query(AuctionRoomModel)
            .order_by(desc(AuctionRoomModel.created_at))
            .limit(limit)
            .all()
        )

    def list_participants(self, room_id: str) -> List[AuctionParticipantModel]:
        return (
            self.db.query(AuctionParticipantModel)
            .filter(AuctionParticipantModel.room_id == room_id)
            .order_by(AuctionParticipantModel.id)
            .all()
        )

    def get_participant_by_session_hash(
        self, room_id: str, session_hash: str
    ) -> Optional[AuctionParticipantModel]:
        return (
            self.db.query(AuctionParticipantModel)
            .filter(
                AuctionParticipantModel.room_id == room_id,
                AuctionParticipantModel.session_token_hash == session_hash,
            )
            .first()
        )

    def get_participant_by_id(
        self, room_id: str, participant_id: str
    ) -> Optional[AuctionParticipantModel]:
        return (
            self.db.query(AuctionParticipantModel)
            .filter(
                AuctionParticipantModel.room_id == room_id,
                AuctionParticipantModel.participant_id == participant_id,
            )
            .first()
        )

    def list_bids(
        self, room_id: str, player_id: Optional[str] = None, limit: int = 100
    ) -> List[AuctionBidModel]:
        q = self.db.query(AuctionBidModel).filter(AuctionBidModel.room_id == room_id)
        if player_id:
            q = q.filter(AuctionBidModel.player_id == player_id)
        return q.order_by(desc(AuctionBidModel.id)).limit(limit).all()

    def list_results(self, room_id: str) -> List[AuctionResultModel]:
        return (
            self.db.query(AuctionResultModel)
            .filter(AuctionResultModel.room_id == room_id)
            .order_by(AuctionResultModel.id)
            .all()
        )

    def get_sold_player_ids(self, room_id: str) -> set[str]:
        rows = (
            self.db.query(AuctionResultModel.player_id)
            .filter(
                AuctionResultModel.room_id == room_id,
                AuctionResultModel.status == "SOLD",
            )
            .all()
        )
        return {r[0] for r in rows}

    def list_chat_messages(self, room_id: str, limit: int = 120) -> List[AuctionChatMessageModel]:
        rows = (
            self.db.query(AuctionChatMessageModel)
            .filter(AuctionChatMessageModel.room_id == room_id)
            .order_by(desc(AuctionChatMessageModel.id))
            .limit(max(1, min(limit, 300)))
            .all()
        )
        return list(reversed(rows))
