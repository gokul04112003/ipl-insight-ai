from typing import List, Tuple

import numpy as np
import pandas as pd

FEATURE_COLUMNS: List[str] = [
    "prior_seasons_count",
    "prior_matches_avg",
    "prior_runs_per_match",
    "prior_strike_rate",
    "prior_batting_avg",
    "prior_boundary_pct",
    "prior_wickets_per_match",
    "prior_economy",
    "prior_dot_ball_pct",
    "prior_death_sr",
    "prior_death_economy",
    "recent_weighted_impact",
    "prior_consistency",
    "role_batter",
    "role_bowler",
    "role_allrounder",
]

FEATURE_LABELS = {
    "prior_seasons_count": "IPL Seasons Experience",
    "prior_matches_avg": "Matches / Season Workload",
    "prior_runs_per_match": "Runs per Match",
    "prior_strike_rate": "Batting Strike Rate",
    "prior_batting_avg": "Batting Average",
    "prior_boundary_pct": "Boundary Percentage",
    "prior_wickets_per_match": "Wickets per Match",
    "prior_economy": "Bowling Economy",
    "prior_dot_ball_pct": "Dot-Ball Pressure %",
    "prior_death_sr": "Death-Over Strike Rate",
    "prior_death_economy": "Death-Over Economy",
    "recent_weighted_impact": "Recent Form Momentum",
    "prior_consistency": "Season-to-Season Consistency",
    "role_batter": "Specialist Batter Profile",
    "role_bowler": "Specialist Bowler Profile",
    "role_allrounder": "All-Rounder Balance",
}


