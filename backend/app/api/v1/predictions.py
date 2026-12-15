from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.repositories import IPLRepository
from app.schemas.api_schemas import PredictionRequest, PredictionResponse
from app.services.neon_services import (
    generate_ai_gateway_scouting_brief,
    list_ai_gateway_models,
)
from app.services.prediction_service import PredictionService

router = APIRouter(prefix="/predictions", tags=["Predictions"])


@router.post("/predict", response_model=PredictionResponse)
def predict_player_fit(payload: PredictionRequest, db: Session = Depends(get_db)):
    return PredictionService(db).predict(
        player_id=payload.player_id,
        venue_profile=payload.venue_profile,
        target_role=payload.target_role,
    )


@router.get("/history")
def prediction_history(limit: int = Query(default=15, ge=1, le=100), db: Session = Depends(get_db)):
    return PredictionService(db).get_history(limit=limit)


class ScoutingBriefRequest(BaseModel):
    player_id: str = Field(..., min_length=1)
    model: str | None = Field(default=None)


@router.get("/ai-gateway/models")
def ai_gateway_models():
    return list_ai_gateway_models()


@router.post("/ai-gateway/scouting-brief")
def ai_gateway_scouting_brief(payload: ScoutingBriefRequest, db: Session = Depends(get_db)):
    player = IPLRepository(db).get_player_by_id(payload.player_id)
    if not player:
        return generate_ai_gateway_scouting_brief(
            player_name=payload.player_id,
            role="IPL Player",
            stats_summary="No verified career row found.",
            model=payload.model,
        )
    stats_summary = (
        f"Matches {player.matches}, Runs {player.runs}, SR {player.strike_rate:.1f}, "
        f"Wickets {player.wickets}, Econ {player.economy:.2f}, Impact {player.impact_score:.1f}"
    )
    return generate_ai_gateway_scouting_brief(
        player_name=player.full_name or player.name,
        role=player.role,
        stats_summary=stats_summary,
        model=payload.model,
    )
