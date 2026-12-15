from pathlib import Path
from typing import Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from app.core.config import ML_ENGINE_DIR
from ml_engine.preprocessing.feature_engineering import FEATURE_COLUMNS

TRAINED_MODELS_DIR = ML_ENGINE_DIR / "trained_models"
RF_MODEL_PATH = TRAINED_MODELS_DIR / "rf_performance_model.joblib"
XGB_MODEL_PATH = TRAINED_MODELS_DIR / "xgb_performance_model.joblib"


def train_performance_models(
    X_train: pd.DataFrame,
    y_train: pd.Series,
) -> Tuple[RandomForestRegressor, XGBRegressor]:
    """Trains Random Forest and XGBoost performance predictors on temporal training data."""
    TRAINED_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    rf = RandomForestRegressor(
        n_estimators=260,
        max_depth=10,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1,
    )
    rf.fit(X_train[FEATURE_COLUMNS], y_train)

    xgb = XGBRegressor(
        n_estimators=260,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_lambda=1.5,
        random_state=42,
        n_jobs=4,
    )
    xgb.fit(X_train[FEATURE_COLUMNS], y_train)

    joblib.dump(rf, RF_MODEL_PATH)
    joblib.dump(xgb, XGB_MODEL_PATH)
    return rf, xgb


def load_performance_models() -> Tuple[RandomForestRegressor, XGBRegressor]:
    if not RF_MODEL_PATH.exists() or not XGB_MODEL_PATH.exists():
        raise FileNotFoundError("Trained performance models not found. Run ml_engine/train.py first.")
    rf = joblib.load(RF_MODEL_PATH)
    xgb = joblib.load(XGB_MODEL_PATH)
    return rf, xgb


def predict_player_performance(
    features_df: pd.DataFrame,
    rf_model: RandomForestRegressor,
    xgb_model: XGBRegressor,
    residual_std: float = 8.5,
) -> Dict[str, float]:
    """Predicts expected performance index + interval using RF & XGBoost ensemble."""
    X = features_df[FEATURE_COLUMNS]
    xgb_pred = float(xgb_model.predict(X)[0])
    rf_pred = float(rf_model.predict(X)[0])

    # Tree-level spread across Random Forest estimators for calibrated interval estimation
    tree_preds = np.array([tree.predict(X.values)[0] for tree in rf_model.estimators_])
    tree_std = float(np.std(tree_preds))
    spread = max(4.5, 0.55 * tree_std + 0.45 * residual_std)

    ensemble = float(np.clip(0.58 * xgb_pred + 0.42 * rf_pred, 8.0, 99.0))
    low = float(np.clip(ensemble - spread, 5.0, ensemble - 1.0))
    high = float(np.clip(ensemble + spread, ensemble + 1.0, 99.5))

    disagreement = abs(xgb_pred - rf_pred)
    confidence = float(np.clip(0.92 - (disagreement / 45.0) - (tree_std / 80.0), 0.55, 0.95))

    return {
        "predicted_performance_score": round(ensemble, 2),
        "xgb_prediction": round(xgb_pred, 2),
        "rf_prediction": round(rf_pred, 2),
        "expected_low": round(low, 1),
        "expected_high": round(high, 1),
        "confidence": round(confidence, 3),
    }
