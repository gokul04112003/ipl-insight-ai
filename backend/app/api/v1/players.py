from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.api_schemas import PlayerListResponse
from app.services.player_service import PlayerService
from app.services.ranking_service import PlayerRankingService

router = APIRouter(prefix="/players", tags=["Players"])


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
    limit: int = Query(default=24, ge=1, le=1000),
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
