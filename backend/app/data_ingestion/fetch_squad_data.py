from datetime import datetime, timezone
from typing import Dict, List

import pandas as pd

from app.core.security import make_stable_id
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES


def build_verified_squad_snapshots(
    player_season_df: pd.DataFrame,
    player_career_df: pd.DataFrame,
    roster_df: pd.DataFrame | None = None,
) -> List[dict]:
    """
    Builds franchise squad snapshots strictly from verified match appearances in the
    latest available IPL season per franchise. Never fabricates unverified future squads.
    """
    snapshot_ts = datetime.now(timezone.utc).isoformat()
    role_map: Dict[str, str] = dict(
        zip(player_career_df["player_id"], player_career_df["role"])
    )

    snapshots: List[dict] = []

    if roster_df is not None and not roster_df.empty:
        # Use official Cricsheet match roster info for each active franchise's latest season
        for team_code, team_name in ACTIVE_FRANCHISES.items():
            team_rows = roster_df[roster_df["team_code"] == team_code]
            if team_rows.empty:
                continue
            latest_season = str(team_rows["season"].max())
            latest_players = team_rows[team_rows["season"] == latest_season]["player_name"].unique()
            for pname in sorted(latest_players):
                pid = make_stable_id(pname)
                if pid not in role_map:
                    continue
                snapshots.append(
                    {
                        "team_code": team_code,
                        "team_name": team_name,
                        "season": latest_season,
                        "snapshot_timestamp": snapshot_ts,
                        "player_id": pid,
                        "role": role_map[pid],
                        "source_attribution": f"Cricsheet Match Rosters (IPL {latest_season})",
                    }
                )
        if snapshots:
            return snapshots

    # Fallback: derive from player_season_df latest season per franchise
    for team_code, team_name in ACTIVE_FRANCHISES.items():
        t_rows = player_season_df[player_season_df["team"] == team_code]
        if t_rows.empty:
            continue
        latest_season = str(t_rows["season"].max())
        latest_players = t_rows[t_rows["season"] == latest_season]
        for _, row in latest_players.iterrows():
            pid = row["player_id"]
            snapshots.append(
                {
                    "team_code": team_code,
                    "team_name": team_name,
                    "season": latest_season,
                    "snapshot_timestamp": snapshot_ts,
                    "player_id": pid,
                    "role": role_map.get(pid, "Batter"),
                    "source_attribution": f"Cricsheet Deliveries (IPL {latest_season})",
                }
            )
    return snapshots
