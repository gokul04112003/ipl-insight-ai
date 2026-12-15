from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.data_ingestion.fetch_cricket_data import fetch_external_cricket_squads
from app.database.connection import get_db
from app.database.repositories import IPLRepository
from app.services.trade_service import TradeService

router = APIRouter(prefix="/trades", tags=["Trades & Transfers"])


class CreateTradeRequest(BaseModel):
    player_id: str = Field(..., min_length=1)
    new_team: str = Field(..., min_length=2, max_length=16)
    transaction_type: str = Field(default="Trade")
    transaction_date: Optional[str] = Field(default=None)
    transaction_status: str = Field(default="confirmed")
    source: str = Field(default="Admin Correction", min_length=2)
    notes: Optional[str] = Field(default=None)
    auction_available: Optional[int] = Field(default=None, ge=0, le=1)


class CorrectTradeRequest(BaseModel):
    new_team: Optional[str] = Field(default=None)
    transaction_status: Optional[str] = Field(default=None)
    source: Optional[str] = Field(default=None)
    notes: Optional[str] = Field(default=None)
    auction_available: Optional[int] = Field(default=None, ge=0, le=1)


@router.get("")
def list_trades(
    player_id: Optional[str] = Query(default=None),
    team: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=250),
    db: Session = Depends(get_db),
):
    repo = IPLRepository(db)
    logs = repo.list_sync_logs(limit=1)
    items = TradeService(db).list_transactions(
        player_id=player_id, team=team, status_filter=status, limit=limit
    )
    return {
        "total": len(items),
        "last_sync_at": logs[0].timestamp if logs else None,
        "transactions": items,
    }


@router.post("")
def create_trade(payload: CreateTradeRequest, db: Session = Depends(get_db)):
    return TradeService(db).create_or_apply_trade(
        player_id=payload.player_id,
        new_team=payload.new_team,
        transaction_type=payload.transaction_type,
        transaction_date=payload.transaction_date,
        transaction_status=payload.transaction_status,
        source=payload.source,
        notes=payload.notes,
        auction_available=payload.auction_available,
    )


@router.patch("/{tx_id}/correct")
def correct_trade(tx_id: int, payload: CorrectTradeRequest, db: Session = Depends(get_db)):
    return TradeService(db).confirm_or_correct_trade(
        tx_id=tx_id,
        new_team=payload.new_team,
        transaction_status=payload.transaction_status,
        source=payload.source,
        notes=payload.notes,
        auction_available=payload.auction_available,
    )


@router.post("/sync")
async def sync_trades(db: Session = Depends(get_db)):
    external = await fetch_external_cricket_squads()
    res = TradeService(db).sync_verified_season_transfers()
    IPLRepository(db).record_sync_log(
        source="Trade & Transfer Verification Sync",
        status="success",
        records=res["detected_transfers"],
        duplicates_resolved=0,
        details=f"Verified {res['detected_transfers']} season transfers; external API configured={external is not None}.",
    )
    return {
        "status": "success",
        "detected_transfers": res["detected_transfers"],
        "external_api_active": external is not None,
        "synced_at": res["timestamp"],
    }
