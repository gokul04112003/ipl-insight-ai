from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.database.repositories import IPLRepository
from ml_engine.recommendation.ranking_engine import generate_player_recommendation


class PredictionService:
    def __init__(self, db: Session):
        self.repo = IPLRepository(db)

    def _build_dataframes(self):
        _, all_players = self.repo.list_players(limit=5000, offset=0)
        career_df = pd.DataFrame(
            [
                {
                    "player_id": p.player_id,
                    "name": p.name,
                    "role": p.role,
                    "current_team": p.current_team,
                    "matches": p.matches,
                    "runs": p.runs,
                    "balls_faced": p.balls_faced,
                    "fours": p.fours,
                    "sixes": p.sixes,
                    "batting_average": p.batting_average,
                    "strike_rate": p.strike_rate,
                    "boundary_pct": p.boundary_pct,
                    "balls_bowled": p.balls_bowled,
                    "wickets": p.wickets,
                    "economy": p.economy,
                    "dot_ball_pct": p.dot_ball_pct,
                    "recent_form_score": p.recent_form_score,
                    "consistency_score": p.consistency_score,
                    "impact_score": p.impact_score,
                }
                for p in all_players
            ]
        )

        snapshots = self.repo.get_squad_snapshots()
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
        return career_df, squad_df

    def predict(
        self,
        player_id: str,
        venue_profile: str = "balanced",
        target_role: Optional[str] = None,
    ) -> Dict[str, Any]:
        player = self.repo.get_player_by_id(player_id)
        if not player:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Player '{player_id}' not found.",
            )

        career_df, squad_df = self._build_dataframes()
        player_row = career_df[career_df["player_id"] == player_id].iloc[0]

        seasons = self.repo.get_player_seasons(player_id)
        player_seasons_df = pd.DataFrame(
            [
                {
                    "season": s.season,
                    "team": s.team,
                    "matches": s.matches,
                    "runs": s.runs,
                    "balls_faced": s.balls_faced,
                    "strike_rate": s.strike_rate,
                    "wickets": s.wickets,
                    "balls_bowled": s.balls_bowled,
                    "runs_conceded": s.runs_conceded,
                    "economy": s.economy,
                    "impact_score": s.impact_score,
                }
                for s in seasons
            ]
        )
        # Merge death-over features if present in processed CSV
        from ml_engine.preprocessing.clean_data import PROCESSED_DIR
        season_csv = PROCESSED_DIR / "player_season_stats.csv"
        if season_csv.exists():
            full_ps = pd.read_csv(season_csv)
            p_sub = full_ps[full_ps["player_id"] == player_id]
            if not p_sub.empty:
                player_seasons_df = p_sub

        result = generate_player_recommendation(
            player_career_row=player_row,
            player_seasons_df=player_seasons_df,
            career_df=career_df,
            squad_df=squad_df,
            venue_profile=venue_profile,
            target_role=target_role,
        )
        self.repo.save_prediction(result, venue_profile=venue_profile, target_role=target_role)
        return result

    def get_history(self, limit: int = 15) -> Dict[str, Any]:
        rows = self.repo.list_prediction_history(limit=limit)
        return {
            "items": [
                {
                    "id": r.id,
                    "player_id": r.player_id,
                    "player_name": r.player_name,
                    "venue_profile": r.venue_profile,
                    "target_role": r.target_role,
                    "best_team": r.best_team,
                    "best_score": r.best_score,
                    "predicted_performance": r.predicted_performance,
                    "confidence": r.confidence,
                    "created_at": r.created_at,
                }
                for r in rows
            ]
        }
