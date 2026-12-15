from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler

from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES

FRANCHISE_HOME_PROFILES: Dict[str, Dict[str, Any]] = {
    "CSK": {"venue": "MA Chidambaram Stadium, Chennai", "bias": "spin_friendly", "tendency": "Spin & Grip Control"},
    "MI": {"venue": "Wankhede Stadium, Mumbai", "bias": "batting_friendly", "tendency": "High-Pace Boundary Track"},
    "RCB": {"venue": "M Chinnaswamy Stadium, Bengaluru", "bias": "batting_friendly", "tendency": "High-Scoring Short Boundaries"},
    "KKR": {"venue": "Eden Gardens, Kolkata", "bias": "balanced", "tendency": "Balanced Bounce & Turn"},
    "SRH": {"venue": "Rajiv Gandhi Intl Stadium, Hyderabad", "bias": "batting_friendly", "tendency": "True Pace Batting Surface"},
    "RR": {"venue": "Sawai Mansingh Stadium, Jaipur", "bias": "balanced", "tendency": "Large Outfield & Tactical Spin"},
    "DC": {"venue": "Arun Jaitley Stadium, Delhi", "bias": "batting_friendly", "tendency": "Fast Scoring & Varied Pace"},
    "PBKS": {"venue": "Maharaja Yadavindra Singh Stadium, Mullanpur", "bias": "pace_bounce", "tendency": "Carry & Seam Movement"},
    "GT": {"venue": "Narendra Modi Stadium, Ahmedabad", "bias": "pace_bounce", "tendency": "True Bounce & Large Dimensions"},
    "LSG": {"venue": "BRSABV Ekana Cricket Stadium, Lucknow", "bias": "spin_friendly", "tendency": "Two-Paced Spin Assist"},
}

IDEAL_ROLE_SHARES = {
    "Batter": 0.36,
    "Bowler": 0.36,
    "All-Rounder": 0.28,
}


