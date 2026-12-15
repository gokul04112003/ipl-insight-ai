import json
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from app.core.config import ML_ENGINE_DIR
from ml_engine.preprocessing.feature_engineering import FEATURE_COLUMNS

METRICS_PATH = ML_ENGINE_DIR / "trained_models" / "model_metrics.json"


def evaluate_temporal_models(
    rf_model,
    xgb_model,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    test_seasons_label: str,
    suitability_metrics: Dict[str, float] | None = None,
) -> Dict[str, float | str]:
    """Evaluates RF, XGBoost, and weighted ensemble on held-out temporal test season(s)."""
    X = X_test[FEATURE_COLUMNS]
    rf_preds = rf_model.predict(X)
    xgb_preds = xgb_model.predict(X)
    ens_preds = 0.58 * xgb_preds + 0.42 * rf_preds

    residuals = y_test.values - ens_preds
    residual_std = float(np.std(residuals))

    metrics: Dict[str, float | str] = {
        "rf_r2": round(float(r2_score(y_test, rf_preds)), 4),
        "rf_mae": round(float(mean_absolute_error(y_test, rf_preds)), 3),
        "xgb_r2": round(float(r2_score(y_test, xgb_preds)), 4),
        "xgb_mae": round(float(mean_absolute_error(y_test, xgb_preds)), 3),
        "ensemble_r2": round(float(r2_score(y_test, ens_preds)), 4),
        "ensemble_mae": round(float(mean_absolute_error(y_test, ens_preds)), 3),
        "ensemble_rmse": round(float(np.sqrt(mean_squared_error(y_test, ens_preds))), 3),
        "residual_std": round(residual_std, 3),
        "test_samples": int(len(y_test)),
        "validation_split": test_seasons_label,
    }
    if suitability_metrics:
        metrics.update(suitability_metrics)

    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def load_model_metrics() -> Dict[str, float | str]:
    if not METRICS_PATH.exists():
        return {}
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
