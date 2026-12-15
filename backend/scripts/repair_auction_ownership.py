"""
Safe CLI utility for inspecting and repairing auction room ownership & roles.

Examples (run from backend/ directory):
  python -m scripts.repair_auction_ownership --list-orphans
  python -m scripts.repair_auction_ownership --promote-admin admin@example.com
  python -m scripts.repair_auction_ownership --room-id room-abc --owner-username Gokulraj.G
  python -m scripts.repair_auction_ownership --delete-test-rooms
"""

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.auction.ownership_repair import repair_room_ownership
from app.database.connection import init_db, session_scope
from app.models.db_models import (
    AuctionBidModel,
    AuctionParticipantModel,
    AuctionResultModel,
    AuctionRoomModel,
    UserModel,
)

TEST_ROOM_TITLES = {
    "Integration Test Arena",
    "Explicit Bid Verification Arena",
    "Live Probe Arena",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Repair auction room ownership or user roles safely.")
    parser.add_argument("--list-orphans", action="store_true", help="List rooms missing created_by_user_id")
    parser.add_argument("--promote-admin", type=str, help="Grant admin role to an existing username")
    parser.add_argument("--room-id", type=str, help="Specific room_id to assign ownership")
    parser.add_argument("--owner-username", type=str, help="Target owner username for --room-id")
    parser.add_argument(
        "--delete-test-rooms",
        action="store_true",
        help="Remove orphaned test rooms left by earlier automated test runs",
    )
    args = parser.parse_args()

    init_db()
    with session_scope() as db:
        repaired = repair_room_ownership(db)
        print("Deterministic repair:", repaired)

        if args.promote_admin:
            user = db.query(UserModel).filter(UserModel.username.ilike(args.promote_admin.strip())).first()
            if not user:
                raise SystemExit(f"User '{args.promote_admin}' not found.")
            user.role = "admin"
            db.commit()
            print(f"Promoted '{user.username}' ({user.user_id}) to role='admin'.")

        if args.room_id and args.owner_username:
            room = db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == args.room_id.strip()).first()
            user = db.query(UserModel).filter(UserModel.username.ilike(args.owner_username.strip())).first()
            if not room:
                raise SystemExit(f"Room '{args.room_id}' not found.")
            if not user:
                raise SystemExit(f"User '{args.owner_username}' not found.")
            room.created_by_user_id = user.user_id
            host_p = (
                db.query(AuctionParticipantModel)
                .filter(
                    AuctionParticipantModel.room_id == room.room_id,
                    AuctionParticipantModel.participant_id == room.host_participant_id,
                )
                .first()
            )
            if host_p:
                host_p.user_id = user.user_id
            db.commit()
            print(f"Assigned room '{room.room_id}' ownership to '{user.username}' ({user.user_id}).")

        if args.delete_test_rooms:
            orphans = (
                db.query(AuctionRoomModel)
                .filter(
                    AuctionRoomModel.title.in_(TEST_ROOM_TITLES),
                    AuctionRoomModel.created_by_user_id.is_(None),
                )
                .all()
            )
            rids = [r.room_id for r in orphans]
            if rids:
                db.query(AuctionBidModel).filter(AuctionBidModel.room_id.in_(rids)).delete(synchronize_session=False)
                db.query(AuctionResultModel).filter(AuctionResultModel.room_id.in_(rids)).delete(synchronize_session=False)
                db.query(AuctionParticipantModel).filter(AuctionParticipantModel.room_id.in_(rids)).delete(synchronize_session=False)
                db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id.in_(rids)).delete(synchronize_session=False)
                db.commit()
            print(f"Deleted {len(rids)} orphaned test rooms.")

        if args.list_orphans:
            orphans = (
                db.query(AuctionRoomModel)
                .filter((AuctionRoomModel.created_by_user_id.is_(None)) | (AuctionRoomModel.created_by_user_id == ""))
                .all()
            )
            print(f"Orphaned rooms ({len(orphans)}):")
            for r in orphans:
                print(f"  - {r.room_id} | {r.title} | status={r.status} | host_name={r.host_name}")


if __name__ == "__main__":
    main()