def compute_franchise_squad_metrics(squad_df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Computes verified role counts, balance index, and primary squad gap per franchise."""
    metrics: Dict[str, Dict[str, Any]] = {}
    for code, name in ACTIVE_FRANCHISES.items():
        sub = squad_df[squad_df["team_code"] == code] if not squad_df.empty else pd.DataFrame()
        role_counts = {
            "Batter": int((sub["role"] == "Batter").sum()) if not sub.empty else 0,
            "Bowler": int((sub["role"] == "Bowler").sum()) if not sub.empty else 0,
            "All-Rounder": int((sub["role"] == "All-Rounder").sum()) if not sub.empty else 0,
        }
        total = max(1, sum(role_counts.values()))
        shares = {k: v / total for k, v in role_counts.items()}

        # Deficit compared to ideal T20 squad ratio
        deficits = {k: IDEAL_ROLE_SHARES[k] - shares[k] for k in IDEAL_ROLE_SHARES}
        top_need_role = max(deficits, key=lambda k: deficits[k])
        deviation = sum(abs(v) for v in deficits.values())
        balance_index = float(np.clip(95.0 - deviation * 110.0, 42.0, 96.0))

        snapshot_season = str(sub["season"].max()) if not sub.empty else "2024"
        snapshot_ts = str(sub["snapshot_timestamp"].max()) if not sub.empty else ""
        source_attr = str(sub["source_attribution"].iloc[0]) if not sub.empty else "Cricsheet IPL Dataset"

        home = FRANCHISE_HOME_PROFILES[code]
        metrics[code] = {
            "code": code,
            "name": name,
            "home_venue": home["venue"],
            "venue_bias": home["bias"],
            "venue_tendency": home["tendency"],
            "squad_size": int(len(sub)),
            "role_counts": role_counts,
            "role_shares": shares,
            "role_deficits": deficits,
            "top_need_role": top_need_role,
            "balance_index": round(balance_index, 1),
            "snapshot_season": snapshot_season,
            "snapshot_timestamp": snapshot_ts,
            "source_attribution": source_attr,
        }
    return metrics


def compute_venue_compatibility(
    player_row: pd.Series,
    effective_role: str,
    franchise_bias: str,
    selected_venue_profile: str,
) -> float:
    sr = float(player_row.get("strike_rate", 120.0))
    b_pct = float(player_row.get("boundary_pct", 14.0))
    econ = float(player_row.get("economy", 8.0))
    dot_pct = float(player_row.get("dot_ball_pct", 32.0))
    balls_bowled = float(player_row.get("balls_bowled", 0))

    bias = selected_venue_profile if selected_venue_profile != "balanced" else franchise_bias

    if bias == "batting_friendly":
        bat_fit = np.clip((sr - 110.0) / 50.0 * 32.0 + (b_pct / 20.0) * 28.0 + 38.0, 40.0, 96.0)
        bowl_fit = np.clip((9.4 - econ) / 2.8 * 35.0 + 55.0, 40.0, 95.0) if balls_bowled > 30 else 65.0
    elif bias == "spin_friendly":
        bat_fit = np.clip((float(player_row.get("batting_average", 24.0)) / 36.0) * 35.0 + (sr / 145.0) * 22.0 + 38.0, 42.0, 95.0)
        bowl_fit = np.clip((8.8 - econ) / 2.6 * 32.0 + (dot_pct / 42.0) * 26.0 + 38.0, 42.0, 97.0) if balls_bowled > 30 else 64.0
    elif bias == "pace_bounce":
        bat_fit = np.clip((sr / 150.0) * 30.0 + (float(player_row.get("consistency_score", 60.0)) / 100.0) * 30.0 + 36.0, 44.0, 95.0)
        bowl_fit = np.clip((dot_pct / 40.0) * 30.0 + (9.0 - econ) / 2.5 * 28.0 + 38.0, 42.0, 96.0) if balls_bowled > 30 else 64.0
    else:
        bat_fit = np.clip((sr / 150.0) * 28.0 + (b_pct / 22.0) * 24.0 + 42.0, 45.0, 94.0)
        bowl_fit = np.clip((9.0 - econ) / 2.5 * 28.0 + (dot_pct / 40.0) * 24.0 + 42.0, 45.0, 94.0) if balls_bowled > 30 else 65.0

    if effective_role == "Bowler":
        score = 0.80 * bowl_fit + 0.20 * bat_fit
    elif effective_role == "All-Rounder":
        score = 0.52 * bat_fit + 0.48 * bowl_fit
    else:
        score = 0.85 * bat_fit + 0.15 * bowl_fit
    return float(np.clip(score, 38.0, 97.0))


def find_similar_players(
    target_player_id: str,
    career_df: pd.DataFrame,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Finds statistically similar IPL players using standardized cosine similarity."""
    if career_df.empty or target_player_id not in set(career_df["player_id"]):
        return []

    cols = [
        "strike_rate",
        "batting_average",
        "boundary_pct",
        "economy",
        "dot_ball_pct",
        "recent_form_score",
        "impact_score",
    ]
    sub = career_df[career_df["matches"] >= 5].copy()
    if target_player_id not in set(sub["player_id"]):
        sub = career_df.copy()

    scaler = StandardScaler()
    mat = scaler.fit_transform(sub[cols].fillna(0.0).values)
    idx_list = sub.index[sub["player_id"] == target_player_id].tolist()
    if not idx_list:
        return []
    pos = list(sub.index).index(idx_list[0])
    sims = cosine_similarity(mat[pos : pos + 1], mat)[0]

    sub = sub.copy()
    sub["similarity"] = sims
    sub = sub[sub["player_id"] != target_player_id].sort_values("similarity", ascending=False).head(top_k)

    return [
        {
            "player_id": row["player_id"],
            "name": row["name"],
            "role": row["role"],
            "current_team": row["current_team"],
            "similarity": round(float(np.clip(row["similarity"], 0.0, 0.99)), 3),
            "impact_score": float(row["impact_score"]),
        }
        for _, row in sub.iterrows()
    ]
