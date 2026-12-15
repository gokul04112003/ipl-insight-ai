"""
Private backend-only maintenance script for safely cleaning up selected legacy auction rooms.

IMPORTANT:
  - Uses existing database connection settings from environment variables / backend/.env.
  - NOT exposed as an API endpoint.
  - Requires explicit room selection and confirmation before deleting.
  - Uses database transactions with rollback on any error.
  - Preserves global player statistics, franchise squad snapshots, transactions, and user accounts.

Usage examples (run from repository root):
  # 1. List all rooms and show which qualify as legacy (missing creator/host ownership)
  python backend/scripts/cleanup_legacy_rooms.py --list

  # 2. Preview deletion of specific room IDs (dry-run by default)
  python backend/scripts/cleanup_legacy_rooms.py --room-ids room-abc123 room-def456

  # 3. Execute transactional deletion interactively
  python backend/scripts/cleanup_legacy_rooms.py --room-ids room-abc123 --execute
"""

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for path in (str(ROOT_DIR), str(BACKEND_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from app.core.config import settings  # noqa: E402
from app.database.connection import SessionLocal  # noqa: E402
from app.models.db_models import (  # noqa: E402
    AuctionBidModel,
    AuctionParticipantModel,
    AuctionResultModel,
    AuctionRoomModel,
    PlayerModel,
    PlayerSeasonModel,
    SquadSnapshotModel,
    UserModel,
)

LOG_DIR = BACKEND_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "legacy_cleanup.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ],
)
logger = logging.getLogger("legacy_room_cleanup")

LEGACY_TEST_TITLES = {
    "Integration Test Arena",
    "Explicit Bid Verification Arena",
    "Live Probe Arena",
}


def _collect_room_summaries(db) -> List[Dict]:
    rooms = db.query(AuctionRoomModel).order_by(AuctionRoomModel.created_at.desc()).all()
    summaries: List[Dict] = []
    for room in rooms:
        participants = (
            db.query(AuctionParticipantModel)
            .filter(AuctionParticipantModel.room_id == room.room_id)
            .all()
        )
        host_rows = [
            p
            for p in participants
            if p.participant_id == room.host_participant_id or (p.role or "").lower() == "host"
        ]
        host_user_ids = [p.user_id for p in host_rows if p.user_id]
        bids_count = (
            db.query(AuctionBidModel).filter(AuctionBidModel.room_id == room.room_id).count()
        )
        results_count = (
            db.query(AuctionResultModel).filter(AuctionResultModel.room_id == room.room_id).count()
        )
        missing_owner = not (room.created_by_user_id and room.created_by_user_id.strip())
        missing_host_uid = len(host_user_ids) == 0
        summaries.append(
            {
                "room_id": room.room_id,
                "title": room.title,
                "status": room.status,
                "season": room.season,
                "game_mode": room.game_mode,
                "host_name": room.host_name,
                "host_participant_id": room.host_participant_id,
                "created_by_user_id": room.created_by_user_id,
                "host_user_ids": host_user_ids,
                "participants_count": len(participants),
                "bids_count": bids_count,
                "results_count": results_count,
                "created_at": room.created_at,
                "is_legacy_unowned": missing_owner and missing_host_uid,
                "is_test_title": room.title in LEGACY_TEST_TITLES,
            }
        )
    return summaries


def _global_snapshot_counts(db) -> Dict[str, int]:
    return {
        "players": db.query(PlayerModel).count(),
        "player_seasons": db.query(PlayerSeasonModel).count(),
        "squad_snapshots": db.query(SquadSnapshotModel).count(),
        "users": db.query(UserModel).count(),
    }


def _print_table(items: List[Dict]) -> None:
    if not items:
        print("No matching auction rooms found.")
        return
    print(
        f"{'ROOM_ID':<16} {'STATUS':<10} {'CREATOR_UID':<16} {'HOST_NAME':<16} "
        f"{'P/B/R':<10} {'TITLE'}"
    )
    print("-" * 96)
    for item in items:
        creator_display = item["created_by_user_id"] or "MISSING"
        counts = f"{item['participants_count']}/{item['bids_count']}/{item['results_count']}"
        print(
            f"{item['room_id']:<16} {item['status']:<10} {creator_display:<16} "
            f"{item['host_name']:<16} {counts:<10} {item['title']}"
        )


def cleanup_rooms_by_ids(
    room_ids: List[str],
    execute: bool = False,
    confirm_phrase: str | None = None,
    allow_live: bool = False,
) -> Dict:
    """
    Safely inspects and optionally deletes ONLY the selected room IDs in one DB transaction.
    Idempotent: already-deleted room IDs are reported cleanly without errors.
    """
    unique_ids = list(dict.fromkeys(rid.strip() for rid in room_ids if rid and rid.strip()))
    if not unique_ids:
        raise ValueError("At least one room_id must be specified.")

    db = SessionLocal()
    try:
        before_global = _global_snapshot_counts(db)
        all_summaries = {s["room_id"]: s for s in _collect_room_summaries(db)}

        found = [all_summaries[rid] for rid in unique_ids if rid in all_summaries]
        missing = [rid for rid in unique_ids if rid not in all_summaries]

        print("\n=== TARGET LEGACY CLEANUP SUMMARY ===")
        print(f"Database URL : {settings.DATABASE_URL.split('://')[0]}://***")
        print(f"Requested IDs: {len(unique_ids)} | Found: {len(found)} | Already absent: {len(missing)}")
        if missing:
            print(f"Skipping absent room IDs (idempotent): {', '.join(missing)}")
        _print_table(found)

        if not found:
            logger.info("No target rooms exist in database. Nothing to delete.")
            return {"status": "noop", "deleted_room_ids": [], "skipped_room_ids": missing}

        live_targets = [r for r in found if (r["status"] or "").lower() == "live"]
        if live_targets and not allow_live:
            live_ids = ", ".join(r["room_id"] for r in live_targets)
            raise RuntimeError(
                f"Refusing to delete live auction room(s) [{live_ids}] without --allow-live."
            )

        if not execute:
            print("\nDRY-RUN ONLY: No database changes were made. Pass --execute to commit.")
            return {
                "status": "dry_run",
                "candidate_room_ids": [r["room_id"] for r in found],
                "skipped_room_ids": missing,
            }

        expected_phrase = f"DELETE {len(found)} ROOMS"
        if confirm_phrase is not None:
            if confirm_phrase.strip() != expected_phrase:
                raise RuntimeError(
                    f"Confirmation phrase mismatch. Expected exact phrase: '{expected_phrase}'."
                )
        else:
            typed = input(f"\nType '{expected_phrase}' to permanently delete these rooms: ").strip()
            if typed != expected_phrase:
                print("Deletion aborted by operator.")
                return {"status": "aborted", "deleted_room_ids": []}

        target_ids = [r["room_id"] for r in found]
        try:
            del_bids = (
                db.query(AuctionBidModel)
                .filter(AuctionBidModel.room_id.in_(target_ids))
                .delete(synchronize_session=False)
            )
            del_results = (
                db.query(AuctionResultModel)
                .filter(AuctionResultModel.room_id.in_(target_ids))
                .delete(synchronize_session=False)
            )
            del_participants = (
                db.query(AuctionParticipantModel)
                .filter(AuctionParticipantModel.room_id.in_(target_ids))
                .delete(synchronize_session=False)
            )
            del_rooms = (
                db.query(AuctionRoomModel)
                .filter(AuctionRoomModel.room_id.in_(target_ids))
                .delete(synchronize_session=False)
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Legacy cleanup transaction rolled back due to error: %s", exc)
            raise

        after_global = _global_snapshot_counts(db)
        assert before_global == after_global, (
            f"Safety check failed: global tables changed unexpectedly ({before_global} -> {after_global})"
        )

        result = {
            "status": "deleted",
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "deleted_room_ids": target_ids,
            "skipped_room_ids": missing,
            "deleted_counts": {
                "rooms": del_rooms,
                "participants": del_participants,
                "bids": del_bids,
                "results": del_results,
            },
            "preserved_global_counts": after_global,
        }
        logger.info("Legacy cleanup committed successfully: %s", result)
        return result
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Private maintenance utility to clean up selected legacy auction rooms."
    )
    parser.add_argument("--list", action="store_true", help="List all rooms and highlight legacy unowned rooms.")
    parser.add_argument("--room-ids", nargs="+", help="Explicit room ID(s) to target for cleanup.")
    parser.add_argument(
        "--select-legacy-tests",
        action="store_true",
        help="Select only orphaned automated test rooms (Integration/Explicit/Live Probe).",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually commit transactional deletion (default is safe dry-run).",
    )
    parser.add_argument(
        "--confirm-phrase",
        type=str,
        default=None,
        help="Exact confirmation phrase ('DELETE <N> ROOMS') for scripted maintenance runs.",
    )
    parser.add_argument(
        "--allow-live",
        action="store_true",
        help="Allow deleting a room whose status is 'live' during offline maintenance.",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        summaries = _collect_room_summaries(db)
    finally:
        db.close()

    if args.list or (not args.room_ids and not args.select_legacy_tests):
        qualifying = [s for s in summaries if s["is_legacy_unowned"]]
        print(f"\nTotal auction rooms: {len(summaries)} | Qualifying legacy (unowned): {len(qualifying)}")
        _print_table(qualifying)
        return

    chosen_ids: List[str] = list(args.room_ids or [])
    if args.select_legacy_tests:
        chosen_ids.extend(
            s["room_id"] for s in summaries if s["is_legacy_unowned"] and s["is_test_title"]
        )

    cleanup_rooms_by_ids(
        chosen_ids,
        execute=args.execute,
        confirm_phrase=args.confirm_phrase,
        allow_live=args.allow_live,
    )


if __name__ == "__main__":
    main()
