from datetime import datetime, timezone
from threading import RLock
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.security import make_stable_id
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.models.db_models import (
    AiPlayerRankingModel,
    AuctionBidModel,
    AuctionQueueModel,
    AuctionResultModel,
    AuctionSetPlayerModel,
    PlayerModel,
    PlayerRoleModel,
    PlayerSeasonModel,
    PlayerStatusModel,
    PlayerStatisticsModel,
    PlayerTransactionModel,
    PredictionHistoryModel,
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

    def register_player(
        self,
        name: str,
        role: str = "All-Rounder",
        nationality: str = "India",
        team_code: str = "FREE_AGENT",
        previous_team: Optional[str] = None,
        transaction_type: str = "Retained",
        base_price_cr: float = 0.5,
        source: str = "Team Intelligence Registry",
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Adds a player who is missing from the database into `players`, role/status/stats
        tables, and atomically applies their franchise assignment, trade, or release.
        """
        clean_name = " ".join(str(name or "").split()).strip()
        if len(clean_name) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Player name must be at least 2 characters.",
            )

        valid_roles = {"Batter", "Bowler", "All-Rounder"}
        clean_role = role.strip() if role and role.strip() in valid_roles else "All-Rounder"
        clean_nat = (nationality or "India").strip() or "India"
        is_overseas = 0 if clean_nat.lower() in {"india", "indian"} else 1
        dest = (team_code or "FREE_AGENT").upper().strip()
        if dest not in VALID_DESTINATIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid destination team '{team_code}'.",
            )
        prev = (previous_team or "").upper().strip() or None
        tx_kind = (transaction_type or "Retained").strip()

        with _TRADE_LOCK:
            now_iso = datetime.now(timezone.utc).isoformat()
            tx_date = datetime.now(timezone.utc).date().isoformat()
            pid = make_stable_id(clean_name)

            existing = self.db.query(PlayerModel).filter(PlayerModel.player_id == pid).first()
            if not existing:
                norm = clean_name.lower()
                for cand in self.db.query(PlayerModel).all():
                    c_name = (cand.name or "").strip().lower()
                    c_full = (cand.full_name or "").strip().lower()
                    if norm in {c_name, c_full}:
                        existing = cand
                        pid = cand.player_id
                        break

            created = existing is None
            if created:
                teams_list = [t for t in [prev, dest] if t and t in ACTIVE_FRANCHISES]
                existing = PlayerModel(
                    player_id=pid,
                    name=clean_name,
                    full_name=clean_name,
                    normalized_name=clean_name.lower(),
                    nationality=clean_nat,
                    is_overseas=is_overseas,
                    age=None,
                    base_price_cr=float(base_price_cr or 0.5),
                    auction_available=1 if dest == "FREE_AGENT" else 0,
                    role=clean_role,
                    current_team="" if dest == "FREE_AGENT" else dest,
                    teams_played=", ".join(dict.fromkeys(teams_list)),
                    seasons_active="2027",
                    matches=0,
                    innings_batted=0,
                    runs=0,
                    balls_faced=0,
                    fours=0,
                    sixes=0,
                    batting_average=0.0,
                    strike_rate=0.0,
                    boundary_pct=0.0,
                    innings_bowled=0,
                    balls_bowled=0,
                    runs_conceded=0,
                    wickets=0,
                    economy=0.0,
                    bowling_average=0.0,
                    dot_ball_pct=0.0,
                    recent_form_score=35.0,
                    consistency_score=35.0,
                    impact_score=35.0,
                    source_attribution=source,
                    image_url=None,
                    updated_at=now_iso,
                )
                self.db.add(existing)
                self.db.flush()

                if not self.db.query(PlayerRoleModel).filter(PlayerRoleModel.player_id == pid).first():
                    self.db.add(
                        PlayerRoleModel(
                            player_id=pid,
                            primary_role=clean_role,
                            subcategory=clean_role,
                            secondary_roles_json=f'["{clean_role}"]',
                            role_source=source,
                            updated_at=now_iso,
                        )
                    )
                if not self.db.query(PlayerStatusModel).filter(PlayerStatusModel.player_id == pid).first():
                    self.db.add(
                        PlayerStatusModel(
                            player_id=pid,
                            nationality=clean_nat,
                            nationality_group="Overseas" if is_overseas else "Indian",
                            is_overseas=is_overseas,
                            capped_status="Uncapped",
                            international_verified=1 if is_overseas else 0,
                            is_available=1,
                            status_source=source,
                            updated_at=now_iso,
                        )
                    )
                if not self.db.query(PlayerStatisticsModel).filter(PlayerStatisticsModel.player_id == pid).first():
                    self.db.add(
                        PlayerStatisticsModel(
                            player_id=pid,
                            matches=0,
                            runs=0,
                            wickets=0,
                            batting_average=0.0,
                            strike_rate=0.0,
                            bowling_average=0.0,
                            economy=0.0,
                            recent_matches=0,
                            recent_runs=0,
                            recent_wickets=0,
                            recent_strike_rate=0.0,
                            recent_economy=0.0,
                            last3_seasons_score=35.0,
                            recent_performance_score=35.0,
                            consistency_score=35.0,
                            impact_score=35.0,
                            fitness_score=100.0,
                            source_attribution=source,
                            data_freshness=now_iso,
                            updated_at=now_iso,
                        )
                    )
                if not self.db.query(AiPlayerRankingModel).filter(AiPlayerRankingModel.player_id == pid).first():
                    max_rank_row = self.db.query(AiPlayerRankingModel).count()
                    self.db.add(
                        AiPlayerRankingModel(
                            player_id=pid,
                            primary_role=clean_role,
                            overall_score=35.0,
                            role_score=35.0,
                            ranking_position=max_rank_row + 1,
                            role_rank=max_rank_row + 1,
                            breakdown_json='{"player_impact": 35.0, "recent_performance": 35.0, "consistency": 35.0, "fitness_availability": 100.0}',
                            ranking_explanation=f"Registered via {source} ({clean_role}, {clean_nat}).",
                            data_freshness=now_iso,
                            model_version="registry-v1",
                            computed_at=now_iso,
                        )
                    )

            prior_team = prev or ("" if created else existing.current_team) or "UNASSIGNED"

            self._apply_transfer_atomic(
                player=existing,
                new_team=dest,
                transaction_type=tx_kind,
                source=source,
            )

            tx_payload = None
            if tx_kind in {"Trade", "Release", "Transfer", "Admin Correction"} or dest == "FREE_AGENT":
                tx = PlayerTransactionModel(
                    player_id=pid,
                    player_name=existing.full_name or existing.name,
                    previous_team=prior_team,
                    new_team=dest,
                    transaction_type="Release" if dest == "FREE_AGENT" and tx_kind == "Retained" else tx_kind,
                    transaction_date=tx_date,
                    transaction_status="confirmed",
                    source=source,
                    notes=notes or f"Registered in Team Intelligence ({tx_kind}).",
                    created_at=now_iso,
                )
                self.db.add(tx)
                self.db.flush()
                tx_payload = self._serialize_tx(tx)

            self.db.commit()
            return {
                "created": created,
                "player": {
                    "player_id": existing.player_id,
                    "name": existing.name,
                    "full_name": existing.full_name or existing.name,
                    "role": existing.role,
                    "nationality": existing.nationality,
                    "is_overseas": bool(existing.is_overseas),
                    "current_team": existing.current_team,
                    "base_price_cr": float(existing.base_price_cr or 0.5),
                    "auction_available": bool(existing.auction_available),
                },
                "transaction": tx_payload,
            }

    def update_player(
        self,
        player_id: str,
        name: Optional[str] = None,
        full_name: Optional[str] = None,
        role: Optional[str] = None,
        nationality: Optional[str] = None,
        age: Optional[int] = None,
        base_price_cr: Optional[float] = None,
        auction_available: Optional[int] = None,
        current_team: Optional[str] = None,
        source: str = "Admin Player Update",
    ) -> Dict[str, Any]:
        """Updates mutable profile & squad fields for an existing player cleanly."""
        with _TRADE_LOCK:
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

            if name is not None:
                clean_short = " ".join(name.split()).strip()
                if len(clean_short) < 2:
                    raise HTTPException(status_code=400, detail="Player name must be at least 2 characters.")
                player.name = clean_short
            if full_name is not None:
                clean_full = " ".join(full_name.split()).strip()
                if len(clean_full) < 2:
                    raise HTTPException(status_code=400, detail="Full name must be at least 2 characters.")
                player.full_name = clean_full
                if name is None and player.name == player_id:
                    player.name = clean_full

            player.normalized_name = f"{player.name} {player.full_name or ''}".strip().lower()

            if role is not None:
                valid_roles = {"Batter", "Bowler", "All-Rounder"}
                clean_role = role.strip()
                if clean_role not in valid_roles:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid role '{role}'. Must be one of {sorted(valid_roles)}.",
                    )
                player.role = clean_role
                role_row = self.db.query(PlayerRoleModel).filter(PlayerRoleModel.player_id == player_id).first()
                if role_row:
                    role_row.primary_role = clean_role
                    role_row.subcategory = clean_role
                    role_row.role_source = source
                rank_row = self.db.query(AiPlayerRankingModel).filter(AiPlayerRankingModel.player_id == player_id).first()
                if rank_row:
                    rank_row.primary_role = clean_role

            if nationality is not None:
                clean_nat = nationality.strip() or "India"
                is_os = 0 if clean_nat.lower() in {"india", "indian"} else 1
                player.nationality = clean_nat
                player.is_overseas = is_os
                status_row = self.db.query(PlayerStatusModel).filter(PlayerStatusModel.player_id == player_id).first()
                if status_row:
                    status_row.nationality = clean_nat
                    status_row.nationality_group = "Overseas" if is_os else "Indian"
                    status_row.is_overseas = is_os
                    status_row.status_source = source

            if age is not None:
                player.age = int(age)
            if base_price_cr is not None:
                player.base_price_cr = float(base_price_cr)
            if auction_available is not None:
                player.auction_available = int(auction_available)

            if current_team is not None:
                dest = current_team.upper().strip() or "FREE_AGENT"
                if dest not in VALID_DESTINATIONS:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid franchise '{current_team}'. Must be one of {sorted(VALID_DESTINATIONS)}.",
                    )
                self._apply_transfer_atomic(
                    player=player,
                    new_team=dest,
                    transaction_type="Admin Correction",
                    source=source,
                    auction_available=auction_available,
                )
            else:
                snap = self.db.query(SquadSnapshotModel).filter(SquadSnapshotModel.player_id == player_id).first()
                if snap and role is not None:
                    snap.role = player.role
                player.updated_at = datetime.now(timezone.utc).isoformat()

            self.db.commit()
            self.db.refresh(player)
            return {
                "player_id": player.player_id,
                "name": player.name,
                "full_name": player.full_name or player.name,
                "role": player.role,
                "nationality": player.nationality,
                "is_overseas": bool(player.is_overseas),
                "age": player.age,
                "base_price_cr": float(player.base_price_cr or 0.5),
                "auction_available": bool(player.auction_available),
                "current_team": player.current_team,
            }

    def delete_player(self, player_id: str) -> Dict[str, Any]:
        """Deletes a player and dependent records cleanly across SQLite and PostgreSQL."""
        with _TRADE_LOCK:
            player = self.db.query(PlayerModel).filter(PlayerModel.player_id == player_id).first()
            if not player:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Player '{player_id}' not found.",
                )
            deleted_name = player.full_name or player.name
            for model in (
                AuctionBidModel,
                AuctionResultModel,
                AuctionQueueModel,
                AuctionSetPlayerModel,
                PredictionHistoryModel,
                AiPlayerRankingModel,
                PlayerStatisticsModel,
                PlayerStatusModel,
                PlayerRoleModel,
                PlayerSeasonModel,
                SquadSnapshotModel,
                PlayerTransactionModel,
            ):
                self.db.query(model).filter(model.player_id == player_id).delete(synchronize_session=False)
            self.db.delete(player)
            self.db.commit()
            return {"status": "deleted", "player_id": player_id, "name": deleted_name}

    def list_transactions(
        self,
        player_id: Optional[str] = None,
        team: Optional[str] = None,
        status_filter: Optional[str] = None,
        tx_type: Optional[str] = None,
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
        if tx_type and tx_type != "ALL":
            q = q.filter(PlayerTransactionModel.transaction_type == tx_type)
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
