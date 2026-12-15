from datetime import datetime, timezone
from threading import RLock
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.models.db_models import (
    PlayerModel,
    PlayerSeasonModel,
    PlayerTransactionModel,
    SquadSnapshotModel,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)
_TRADE_LOCK = RLock()

VALID_DESTINATIONS = set(ACTIVE_FRANCHISES.keys()) | {"FREE_AGENT"}


class TradeService:
    def __init__(self, db: Session):
        self.db = db

    def _apply_transfer_atomic(
        self,
        player: PlayerModel,
        new_team: str,
        transaction_type: str,
        source: str,
        auction_available: Optional[int] = None,
    ) -> None:
        """
        Applies an atomic squad transfer for `player` without touching historical
        batting/bowling statistics or `player_seasons`.
        """
        # 1. Remove player from any existing squad snapshots across all franchises
        #    so the player can never exist in two active squads simultaneously.
        self.db.query(SquadSnapshotModel).filter(
            SquadSnapshotModel.player_id == player.player_id
        ).delete(synchronize_session=False)

        # 2. Add to destination franchise's latest verified season snapshot (if active team)
        if new_team in ACTIVE_FRANCHISES:
            latest_season_row = (
                self.db.query(SquadSnapshotModel.season)
                .filter(SquadSnapshotModel.team_code == new_team)
                .order_by(desc(SquadSnapshotModel.season))
                .first()
            )
            target_season = str(latest_season_row[0]) if latest_season_row else "2026"
            now_iso = datetime.now(timezone.utc).isoformat()
            self.db.add(
                SquadSnapshotModel(
                    team_code=new_team,
                    team_name=ACTIVE_FRANCHISES[new_team],
                    season=target_season,
                    snapshot_timestamp=now_iso,
                    player_id=player.player_id,
                    role=player.role,
                    source_attribution=source,
                )
            )

        # 3. Update current_team & teams_played without overwriting career/season stats
        player.current_team = "" if new_team == "FREE_AGENT" else new_team
        existing_teams = [t.strip() for t in (player.teams_played or "").split(",") if t.strip()]
        if new_team in ACTIVE_FRANCHISES and new_team not in existing_teams:
            existing_teams.append(new_team)
            player.teams_played = ", ".join(existing_teams)

        if auction_available is not None:
            player.auction_available = int(auction_available)
        else:
            # Traded / retained players are locked out of open auction pool unless released
            player.auction_available = 1 if new_team == "FREE_AGENT" else 0

        player.updated_at = datetime.now(timezone.utc).isoformat()

    def create_or_apply_trade(
        self,
        player_id: str,
        new_team: str,
        transaction_type: str = "Trade",
        transaction_date: Optional[str] = None,
        transaction_status: str = "confirmed",
        source: str = "Admin Correction",
        notes: Optional[str] = None,
        auction_available: Optional[int] = None,
    ) -> Dict[str, Any]:
        dest = new_team.upper().strip()
        if dest not in VALID_DESTINATIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid destination team '{new_team}'. Must be one of {sorted(VALID_DESTINATIONS)}.",
            )

        tx_date = transaction_date or datetime.now(timezone.utc).date().isoformat()
        now_iso = datetime.now(timezone.utc).isoformat()

        with _TRADE_LOCK:
            try:
                player = (
                    self.db.query(PlayerModel)
                    .filter(PlayerModel.player_id == player_id)
                    .with_for_update()
                    .first()
                )
                if not player:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Player '{player_id}' not found.",
                    )

                prev_team = player.current_team or "UNASSIGNED"
                tx = PlayerTransactionModel(
                    player_id=player.player_id,
                    player_name=player.full_name or player.name,
                    previous_team=prev_team,
                    new_team=dest,
                    transaction_type=transaction_type,
                    transaction_date=tx_date,
                    transaction_status=transaction_status,
                    source=source,
                    notes=notes,
                    created_at=now_iso,
                )
                self.db.add(tx)

                if transaction_status == "confirmed":
                    self._apply_transfer_atomic(
                        player=player,
                        new_team=dest,
                        transaction_type=transaction_type,
                        source=source,
                        auction_available=auction_available,
                    )

                self.db.commit()
                self.db.refresh(tx)
                return self._serialize_tx(tx)
            except HTTPException:
                self.db.rollback()
                raise
            except Exception as exc:
                self.db.rollback()
                logger.exception("Atomic trade transaction failed: %s", exc)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to commit player trade transaction.",
                )

    def confirm_or_correct_trade(
        self,
        tx_id: int,
        new_team: Optional[str] = None,
        transaction_status: Optional[str] = None,
        source: Optional[str] = None,
        notes: Optional[str] = None,
        auction_available: Optional[int] = None,
    ) -> Dict[str, Any]:
        with _TRADE_LOCK:
            try:
                tx = (
                    self.db.query(PlayerTransactionModel)
                    .filter(PlayerTransactionModel.id == tx_id)
                    .with_for_update()
                    .first()
                )
                if not tx:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Transaction {tx_id} not found.",
                    )

                player = (
                    self.db.query(PlayerModel)
                    .filter(PlayerModel.player_id == tx.player_id)
                    .with_for_update()
                    .first()
                )
                if not player:
                    raise HTTPException(status_code=404, detail="Player not found.")

                if new_team is not None:
                    dest = new_team.upper().strip()
                    if dest not in VALID_DESTINATIONS:
                        raise HTTPException(status_code=400, detail=f"Invalid destination team '{new_team}'.")
                    tx.new_team = dest
                if transaction_status is not None:
                    tx.transaction_status = transaction_status
                if source is not None:
                    tx.source = source
                if notes is not None:
                    tx.notes = notes

                if tx.transaction_status == "confirmed":
                    self._apply_transfer_atomic(
                        player=player,
                        new_team=tx.new_team,
                        transaction_type=tx.transaction_type,
                        source=tx.source,
                        auction_available=auction_available,
                    )
                elif tx.transaction_status == "reverted" and tx.previous_team in ACTIVE_FRANCHISES:
                    self._apply_transfer_atomic(
                        player=player,
                        new_team=tx.previous_team,
                        transaction_type="Revert",
                        source=tx.source,
                        auction_available=1,
                    )

                self.db.commit()
                self.db.refresh(tx)
                return self._serialize_tx(tx)
            except HTTPException:
                self.db.rollback()
                raise
            except Exception as exc:
                self.db.rollback()
                logger.exception("Trade correction failed: %s", exc)
                raise HTTPException(status_code=500, detail="Trade correction failed.")

    def reapply_confirmed_transactions(self) -> int:
        """
        Re-applies all confirmed manual/API trades chronologically after a Cricsheet sync
        so historical stat refreshes never overwrite verified trade assignments.
        """
        confirmed = (
            self.db.query(PlayerTransactionModel)
            .filter(PlayerTransactionModel.transaction_status == "confirmed")
            .order_by(PlayerTransactionModel.transaction_date, PlayerTransactionModel.id)
            .all()
        )
        applied = 0
        for tx in confirmed:
            # Skip auto-detected Cricsheet season transitions (already in Cricsheet snapshot)
            if tx.source.startswith("Cricsheet Season Transition"):
                continue
            player = (
                self.db.query(PlayerModel)
                .filter(PlayerModel.player_id == tx.player_id)
                .first()
            )
            if player:
                self._apply_transfer_atomic(
                    player=player,
                    new_team=tx.new_team,
                    transaction_type=tx.transaction_type,
                    source=tx.source,
                )
                applied += 1
        self.db.commit()
        return applied

    def sync_verified_season_transfers(self) -> Dict[str, Any]:
        """
        Detects verified franchise transfers strictly from observed season-to-season
        team changes in Cricsheet `player_seasons` (never fabricates unverified trades).
        """
        all_seasons = (
            self.db.query(PlayerSeasonModel)
            .order_by(PlayerSeasonModel.player_id, PlayerSeasonModel.season)
            .all()
        )
        by_player: Dict[str, List[PlayerSeasonModel]] = {}
        for row in all_seasons:
            by_player.setdefault(row.player_id, []).append(row)

        existing_keys = {
            (t.player_id, t.previous_team, t.new_team, t.transaction_date)
            for t in self.db.query(PlayerTransactionModel).all()
        }

        now_iso = datetime.now(timezone.utc).isoformat()
        added = 0
        for pid, rows in by_player.items():
            if len(rows) < 2:
                continue
            prev_row, curr_row = rows[-2], rows[-1]
            prev_t = (prev_row.team or "").strip()
            curr_t = (curr_row.team or "").strip()
            if (
                prev_t in ACTIVE_FRANCHISES
                and curr_t in ACTIVE_FRANCHISES
                and prev_t != curr_t
            ):
                tx_date = f"{curr_row.season}-03-01"
                key = (pid, prev_t, curr_t, tx_date)
                if key in existing_keys:
                    continue
                player = self.db.query(PlayerModel).filter(PlayerModel.player_id == pid).first()
                if not player:
                    continue
                self.db.add(
                    PlayerTransactionModel(
                        player_id=pid,
                        player_name=player.full_name or player.name,
                        previous_team=prev_t,
                        new_team=curr_t,
                        transaction_type="Verified Season Transfer",
                        transaction_date=tx_date,
                        transaction_status="confirmed",
                        source=f"Cricsheet Season Transition (IPL {curr_row.season})",
                        notes=f"Observed franchise change from {prev_t} ({prev_row.season}) to {curr_t} ({curr_row.season}).",
                        created_at=now_iso,
                    )
                )
                existing_keys.add(key)
                added += 1

        self.db.commit()
        return {"detected_transfers": added, "timestamp": now_iso}

    def list_transactions(
        self,
        player_id: Optional[str] = None,
        team: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(PlayerTransactionModel)
        if player_id:
            q = q.filter(PlayerTransactionModel.player_id == player_id)
        if team and team != "ALL":
            q = q.filter(
                (PlayerTransactionModel.previous_team == team)
                | (PlayerTransactionModel.new_team == team)
            )
        if status_filter and status_filter != "ALL":
            q = q.filter(PlayerTransactionModel.transaction_status == status_filter)
        rows = q.order_by(desc(PlayerTransactionModel.transaction_date), desc(PlayerTransactionModel.id)).limit(limit).all()
        return [self._serialize_tx(r) for r in rows]

    @staticmethod
    def _serialize_tx(tx: PlayerTransactionModel) -> Dict[str, Any]:
        return {
            "id": tx.id,
            "player_id": tx.player_id,
            "player_name": tx.player_name,
            "previous_team": tx.previous_team,
            "new_team": tx.new_team,
            "transaction_type": tx.transaction_type,
            "transaction_date": tx.transaction_date,
            "transaction_status": tx.transaction_status,
            "source": tx.source,
            "notes": tx.notes,
            "created_at": tx.created_at,
        }
