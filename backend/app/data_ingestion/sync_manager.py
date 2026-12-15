from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import ML_ENGINE_DIR
from app.data_ingestion.fetch_cricket_data import CricketDataAdapter
from app.data_ingestion.fetch_ipl_data import download_cricsheet_zip, parse_cricsheet_archive
from app.data_ingestion.fetch_player_metadata import enrich_player_metadata
from app.data_ingestion.fetch_squad_data import build_verified_squad_snapshots
from app.database.repositories import IPLRepository
from app.services.ranking_service import recompute_and_persist_rankings
from app.services.trade_service import TradeService
from app.utils.logger import get_logger
from ml_engine.models.performance_model import RF_MODEL_PATH, XGB_MODEL_PATH
from ml_engine.preprocessing.clean_data import PROCESSED_DIR, clean_and_aggregate_ipl_data
from ml_engine.train import run_training_pipeline

logger = get_logger(__name__)


def _compute_base_price_cr(impact_score: float, matches: int) -> float:
    if impact_score >= 62 and matches >= 15:
        return 2.0
    if impact_score >= 52 and matches >= 10:
        return 1.5
    if impact_score >= 42:
        return 1.0
    if impact_score >= 30:
        return 0.75
    return 0.5


def sync_dataset_to_database(
    db: Session,
    download_latest: bool = False,
    retrain_if_needed: bool = True,
) -> Dict[str, Any]:
    """
    Synchronizes verified Cricsheet IPL statistics, player metadata, squad snapshots,
    and confirmed player trade transactions into the database.
    """
    repo = IPLRepository(db)
    career_csv = PROCESSED_DIR / "player_career_stats.csv"
    season_csv = PROCESSED_DIR / "player_season_stats.csv"

    duplicates_resolved = 0
    source_label = "Cricsheet IPL Male CSV2 (cricsheet.org)"
    roster_df = None

    if download_latest or not (career_csv.exists() and season_csv.exists()):
        zip_path = download_cricsheet_zip(force=download_latest)
        raw_df, roster_df, meta = parse_cricsheet_archive(zip_path)
        duplicates_resolved = meta.get("duplicates_resolved", 0)
        cleaned = clean_and_aggregate_ipl_data(raw_df, roster_df)
        career_df = cleaned["player_career_stats"]
        season_df = cleaned["player_season_stats"]
    else:
        career_df = pd.read_csv(career_csv)
        season_df = pd.read_csv(season_csv)
        raw_zip = ML_ENGINE_DIR / "data" / "raw" / "ipl_male_csv2.zip"
        if raw_zip.exists():
            try:
                _, roster_df, meta = parse_cricsheet_archive(raw_zip)
                duplicates_resolved = meta.get("duplicates_resolved", 0)
            except Exception as exc:
                logger.warning("Could not extract roster metadata from cached zip: %s", exc)

    # Enrich verified full names, nationalities, overseas flags, ages, and photo URLs
    adapter = CricketDataAdapter()
    ext_avail = adapter.fetch_external_player_availability()
    meta_df = enrich_player_metadata(career_df, force=download_latest)
    if not meta_df.empty:
        meta_cols = [c for c in ["player_id", "full_name", "nationality", "is_overseas", "age", "image_url"] if c in meta_df.columns]
        career_df = career_df.merge(meta_df[meta_cols], on="player_id", how="left")
    else:
        career_df["full_name"] = career_df["name"]
        career_df["nationality"] = "India"
        career_df["is_overseas"] = 0
        career_df["age"] = np.nan
        career_df["image_url"] = None

    if "image_url" not in career_df.columns:
        career_df["image_url"] = None

    # Validate duplicate player IDs and fill optional external availability safely
    career_df = career_df.drop_duplicates(subset=["player_id"], keep="first").reset_index(drop=True)
    if ext_avail:
        for idx, r in career_df.iterrows():
            ext_entry = ext_avail.get(str(r.get("full_name") or r["name"]).strip().lower())
            if ext_entry and ext_entry.get("country") and not str(r.get("nationality") or "").strip():
                career_df.at[idx, "nationality"] = ext_entry["country"]

    career_df["base_price_cr"] = [
        _compute_base_price_cr(float(r["impact_score"]), int(r["matches"]))
        for _, r in career_df.iterrows()
    ]
    career_df["auction_available"] = 1

    squad_snapshots = build_verified_squad_snapshots(season_df, career_df, roster_df=roster_df)
    repo.upsert_players_and_seasons(
        career_df=career_df,
        season_df=season_df,
        squad_snapshots=squad_snapshots,
        source_attribution=source_label,
    )

    # Detect verified season transfers and re-apply confirmed manual/API trades
    trade_svc = TradeService(db)
    transfer_info = trade_svc.sync_verified_season_transfers()
    reapplied = trade_svc.reapply_confirmed_transactions()

    if retrain_if_needed and (not RF_MODEL_PATH.exists() or not XGB_MODEL_PATH.exists() or download_latest):
        run_training_pipeline(force_download=False)

    rank_summary = recompute_and_persist_rankings(db, source_attribution=source_label)

    repo.record_sync_log(
        source=source_label,
        status="success",
        records=int(len(career_df)),
        duplicates_resolved=int(duplicates_resolved),
        details=(
            f"Indexed {len(career_df)} players, {len(squad_snapshots)} squad entries, "
            f"{rank_summary['ranked_players']} AI rankings, "
            f"{transfer_info['detected_transfers']} verified season transfers, {reapplied} confirmed trades re-applied."
        ),
    )
    return {
        "status": "success",
        "players_indexed": int(len(career_df)),
        "ranked_players": int(rank_summary["ranked_players"]),
        "squad_entries": int(len(squad_snapshots)),
        "duplicates_resolved": int(duplicates_resolved),
        "detected_transfers": transfer_info["detected_transfers"],
        "reapplied_trades": reapplied,
        "provider": adapter.get_provider_info(),
        "message": f"Synchronized {len(career_df)} verified IPL players from Cricsheet & computed AI rankings.",
    }
