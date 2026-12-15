from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.services.team_service import TeamService

router = APIRouter(prefix="/teams", tags=["Teams"])


@router.get("")
def list_teams(db: Session = Depends(get_db)):
    return TeamService(db).list_teams()


@router.get("/{team_code}")
def get_team_detail(team_code: str, db: Session = Depends(get_db)):
    return TeamService(db).get_team_detail(team_code)
