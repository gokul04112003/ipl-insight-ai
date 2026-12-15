import pandas as pd
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.data_ingestion.fetch_cricket_data import CricketDataAdapter, scheduled_sync_manager
from app.data_ingestion.sync_manager import sync_dataset_to_database
from app.database.connection import get_db
from app.database.repositories import IPLRepository
from app.models.db_models import AiPlayerRankingModel
from app.schemas.api_schemas import DataSyncRequest
from app.services.neon_services import check_neon_services_status, ping_neon_function
from ml_engine.models.model_evaluation import load_model_metrics
from ml_engine.preprocessing.clean_data import PROCESSED_DIR

router = APIRouter(prefix="/data", tags=["Data Center"])


@router.get("/status")
def get_data_status(db: Session = Depends(get_db)):
    repo = IPLRepository(db)
    total_players = repo.count_players()
    logs = repo.list_sync_logs(limit=12)

    trends_csv = PROCESSED_DIR / "season_trends.csv"
    seasons_df = pd.read_csv(trends_csv) if trends_csv.exists() else pd.DataFrame()
    total_matches = int(seasons_df["matches"].sum()) if not seasons_df.empty else 0
    total_deliveries = int(seasons_df["legal_balls"].sum()) if not seasons_df.empty else 0
    available_seasons = (
        ["ALL"] + sorted([str(s) for s in seasons_df["season"].unique()], reverse=True)
        if not seasons_df.empty
        else ["ALL"]
    )

    latest_log = logs[0] if logs else None
    duplicates_resolved = sum(int(l.duplicates_resolved or 0) for l in logs[:1])

    return {
        "total_players": total_players,
        "total_matches": total_matches,
        "total_deliveries": total_deliveries,
        "available_seasons": available_seasons,
        "last_updated": latest_log.timestamp if latest_log else None,
        "source_attribution": latest_log.source if latest_log else "Cricsheet IPL Male CSV2",
        "duplicates_resolved": duplicates_resolved,
        "model_metrics": load_model_metrics(),
        "sync_logs": [
            {
                "source": l.source,
                "status": l.status,
                "records": l.records,
                "duplicates_resolved": l.duplicates_resolved,
                "details": l.details,
                "timestamp": l.timestamp,
            }
            for l in logs
        ],
    }


@router.get("/sync-status")
def get_sync_status(db: Session = Depends(get_db)):
    repo = IPLRepository(db)
    logs = repo.list_sync_logs(limit=8)
    latest = logs[0] if logs else None
    ranked_count = db.query(AiPlayerRankingModel).count()
    return {
        "status": latest.status if latest else "ready",
        "last_updated": latest.timestamp if latest else None,
        "source_attribution": latest.source if latest else "Cricsheet IPL Male CSV2",
        "total_players": repo.count_players(),
        "ranked_players": ranked_count,
        "provider": CricketDataAdapter().get_provider_info(),
        "scheduler": scheduled_sync_manager.status_snapshot(),
        "sync_logs": [
            {
                "source": l.source,
                "status": l.status,
                "records": l.records,
                "duplicates_resolved": l.duplicates_resolved,
                "details": l.details,
                "timestamp": l.timestamp,
            }
            for l in logs
        ],
    }


@router.post("/sync")
def trigger_data_sync(payload: DataSyncRequest, db: Session = Depends(get_db)):
    return sync_dataset_to_database(
        db=db,
        download_latest=payload.download_latest,
        retrain_if_needed=True,
    )


@router.get("/neon-services")
def get_neon_services_status():
    return check_neon_services_status()


@router.get("/neon-services/function-ping")
def ping_deployed_neon_function():
    return ping_neon_function("hello")
