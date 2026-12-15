from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.models.db_models import AuctionParticipantModel, AuctionRoomModel, UserModel


def _norm(val: Any) -> str:
    return str(val).strip() if val is not None else ""


def repair_room_ownership(db: Session) -> Dict[str, Any]:
    """
    Safely repairs missing room creator/host user IDs only when ownership can be
    determined unambiguously from existing participant or unique user records.
    Never mass-assigns orphaned or generic rooms to an arbitrary user.
    """
    rooms = db.query(AuctionRoomModel).all()
    users = db.query(UserModel).all()
    users_by_lower_name: Dict[str, List[UserModel]] = {}
    for u in users:
        key = _norm(u.username).lower()
        if key:
            users_by_lower_name.setdefault(key, []).append(u)

    repaired_rooms = 0
    repaired_participants = 0

    for room in rooms:
        participants = (
            db.query(AuctionParticipantModel)
            .filter(AuctionParticipantModel.room_id == room.room_id)
            .all()
        )
        host_rows = [
            p
            for p in participants
            if p.participant_id == room.host_participant_id or _norm(p.role).lower() == "host"
        ]

        creator_uid = _norm(room.created_by_user_id)
        if not creator_uid:
            # 1. Recover from an existing host participant's linked user_id
            for hp in host_rows:
                hp_uid = _norm(hp.user_id)
                if hp_uid:
                    creator_uid = hp_uid
                    room.created_by_user_id = creator_uid
                    repaired_rooms += 1
                    break

        if not creator_uid:
            # 2. Recover ONLY if host_name uniquely matches a real registered user
            candidate_names = {_norm(room.host_name).lower()} | {
                _norm(hp.username).lower() for hp in host_rows
            }
            candidate_names.discard("")
            for cname in candidate_names:
                matched = users_by_lower_name.get(cname, [])
                if len(matched) == 1:
                    creator_uid = _norm(matched[0].user_id)
                    room.created_by_user_id = creator_uid
                    repaired_rooms += 1
                    break

        if creator_uid:
            for hp in host_rows:
                if not _norm(hp.user_id):
                    hp.user_id = creator_uid
                    repaired_participants += 1

    if repaired_rooms or repaired_participants:
        db.commit()

    return {
        "repaired_rooms": repaired_rooms,
        "repaired_participants": repaired_participants,
    }
