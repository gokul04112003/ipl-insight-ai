from typing import Any, Dict, List

import numpy as np
import pandas as pd
import shap

from ml_engine.preprocessing.feature_engineering import FEATURE_COLUMNS, FEATURE_LABELS


def _format_feature_value(feat: str, val: float) -> str:
    if feat in {"prior_strike_rate", "prior_death_sr", "prior_batting_avg", "recent_weighted_impact", "prior_consistency"}:
        return f"{val:.1f}"
    if feat in {"prior_boundary_pct", "prior_dot_ball_pct"}:
        return f"{val:.1f}%"
    if feat in {"prior_economy", "prior_death_economy"}:
        return f"{val:.2f}"
    if feat in {"prior_runs_per_match", "prior_wickets_per_match", "prior_matches_avg"}:
        return f"{val:.2f}"
    if feat == "prior_seasons_count":
        return f"{int(round(val))} seasons"
    return f"{int(round(val))}"


def compute_shap_contributions(
    xgb_model: Any,
    features_df: pd.DataFrame,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """
    Computes exact TreeSHAP feature contributions for a player prediction using the
    trained XGBoost model.
    """
    X = features_df[FEATURE_COLUMNS]
    explainer = shap.TreeExplainer(xgb_model)
    shap_values = explainer.shap_values(X)
    row_shap = np.asarray(shap_values)[0]

    contributions = []
    for idx, feat in enumerate(FEATURE_COLUMNS):
        if feat.startswith("role_"):
            continue
        val = float(X[feat].iloc[0])
        impact = float(row_shap[idx])
        contributions.append(
            {
                "feature": feat,
                "label": FEATURE_LABELS.get(feat, feat),
                "value": round(val, 3),
                "value_display": _format_feature_value(feat, val),
                "impact": round(impact, 4),
            }
        )

    contributions.sort(key=lambda x: abs(x["impact"]), reverse=True)
    return contributions[:top_k]
