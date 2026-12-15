from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.api_schemas import PredictionRequest, PredictionResponse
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
