import sys
from pathlib import Path

# Ensure backend/ and project root are on sys.path when run standalone
ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.data_ingestion.fetch_ipl_data import download_cricsheet_zip, parse_cricsheet_archive
from app.utils.logger import get_logger
from ml_engine.models.model_evaluation import evaluate_temporal_models
from ml_engine.models.performance_model import train_performance_models
from ml_engine.models.suitability_model import train_suitability_model
from ml_engine.preprocessing.clean_data import clean_and_aggregate_ipl_data
from ml_engine.preprocessing.feature_engineering import build_temporal_training_dataset

logger = get_logger("ml_engine.train")


def run_training_pipeline(force_download: bool = False) -> dict:
    """Executes Cricsheet ingestion -> cleaning -> leakage-free temporal training -> evaluation."""
    zip_path = download_cricsheet_zip(force=force_download)
    raw_df, roster_df, meta = parse_cricsheet_archive(zip_path)
    logger.info("Parsed %s clean deliveries across %s matches.", meta["clean_deliveries"], meta["matches_count"])

    cleaned = clean_and_aggregate_ipl_data(raw_df, roster_df)
    ps_df = cleaned["player_season_stats"]
    career_df = cleaned["player_career_stats"]

    X, y, seasons = build_temporal_training_dataset(ps_df, career_df)
    max_season = int(seasons.max())
    # Temporal season holdout: train strictly on prior seasons, validate on latest season
    train_mask = seasons < max_season
    if train_mask.sum() < 40 or (~train_mask).sum() < 15:
        split_idx = int(len(X) * 0.8)
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
        split_label = "80/20 Temporal Split"
    else:
        X_train, X_test = X[train_mask], X[~train_mask]
        y_train, y_test = y[train_mask], y[~train_mask]
        split_label = f"Train <= {max_season - 1} / Test {max_season}"

    logger.info("Training RF + XGBoost (%d train rows, %d test rows, %s)...", len(X_train), len(X_test), split_label)
    rf_model, xgb_model = train_performance_models(X_train, y_train)
    suit_metrics = train_suitability_model(ps_df, career_df)
    metrics = evaluate_temporal_models(
        rf_model,
        xgb_model,
        X_test,
        y_test,
        test_seasons_label=split_label,
        suitability_metrics=suit_metrics,
    )
    logger.info("Training complete. Metrics: %s", metrics)
    return {"ingestion_meta": meta, "model_metrics": metrics}


if __name__ == "__main__":
    run_training_pipeline(force_download=False)
