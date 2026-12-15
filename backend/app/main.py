import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

# Ensure project root is importable for ml_engine
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.api.v1 import analytics, auction, auth, data_center, players, predictions, teams, trades
from app.auction.auction_manager import auction_ws_manager
from app.core.config import settings
from app.data_ingestion.fetch_cricket_data import scheduled_sync_manager
from app.data_ingestion.sync_manager import sync_dataset_to_database
from app.database.connection import engine, init_db, session_scope
from app.database.repositories import IPLRepository
from app.models.db_models import AiPlayerRankingModel, AuctionRoomModel
from app.services.ranking_service import recompute_and_persist_rankings
from app.utils.logger import get_logger

logger = get_logger("app.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with session_scope() as db:
        repo = IPLRepository(db)
        if repo.count_players() == 0:
            logger.info("Database empty on startup; syncing verified Cricsheet IPL dataset...")
            try:
                sync_dataset_to_database(db, download_latest=False, retrain_if_needed=True)
            except Exception as exc:
                logger.error("Startup dataset synchronization failed: %s", exc)
        elif db.query(AiPlayerRankingModel).count() == 0:
            try:
                recompute_and_persist_rankings(db)
            except Exception as exc:
                logger.warning("Startup AI ranking computation skipped: %s", exc)
        # Resume live auction room loops after server restart
        live_rooms = db.query(AuctionRoomModel.room_id).filter(AuctionRoomModel.status == "live").all()
        for (rid,) in live_rooms:
            auction_ws_manager.ensure_room_loop(rid)
    scheduled_sync_manager.start()
    yield
    scheduled_sync_manager.stop()


app = FastAPI(
    title=settings.APP_NAME,
    version="2.0.0",
    description="IPL player performance forecasting, live squad trade management, and multiplayer auction platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX.strip() or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled API error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


@app.get("/health", tags=["Health"])
def health_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "service": settings.APP_NAME, "database": "connected"}
    except Exception as exc:
        logger.error("Health check database probe failed: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"status": "error", "service": settings.APP_NAME, "database": "unavailable"},
        )


@app.websocket("/ws/auction/{room_id}")
async def ws_auction_room(
    websocket: WebSocket,
    room_id: str,
    token: Optional[str] = Query(default=None),
):
    await auction.auction_websocket_endpoint(websocket, room_id, token=token)


app.include_router(auth.router, prefix="/api/v1")
app.include_router(players.router, prefix="/api/v1")
app.include_router(teams.router, prefix="/api/v1")
app.include_router(predictions.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(auction.router, prefix="/api/v1")
app.include_router(data_center.router, prefix="/api/v1")
app.include_router(trades.router, prefix="/api/v1")
