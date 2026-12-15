from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.database.repositories import IPLRepository
from ml_engine.preprocessing.clean_data import PROCESSED_DIR
from ml_engine.recommendation.team_matcher import find_similar_players


def _compute_radar_metrics(p) -> Dict[str, float]:
    sr = float(p.strike_rate or 0.0)
    bat_avg = float(p.batting_average or 0.0)
    b_pct = float(p.boundary_pct or 0.0)
    econ = float(p.economy or 0.0)
    dot_pct = float(p.dot_ball_pct or 0.0)
    balls_bowled = int(p.balls_bowled or 0)
    wkts_pm = (int(p.wickets or 0) / max(1, int(p.matches or 1)))

    boundary_power = float(np.clip((b_pct / 22.0) * 75.0 + (sr / 160.0) * 25.0, 10.0, 99.0)) if p.balls_faced > 0 else 15.0
    consistency = float(np.clip(p.consistency_score or 50.0, 15.0, 98.0))
    death_tempo = float(np.clip((sr / 165.0) * 85.0 + (bat_avg / 45.0) * 15.0, 12.0, 99.0)) if p.balls_faced > 0 else 20.0
    bowling_control = (
        float(np.clip(((9.8 - econ) / 3.4) * 65.0 + (dot_pct / 45.0) * 35.0, 15.0, 99.0))
        if balls_bowled >= 18
        else 18.0
    )
    strike_threat = (
        float(np.clip((wkts_pm / 1.4) * 78.0 + (dot_pct / 45.0) * 22.0, 15.0, 99.0))
        if balls_bowled >= 18
        else float(np.clip((bat_avg / 42.0) * 75.0 + 20.0, 15.0, 95.0))
    )
    recent_form = float(np.clip(p.recent_form_score or 50.0, 15.0, 99.0))

    return {
        "boundary_power": round(boundary_power, 1),
        "consistency": round(consistency, 1),
        "death_tempo": round(death_tempo, 1),
        "bowling_control": round(bowling_control, 1),
        "strike_threat": round(strike_threat, 1),
        "recent_form": round(recent_form, 1),
    }


def _player_to_dict(p) -> Dict[str, Any]:
    return {
        "player_id": p.player_id,
        "name": p.name,
        "full_name": p.full_name or p.name,
        "nationality": p.nationality or "India",
        "is_overseas": bool(p.is_overseas),
        "age": p.age,
        "base_price_cr": float(p.base_price_cr or 1.0),
        "auction_available": bool(p.auction_available if p.auction_available is not None else 1),
        "role": p.role,
        "current_team": p.current_team,
        "teams_played": [t.strip() for t in (p.teams_played or "").split(",") if t.strip()],
        "seasons_active": p.seasons_active,
        "matches": p.matches,
        "innings_batted": p.innings_batted,
        "runs": p.runs,
        "balls_faced": p.balls_faced,
        "fours": p.fours,
        "sixes": p.sixes,
        "batting_average": p.batting_average,
        "strike_rate": p.strike_rate,
        "boundary_pct": p.boundary_pct,
        "innings_bowled": p.innings_bowled,
        "balls_bowled": p.balls_bowled,
        "runs_conceded": p.runs_conceded,
        "wickets": p.wickets,
        "economy": p.economy,
        "bowling_average": p.bowling_average,
        "dot_ball_pct": p.dot_ball_pct,
        "recent_form_score": p.recent_form_score,
        "consistency_score": p.consistency_score,
        "impact_score": p.impact_score,
        "radar": _compute_radar_metrics(p),
    }


