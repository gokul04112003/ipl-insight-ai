import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import desc, text
from sqlalchemy.orm import Session

from app.models.db_models import (
    PlayerModel,
    PlayerSeasonModel,
    PredictionHistoryModel,
    SquadSnapshotModel,
    SyncLogModel,
)


class IPLRepository:
    def __init__(self, db: Session):
        self.db = db

    def count_players(self) -> int:
        return self.db.query(PlayerModel).count()

    def upsert_players_and_seasons(
        self,
        career_df: pd.DataFrame,
        season_df: pd.DataFrame,
        squad_snapshots: List[dict],
        source_attribution: str,
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()

        # Preserve existing PlayerModel primary keys & foreign-key dependents (trades, auction queues)
        existing_players = {
            p.player_id: p for p in self.db.query(PlayerModel).all()
        }
        for _, row in career_df.iterrows():
            pid = str(row["player_id"])
            img = row.get("image_url")
            clean_img = str(img).strip() if pd.notna(img) and str(img).strip() else None
            age_val = int(row["age"]) if pd.notna(row.get("age")) and str(row.get("age")).strip() else None
            norm_name = str(f"{row['name']} {row.get('full_name') or ''}".strip().lower())
            fields = {
                "name": str(row["name"]),
                "full_name": str(row.get("full_name") or row["name"]),
                "normalized_name": norm_name,
                "nationality": str(row.get("nationality") or "India"),
                "is_overseas": int(row.get("is_overseas") or 0),
                "age": age_val,
                "base_price_cr": float(row.get("base_price_cr") or 1.0),
                "auction_available": int(row.get("auction_available", 1)),
                "role": str(row["role"]),
                "current_team": str(row["current_team"]),
                "teams_played": str(row["teams_played"]),
                "seasons_active": str(row["seasons_active"]),
                "matches": int(row["matches"]),
                "innings_batted": int(row["innings_batted"]),
                "runs": int(row["runs"]),
                "balls_faced": int(row["balls_faced"]),
                "fours": int(row["fours"]),
                "sixes": int(row["sixes"]),
                "batting_average": float(row["batting_average"]),
                "strike_rate": float(row["strike_rate"]),
                "boundary_pct": float(row["boundary_pct"]),
                "innings_bowled": int(row["innings_bowled"]),
                "balls_bowled": int(row["balls_bowled"]),
                "runs_conceded": int(row["runs_conceded"]),
                "wickets": int(row["wickets"]),
                "economy": float(row["economy"]),
                "bowling_average": float(row["bowling_average"]),
                "dot_ball_pct": float(row["dot_ball_pct"]),
                "recent_form_score": float(row["recent_form_score"]),
                "consistency_score": float(row["consistency_score"]),
                "impact_score": float(row["impact_score"]),
                "source_attribution": source_attribution,
                "image_url": clean_img,
                "updated_at": now_iso,
            }
            existing = existing_players.get(pid)
            if existing is not None:
                for k, v in fields.items():
                    if k == "image_url" and v is None and existing.image_url:
                        continue
                    setattr(existing, k, v)
            else:
                self.db.add(PlayerModel(player_id=pid, **fields))
        self.db.flush()

        # Refresh player_seasons and squad_snapshots cleanly inside transaction
        self.db.query(PlayerSeasonModel).delete()
        self.db.query(SquadSnapshotModel).delete()
        self.db.flush()

        season_objs = [
            PlayerSeasonModel(
                player_id=str(row["player_id"]),
                season=str(row["season"]),
                team=str(row["team"]),
                matches=int(row["matches"]),
                runs=int(row["runs"]),
                balls_faced=int(row["balls_faced"]),
                strike_rate=float(row["strike_rate"]),
                wickets=int(row["wickets"]),
                balls_bowled=int(row["balls_bowled"]),
                runs_conceded=int(row["runs_conceded"]),
                economy=float(row["economy"]),
                impact_score=float(row["impact_score"]),
            )
            for _, row in season_df.iterrows()
        ]
        self.db.bulk_save_objects(season_objs)

        squad_objs = [
            SquadSnapshotModel(
                team_code=s["team_code"],
                team_name=s["team_name"],
                season=str(s["season"]),
                snapshot_timestamp=s["snapshot_timestamp"],
                player_id=s["player_id"],
                role=s["role"],
                source_attribution=s["source_attribution"],
            )
            for s in squad_snapshots
        ]
        self.db.bulk_save_objects(squad_objs)
        self.db.commit()

    def record_sync_log(
        self,
        source: str,
        status: str,
        records: int,
        duplicates_resolved: int,
        details: str,
    ) -> None:
        log = SyncLogModel(
            source=source,
            status=status,
            records=records,
            duplicates_resolved=duplicates_resolved,
            details=details,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        self.db.add(log)
        self.db.commit()

    def list_players(
        self,
        search: Optional[str] = None,
        role: Optional[str] = None,
        team: Optional[str] = None,
        sort_by: str = "impact_score",
        limit: int = 24,
        offset: int = 0,
    ) -> tuple[int, List[PlayerModel]]:
        query = self.db.query(PlayerModel)
        if search:
            term = f"%{search.strip().lower()}%"
            query = query.filter(PlayerModel.normalized_name.like(term))
        if role and role != "ALL":
            query = query.filter(PlayerModel.role == role)
        if team and team != "ALL":
            query = query.filter(PlayerModel.current_team == team)

        sort_map = {
            "impact_score": PlayerModel.impact_score,
            "runs": PlayerModel.runs,
            "wickets": PlayerModel.wickets,
            "strike_rate": PlayerModel.strike_rate,
            "matches": PlayerModel.matches,
        }
        sort_col = sort_map.get(sort_by, PlayerModel.impact_score)
        total = query.count()
        items = query.order_by(desc(sort_col)).offset(offset).limit(limit).all()
        return total, items

    def get_player_by_id(self, player_id: str) -> Optional[PlayerModel]:
        return self.db.query(PlayerModel).filter(PlayerModel.player_id == player_id).first()

    def get_player_seasons(self, player_id: str) -> List[PlayerSeasonModel]:
        return (
            self.db.query(PlayerSeasonModel)
            .filter(PlayerSeasonModel.player_id == player_id)
            .order_by(PlayerSeasonModel.season)
            .all()
        )

    def get_squad_snapshots(self, team_code: Optional[str] = None) -> List[SquadSnapshotModel]:
        q = self.db.query(SquadSnapshotModel)
        if team_code:
            q = q.filter(SquadSnapshotModel.team_code == team_code)
        return q.all()

    def save_prediction(self, payload: Dict[str, Any], venue_profile: str, target_role: Optional[str]) -> None:
        entry = PredictionHistoryModel(
            player_id=payload["player_id"],
            player_name=payload["player_name"],
            venue_profile=venue_profile,
            target_role=target_role,
            best_team=payload["best_team"],
            best_score=float(payload["best_suitability_score"]),
            predicted_performance=float(payload["predicted_performance_score"]),
            confidence=float(payload["confidence"]),
            payload_json=json.dumps(payload),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self.db.add(entry)
        self.db.commit()

    def list_prediction_history(self, limit: int = 15) -> List[PredictionHistoryModel]:
        return (
            self.db.query(PredictionHistoryModel)
            .order_by(desc(PredictionHistoryModel.id))
            .limit(limit)
            .all()
        )

    def list_sync_logs(self, limit: int = 15) -> List[SyncLogModel]:
        return (
            self.db.query(SyncLogModel)
            .order_by(desc(SyncLogModel.id))
            .limit(limit)
            .all()
        )