def build_temporal_training_dataset(
    player_season_df: pd.DataFrame,
    player_career_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
    """
    Constructs strictly leakage-free temporal supervised samples.
    For each (player_id, target_season), all input features are computed solely from
    seasons strictly prior to target_season (< target_season).
    Returns (X, y, seasons).
    """
    role_map = dict(zip(player_career_df["player_id"], player_career_df["role"]))
    df = player_season_df.copy()
    df["season_int"] = pd.to_numeric(df["season"], errors="coerce")
    df = df.dropna(subset=["season_int"]).sort_values(["player_id", "season_int"])

    rows = []
    targets = []
    target_seasons = []

    for pid, grp in df.groupby("player_id"):
        grp = grp.sort_values("season_int")
        if len(grp) < 2:
            continue

        role = role_map.get(pid, "Batter")
        for idx in range(1, len(grp)):
            hist = grp.iloc[:idx]
            curr = grp.iloc[idx]
            if int(curr["matches"]) < 2:
                continue

            total_matches = max(1, int(hist["matches"].sum()))
            total_runs = float(hist["runs"].sum())
            total_bf = float(hist["balls_faced"].sum())
            total_fours_sixes = float(hist["fours"].sum() + hist["sixes"].sum())
            total_dismissals = float(hist["dismissals"].sum())
            total_wkts = float(hist["wickets"].sum())
            total_bb = float(hist["balls_bowled"].sum())
            total_rc = float(hist["runs_conceded"].sum())
            total_dots = float(hist["dots_bowled"].sum())

            sr = (total_runs / total_bf * 100.0) if total_bf > 0 else 0.0
            bat_avg = (total_runs / total_dismissals) if total_dismissals > 0 else total_runs
            boundary_pct = (total_fours_sixes / total_bf * 100.0) if total_bf > 0 else 0.0
            econ = (total_rc / total_bb * 6.0) if total_bb > 0 else 9.0
            dot_pct = (total_dots / total_bb * 100.0) if total_bb > 0 else 0.0

            recent_hist = hist.tail(3)
            weights = np.arange(1, len(recent_hist) + 1, dtype=float)
            recent_weighted_impact = float(np.average(recent_hist["impact_score"].values, weights=weights))
            consistency = float(np.clip(100.0 - float(hist["impact_score"].std(ddof=0)) * 1.8, 25.0, 96.0)) if len(hist) > 1 else 65.0

            death_bf = float(hist["death_bat_balls"].sum())
            death_runs = float(hist["death_runs"].sum())
            death_sr = (death_runs / death_bf * 100.0) if death_bf > 5 else sr

            death_bb = float(hist["death_bowl_balls"].sum())
            death_rc = float(hist["death_runs_conc"].sum())
            death_econ = (death_rc / death_bb * 6.0) if death_bb > 6 else econ

            rows.append(
                {
                    "prior_seasons_count": len(hist),
                    "prior_matches_avg": float(hist["matches"].mean()),
                    "prior_runs_per_match": total_runs / total_matches,
                    "prior_strike_rate": sr,
                    "prior_batting_avg": min(bat_avg, 85.0),
                    "prior_boundary_pct": boundary_pct,
                    "prior_wickets_per_match": total_wkts / total_matches,
                    "prior_economy": econ,
                    "prior_dot_ball_pct": dot_pct,
                    "prior_death_sr": death_sr,
                    "prior_death_economy": death_econ,
                    "recent_weighted_impact": recent_weighted_impact,
                    "prior_consistency": consistency,
                    "role_batter": 1.0 if role == "Batter" else 0.0,
                    "role_bowler": 1.0 if role == "Bowler" else 0.0,
                    "role_allrounder": 1.0 if role == "All-Rounder" else 0.0,
                }
            )
            targets.append(float(curr["impact_score"]))
            target_seasons.append(int(curr["season_int"]))

    X = pd.DataFrame(rows, columns=FEATURE_COLUMNS).fillna(0.0)
    y = pd.Series(targets, name="target_impact_score")
    seasons = pd.Series(target_seasons, name="target_season")
    return X, y, seasons


def extract_player_inference_features(
    player_career_row: pd.Series,
    player_seasons_df: pd.DataFrame,
) -> pd.DataFrame:
    """Extracts the exact inference feature vector for a single player from their verified history."""
    if player_seasons_df is None or player_seasons_df.empty:
        hist = pd.DataFrame()
    elif "season" in player_seasons_df.columns:
        hist = player_seasons_df.sort_values("season")
    else:
        hist = player_seasons_df.copy()
    matches = max(1, int(player_career_row["matches"] or 0))
    runs = float(player_career_row["runs"] or 0.0)
    wkts = float(player_career_row["wickets"] or 0.0)
    role = str(player_career_row["role"] or "All-Rounder")

    death_bf = (
        float(hist["death_bat_balls"].sum())
        if not hist.empty and "death_bat_balls" in hist.columns
        else 0.0
    )
    death_runs = (
        float(hist["death_runs"].sum())
        if not hist.empty and "death_runs" in hist.columns
        else 0.0
    )
    death_sr = (death_runs / death_bf * 100.0) if death_bf > 5 else float(player_career_row["strike_rate"] or 0.0)

    death_bb = (
        float(hist["death_bowl_balls"].sum())
        if not hist.empty and "death_bowl_balls" in hist.columns
        else 0.0
    )
    death_rc = (
        float(hist["death_runs_conc"].sum())
        if not hist.empty and "death_runs_conc" in hist.columns
        else 0.0
    )
    econ = float(player_career_row["economy"] or 0.0) if float(player_career_row["balls_bowled"] or 0.0) > 0 else 9.0
    death_econ = (death_rc / death_bb * 6.0) if death_bb > 6 else econ

    prior_matches_avg = (
        float(hist["matches"].mean())
        if not hist.empty and "matches" in hist.columns
        else float(matches)
    )

    row = {
        "prior_seasons_count": max(1, len(hist)),
        "prior_matches_avg": prior_matches_avg,
        "prior_runs_per_match": runs / matches,
        "prior_strike_rate": float(player_career_row["strike_rate"]),
        "prior_batting_avg": min(float(player_career_row["batting_average"]), 85.0),
        "prior_boundary_pct": float(player_career_row["boundary_pct"]),
        "prior_wickets_per_match": wkts / matches,
        "prior_economy": econ,
        "prior_dot_ball_pct": float(player_career_row["dot_ball_pct"]),
        "prior_death_sr": death_sr,
        "prior_death_economy": death_econ,
        "recent_weighted_impact": float(player_career_row["recent_form_score"]),
        "prior_consistency": float(player_career_row["consistency_score"]),
        "role_batter": 1.0 if role == "Batter" else 0.0,
        "role_bowler": 1.0 if role == "Bowler" else 0.0,
        "role_allrounder": 1.0 if role == "All-Rounder" else 0.0,
    }
    return pd.DataFrame([row], columns=FEATURE_COLUMNS).fillna(0.0)
