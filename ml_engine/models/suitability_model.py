from typing import Dict

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score

from app.core.config import ML_ENGINE_DIR
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES

TRAINED_MODELS_DIR = ML_ENGINE_DIR / "trained_models"
SUITABILITY_MODEL_PATH = TRAINED_MODELS_DIR / "suitability_model.joblib"

SUITABILITY_FEATURES = [
    "player_impact",
    "role_need_score",
    "squad_balance_score",
    "recent_form_score",
    "venue_compatibility_score",
]


def train_suitability_model(
    player_season_df: pd.DataFrame,
    player_career_df: pd.DataFrame,
) -> Dict[str, float]:
    """
    Trains a Random Forest player-to-team suitability estimator on historical
    (player, franchise, season) observations using temporal team-role gaps.
    """
    TRAINED_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    role_map = dict(zip(player_career_df["player_id"], player_career_df["role"]))

    df = player_season_df.copy()
    df["season_int"] = pd.to_numeric(df["season"], errors="coerce")
    df = df.dropna(subset=["season_int"])
    df = df[df["team"].isin(ACTIVE_FRANCHISES.keys())].sort_values(["player_id", "season_int"])

    # Compute historical team role composition per (team, season)
    df["role"] = df["player_id"].map(role_map).fillna("Batter")
    team_role_counts = (
        df.groupby(["team", "season_int", "role"])["player_id"]
        .nunique()
        .unstack(fill_value=0)
    )

    samples = []
    targets = []
    sample_seasons = []

    for pid, grp in df.groupby("player_id"):
        grp = grp.sort_values("season_int")
        if len(grp) < 2:
            continue
        role = role_map.get(pid, "Batter")
        for idx in range(1, len(grp)):
            prev_row = grp.iloc[idx - 1]
            curr_row = grp.iloc[idx]
            team = str(curr_row["team"])
            prev_season = int(prev_row["season_int"])
            curr_season = int(curr_row["season_int"])

            prior_impact = float(prev_row["impact_score"])
            recent_form = float(grp.iloc[max(0, idx - 3):idx]["impact_score"].mean())

            if (team, prev_season) in team_role_counts.index:
                counts = team_role_counts.loc[(team, prev_season)]
                role_cnt = int(counts.get(role, 2))
                total_cnt = max(1, int(counts.sum()))
            else:
                role_cnt = 3
                total_cnt = 14

            ideal_share = {"Batter": 0.36, "Bowler": 0.36, "All-Rounder": 0.28}.get(role, 0.33)
            actual_share = role_cnt / total_cnt
            role_need = float(np.clip(72.0 + (ideal_share - actual_share) * 140.0, 35.0, 98.0))
            balance_score = float(np.clip(80.0 - abs(ideal_share - actual_share) * 90.0, 40.0, 96.0))
            venue_fit = float(np.clip(62.0 + (prior_impact - 50.0) * 0.45, 40.0, 95.0))

            # Observed suitability proxy: achieved impact weighted by role contribution
            observed_fit = float(
                np.clip(
                    0.46 * float(curr_row["impact_score"])
                    + 0.24 * role_need
                    + 0.16 * balance_score
                    + 0.14 * venue_fit,
                    20.0,
                    98.0,
                )
            )
            samples.append(
                {
                    "player_impact": prior_impact,
                    "role_need_score": role_need,
                    "squad_balance_score": balance_score,
                    "recent_form_score": recent_form,
                    "venue_compatibility_score": venue_fit,
                }
            )
            targets.append(observed_fit)
            sample_seasons.append(curr_season)

    X = pd.DataFrame(samples, columns=SUITABILITY_FEATURES)
    y = np.array(targets)
    s_arr = np.array(sample_seasons)

    max_season = int(s_arr.max())
    train_mask = s_arr < max_season
    if train_mask.sum() < 20 or (~train_mask).sum() < 5:
        split_idx = int(len(X) * 0.8)
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]
    else:
        X_train, X_test = X[train_mask], X[~train_mask]
        y_train, y_test = y[train_mask], y[~train_mask]

    model = RandomForestRegressor(
        n_estimators=180,
        max_depth=8,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)
    preds = model.predict(X_test)
    suitability_r2 = float(r2_score(y_test, preds))

    joblib.dump(model, SUITABILITY_MODEL_PATH)
    return {"suitability_r2": round(suitability_r2, 4)}


def load_suitability_model() -> RandomForestRegressor:
    if not SUITABILITY_MODEL_PATH.exists():
        raise FileNotFoundError("Suitability model not found. Run ml_engine/train.py first.")
    return joblib.load(SUITABILITY_MODEL_PATH)
