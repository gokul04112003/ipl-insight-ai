from typing import Optional
import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.repositories import IPLRepository
from ml_engine.models.model_evaluation import load_model_metrics
from ml_engine.preprocessing.clean_data import PROCESSED_DIR

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(
    season: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    repo = IPLRepository(db)
    total_players = repo.count_players()

    trends_csv = PROCESSED_DIR / "season_trends.csv"
    seasons_df = pd.read_csv(trends_csv) if trends_csv.exists() else pd.DataFrame()

    if season and not seasons_df.empty:
        sub_df = seasons_df[seasons_df["season"].astype(str) == str(season)]
        if not sub_df.empty:
            seasons_df = sub_df

    total_matches = int(seasons_df["matches"].sum()) if not seasons_df.empty else 0
    total_deliveries = int(seasons_df["legal_balls"].sum()) if not seasons_df.empty else 0
    if not seasons_df.empty:
        s_min = str(seasons_df["season"].min())
        s_max = str(seasons_df["season"].max())
        season_span = s_min if s_min == s_max else f"{s_min}–{s_max}"
    else:
        season_span = "—"

    _, top_batters = repo.list_players(sort_by="impact_score", limit=20)
    impact_leader = next((p for p in top_batters if p.runs >= 300), top_batters[0] if top_batters else None)
    _, top_bowlers = repo.list_players(role="Bowler", sort_by="impact_score", limit=10)
    bowling_leader = top_bowlers[0] if top_bowlers else None

    def _serialize(p):
        if not p:
            return None
        return {
            "player_id": p.player_id,
            "name": p.name,
            "role": p.role,
            "current_team": p.current_team,
            "runs": p.runs,
            "strike_rate": p.strike_rate,
            "wickets": p.wickets,
            "economy": p.economy,
            "impact_score": p.impact_score,
        }

    return {
        "summary": {
            "total_players": total_players,
            "total_matches": total_matches,
            "total_deliveries": total_deliveries,
            "season_span": season_span,
        },
        "impact_leader": _serialize(impact_leader),
        "bowling_leader": _serialize(bowling_leader),
        "model_metrics": load_model_metrics(),
    }


@router.get("/seasons")
def season_trends():
    trends_csv = PROCESSED_DIR / "season_trends.csv"
    if not trends_csv.exists():
        return {"seasons": []}
    df = pd.read_csv(trends_csv).sort_values("season")
    records = [
        {
            "season": str(r["season"]),
            "matches": int(r["matches"]),
            "avg_run_rate": float(r["avg_run_rate"]),
            "sixes_per_match": float(r["sixes_per_match"]),
            "boundary_pct": float(r["boundary_pct"]),
            "total_wickets": int(r["total_wickets"]),
        }
        for _, r in df.iterrows()
    ]
    return {"seasons": records}


@router.get("/venues")
def venue_matrix():
    venue_csv = PROCESSED_DIR / "venue_stats.csv"
    if not venue_csv.exists():
        return {"venues": []}
    df = pd.read_csv(venue_csv).sort_values("matches", ascending=False)
    records = [
        {
            "venue": str(r["venue"]),
            "short_name": str(r["short_name"]),
            "matches": int(r["matches"]),
            "avg_run_rate": float(r["avg_run_rate"]),
            "boundary_pct": float(r["boundary_pct"]),
            "dot_ball_pct": float(r["dot_ball_pct"]),
            "wickets_per_match": float(r["wickets_per_match"]),
            "surface_profile": str(r["surface_profile"]),
        }
        for _, r in df.iterrows()
    ]
    return {"venues": records}
