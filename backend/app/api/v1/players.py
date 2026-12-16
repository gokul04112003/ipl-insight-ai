from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import require_admin_user
from app.database.connection import get_db
from app.models.db_models import UserModel
from app.schemas.api_schemas import PlayerListResponse
from app.services.player_service import PlayerService
from app.services.ranking_service import PlayerRankingService
from app.services.trade_service import TradeService

router = APIRouter(prefix="/players", tags=["Players"])


class AdminCreatePlayerRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    role: str = Field(default="All-Rounder")
    nationality: str = Field(default="India", min_length=2, max_length=40)
    current_team: str = Field(default="FREE_AGENT", min_length=2, max_length=16)
    base_price_cr: float = Field(default=0.5, ge=0.1, le=25.0)
    source: str = Field(default="Admin Player Directory", min_length=2)
    notes: Optional[str] = Field(default=None)


class AdminUpdatePlayerRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    role: Optional[str] = Field(default=None)
    nationality: Optional[str] = Field(default=None, min_length=2, max_length=40)
    age: Optional[int] = Field(default=None, ge=14, le=60)
    base_price_cr: Optional[float] = Field(default=None, ge=0.1, le=25.0)
    auction_available: Optional[int] = Field(default=None, ge=0, le=1)
    current_team: Optional[str] = Field(default=None, max_length=16)


@router.get("/rankings")
def get_player_rankings(
    role: Optional[str] = Query(default=None),
    nationality_group: Optional[str] = Query(default=None),
    capped_status: Optional[str] = Query(default=None),
    min_matches: int = Query(default=5, ge=0, le=500),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return PlayerRankingService(db).get_rankings(
        role=role,
        nationality_group=nationality_group,
        capped_status=capped_status,
        min_matches=min_matches,
        limit=limit,
    )


@router.get("/categories")
def get_player_categories_summary(db: Session = Depends(get_db)):
    return PlayerRankingService(db).get_category_summary()


@router.get("", response_model=PlayerListResponse)
def list_players(
    search: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    team: Optional[str] = Query(default=None),
    sort_by: str = Query(default="impact_score"),
    limit: int = Query(default=24, ge=1, le=2500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    return PlayerService(db).list_players(
        search=search, role=role, team=team, sort_by=sort_by, limit=limit, offset=offset
    )


@router.get("/compare")
def compare_players(
    player_a: str = Query(..., min_length=1),
    player_b: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    return PlayerService(db).compare_players(player_a, player_b)


@router.get("/{player_id}")
def get_player(player_id: str, db: Session = Depends(get_db)):
    return PlayerService(db).get_player_profile(player_id)


@router.post("")
def create_player_admin(
    payload: AdminCreatePlayerRequest,
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    dest = (payload.current_team or "FREE_AGENT").upper().strip()
    return TradeService(db).register_player(
        name=payload.name,
        role=payload.role,
        nationality=payload.nationality,
        team_code=dest,
        transaction_type="Release" if dest == "FREE_AGENT" else "Retained",
        base_price_cr=payload.base_price_cr,
        source=payload.source,
        notes=payload.notes,
    )


@router.patch("/{player_id}")
def update_player_admin(
    player_id: str,
    payload: AdminUpdatePlayerRequest,
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    return TradeService(db).update_player(
        player_id=player_id,
        name=payload.name,
        full_name=payload.full_name,
        role=payload.role,
        nationality=payload.nationality,
        age=payload.age,
        base_price_cr=payload.base_price_cr,
        auction_available=payload.auction_available,
        current_team=payload.current_team,
    )


@router.delete("/{player_id}")
def delete_player_admin(
    player_id: str,
    _admin: Optional[UserModel] = Depends(require_admin_user),
    db: Session = Depends(get_db),
):
    return TradeService(db).delete_player(player_id)
