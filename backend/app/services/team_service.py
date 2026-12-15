from typing import Any, Dict, List

import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.database.repositories import IPLRepository
from ml_engine.recommendation.team_matcher import compute_franchise_squad_metrics


class TeamService:
    def __init__(self, db: Session):
        self.repo = IPLRepository(db)

    def _squad_dataframe(self) -> pd.DataFrame:
        rows = self.repo.get_squad_snapshots()
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame(
            [
                {
                    "team_code": r.team_code,
                    "team_name": r.team_name,
                    "season": r.season,
                    "snapshot_timestamp": r.snapshot_timestamp,
                    "player_id": r.player_id,
                    "role": r.role,
                    "source_attribution": r.source_attribution,
                }
                for r in rows
            ]
        )

    def list_teams(self) -> Dict[str, Any]:
        squad_df = self._squad_dataframe()
        metrics = compute_franchise_squad_metrics(squad_df)
        teams = list(metrics.values())
        return {"teams": teams}

    def get_team_detail(self, team_code: str) -> Dict[str, Any]:
        code = team_code.upper().strip()
        if code not in ACTIVE_FRANCHISES:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Franchise '{team_code}' not found.",
            )

        squad_df = self._squad_dataframe()
        metrics = compute_franchise_squad_metrics(squad_df)
        info = metrics[code]

        snapshots = self.repo.get_squad_snapshots(team_code=code)
        latest_season = info["snapshot_season"]
        roster_ids = [s.player_id for s in snapshots if str(s.season) == str(latest_season)]

        roster: List[Dict[str, Any]] = []
        for pid in roster_ids:
            p = self.repo.get_player_by_id(pid)
            if p:
                roster.append(
                    {
                        "player_id": p.player_id,
                        "name": p.name,
                        "full_name": p.full_name or p.name,
                        "nationality": p.nationality or "India",
                        "is_overseas": bool(p.is_overseas),
                        "role": p.role,
                        "matches": p.matches,
                        "runs": p.runs,
                        "strike_rate": p.strike_rate,
                        "wickets": p.wickets,
                        "economy": p.economy,
                        "impact_score": p.impact_score,
                    }
                )
        roster.sort(key=lambda x: x["impact_score"], reverse=True)

        from app.services.trade_service import TradeService
        recent_trades = TradeService(self.repo.db).list_transactions(team=code, limit=15)

        gap_summary = (
            f"Verified IPL {latest_season} snapshot indexes {len(roster)} active players "
            f"({info['role_counts'].get('Batter', 0)} Batters, {info['role_counts'].get('Bowler', 0)} Bowlers, "
            f"{info['role_counts'].get('All-Rounder', 0)} All-Rounders). Highest positional priority: {info['top_need_role']}."
        )

        return {
            **info,
            "gap_summary": gap_summary,
            "roster": roster,
            "recent_trades": recent_trades,
        }
