from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import require_admin_user
from app.data_ingestion.fetch_cricket_data import fetch_external_cricket_squads
from app.database.connection import get_db
from app.database.repositories import IPLRepository
from app.models.db_models import UserModel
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


class RegisterMissingPlayerRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    role: str = Field(default="All-Rounder")
    nationality: str = Field(default="India", min_length=2, max_length=40)
    team_code: str = Field(default="FREE_AGENT", min_length=2, max_length=16)
    previous_team: Optional[str] = Field(default=None, max_length=16)
    transaction_type: str = Field(default="Retained")
    base_price_cr: float = Field(default=0.5, ge=0.1, le=25.0)
    source: str = Field(default="Team Intelligence Registry", min_length=2)
    notes: Optional[str] = Field(default=None)


@router.get("")
def list_trades(
    player_id: Optional[str] = Query(default=None),
    team: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    tx_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    repo = IPLRepository(db)
    logs = repo.list_sync_logs(limit=1)
    items = TradeService(db).list_transactions(
        player_id=player_id, team=team, status_filter=status, tx_type=tx_type, limit=limit
    )
    return {
        "total": len(items),
        "last_sync_at": logs[0].timestamp if logs else None,
        "transactions": items,
    }


@router.post("")
def create_trade(
    payload: CreateTradeRequest,
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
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
def correct_trade(
    tx_id: int,
    payload: CorrectTradeRequest,
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    return TradeService(db).confirm_or_correct_trade(
        tx_id=tx_id,
        new_team=payload.new_team,
        transaction_status=payload.transaction_status,
        source=payload.source,
        notes=payload.notes,
        auction_available=payload.auction_available,
    )


@router.post("/players")
def register_missing_player(
    payload: RegisterMissingPlayerRequest,
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    return TradeService(db).register_player(
        name=payload.name,
        role=payload.role,
        nationality=payload.nationality,
        team_code=payload.team_code,
        previous_team=payload.previous_team,
        transaction_type=payload.transaction_type,
        base_price_cr=payload.base_price_cr,
        source=payload.source,
        notes=payload.notes,
    )


@router.post("/sync-current-ipl")
def sync_current_ipl_window(
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    from app.data_ingestion.ipl_2027_updates import apply_ipl_2027_updates

    res = apply_ipl_2027_updates(db)
    IPLRepository(db).record_sync_log(
        source="Official IPL 2027 Trade & Retention Window",
        status="success",
        records=res["trades_added"] + res["releases_added"] + res["players_added"],
        duplicates_resolved=0,
        details=(
            f"Registered {res['players_added']} missing players, "
            f"{res['trades_added']} trades, {res['releases_added']} releases."
        ),
    )
    return {"status": "success", **res}


@router.post("/sync")
async def sync_trades(
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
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