class PlayerService:
    def __init__(self, db: Session):
        self.repo = IPLRepository(db)

    def list_players(
        self,
        search: Optional[str] = None,
        role: Optional[str] = None,
        team: Optional[str] = None,
        sort_by: str = "impact_score",
        limit: int = 24,
        offset: int = 0,
    ) -> Dict[str, Any]:
        total, items = self.repo.list_players(
            search=search, role=role, team=team, sort_by=sort_by, limit=limit, offset=offset
        )
        return {
            "total": total,
            "players": [
                {
                    "player_id": p.player_id,
                    "name": p.name,
                    "full_name": p.full_name or p.name,
                    "nationality": p.nationality or "India",
                    "is_overseas": bool(p.is_overseas),
                    "age": p.age,
                    "base_price_cr": float(p.base_price_cr or 1.0),
                    "auction_available": bool(p.auction_available if p.auction_available is not None else 1),
                    "role": p.role,
                    "current_team": p.current_team,
                    "teams_played": p.teams_played,
                    "seasons_active": p.seasons_active,
                    "matches": p.matches,
                    "runs": p.runs,
                    "batting_average": p.batting_average,
                    "strike_rate": p.strike_rate,
                    "boundary_pct": p.boundary_pct,
                    "wickets": p.wickets,
                    "economy": p.economy,
                    "dot_ball_pct": p.dot_ball_pct,
                    "recent_form_score": p.recent_form_score,
                    "consistency_score": p.consistency_score,
                    "impact_score": p.impact_score,
                }
                for p in items
            ],
        }

    def get_player_profile(self, player_id: str) -> Dict[str, Any]:
        player = self.repo.get_player_by_id(player_id)
        if not player:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Player '{player_id}' not found.",
            )

        seasons = self.repo.get_player_seasons(player_id)
        season_history = [
            {
                "season": s.season,
                "team": s.team,
                "matches": s.matches,
                "runs": s.runs,
                "strike_rate": round(s.strike_rate, 1),
                "wickets": s.wickets,
                "economy": round(s.economy, 2),
                "impact_score": round(s.impact_score, 1),
            }
            for s in seasons
        ]

        phase_splits: List[Dict[str, Any]] = []
        phase_csv = PROCESSED_DIR / "player_phase_stats.csv"
        if phase_csv.exists():
            pdf = pd.read_csv(phase_csv)
            sub = pdf[pdf["player_id"] == player_id]
            phase_order = ["Powerplay (1-6)", "Middle (7-15)", "Death (16-20)"]
            for phase_name in phase_order:
                row = sub[sub["phase"] == phase_name]
                if row.empty:
                    phase_splits.append(
                        {
                            "phase": phase_name,
                            "runs": 0,
                            "strike_rate": 0.0,
                            "boundary_pct": 0.0,
                            "wickets": 0,
                            "economy": 0.0,
                        }
                    )
                else:
                    r = row.iloc[0]
                    phase_splits.append(
                        {
                            "phase": phase_name,
                            "runs": int(r["runs"]),
                            "strike_rate": round(float(r["strike_rate"]), 1),
                            "boundary_pct": round(float(r["boundary_pct"]), 1),
                            "wickets": int(r["wickets"]),
                            "economy": round(float(r["economy"]), 2),
                        }
                    )

        career_csv = PROCESSED_DIR / "player_career_stats.csv"
        similar = []
        if career_csv.exists():
            cdf = pd.read_csv(career_csv)
            similar = find_similar_players(player_id, cdf, top_k=4)

        from app.services.trade_service import TradeService

        data = _player_to_dict(player)
        data["season_history"] = season_history
        data["phase_splits"] = phase_splits
        data["similar_players"] = similar
        data["transactions"] = TradeService(self.repo.db).list_transactions(
            player_id=player_id, limit=20
        )
        return data

    def compare_players(self, player_a_id: str, player_b_id: str) -> Dict[str, Any]:
        pa = self.repo.get_player_by_id(player_a_id)
        pb = self.repo.get_player_by_id(player_b_id)
        if not pa or not pb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or both comparison players could not be found.",
            )

        da = _player_to_dict(pa)
        db_dict = _player_to_dict(pb)

        vec_a = np.array(list(da["radar"].values()), dtype=float)
        vec_b = np.array(list(db_dict["radar"].values()), dtype=float)
        denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
        sim = float(np.dot(vec_a, vec_b) / denom) if denom > 0 else 0.0

        leader = pa.name if pa.impact_score >= pb.impact_score else pb.name
        diff = abs(float(pa.impact_score) - float(pb.impact_score))
        summary = (
            f"{leader} leads on overall IPL Impact Index by {diff:.1f} points. "
            f"{pa.name} ({pa.role}) posts {pa.strike_rate:.1f} SR / {pa.economy:.2f} econ vs "
            f"{pb.name} ({pb.role}) at {pb.strike_rate:.1f} SR / {pb.economy:.2f} econ."
        )

        return {
            "player_a": da,
            "player_b": db_dict,
            "similarity_score": round(sim, 3),
            "summary": summary,
        }
