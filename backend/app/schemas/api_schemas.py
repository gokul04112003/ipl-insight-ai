from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PlayerSummary(BaseModel):
    player_id: str
    name: str
    full_name: Optional[str] = None
    nationality: Optional[str] = "India"
    is_overseas: bool = False
    age: Optional[int] = None
    base_price_cr: float = 1.0
    auction_available: bool = True
    role: str
    current_team: Optional[str] = None
    teams_played: Optional[str] = None
    seasons_active: Optional[str] = None
    matches: int = 0
    runs: int = 0
    batting_average: float = 0.0
    strike_rate: float = 0.0
    boundary_pct: float = 0.0
    wickets: int = 0
    economy: float = 0.0
    dot_ball_pct: float = 0.0
    recent_form_score: float = 0.0
    consistency_score: float = 0.0
    impact_score: float = 0.0


class PlayerListResponse(BaseModel):
    total: int
    players: List[PlayerSummary]


class PredictionRequest(BaseModel):
    player_id: str = Field(..., min_length=1)
    venue_profile: str = Field(default="balanced")
    target_role: Optional[str] = Field(default=None)
    season: str = Field(default="2025")


class TeamSuitabilityItem(BaseModel):
    team_code: str
    team_name: str
    suitability_score: float
    performance_component: float
    role_fit: float
    squad_balance: float
    recent_form: float
    venue_fit: float
    top_need_role: str
    snapshot_season: str
    rationale: str


class ShapContribution(BaseModel):
    feature: str
    label: str
    value: float
    value_display: str
    impact: float


class PredictionResponse(BaseModel):
    player_id: str
    player_name: str
    natural_role: str
    evaluated_role: str
    role_compatibility: str
    best_team: str
    best_team_name: str
    best_suitability_score: float
    predicted_performance_score: float
    expected_range: Dict[str, float]
    confidence: float
    model_breakdown: Dict[str, float]
    team_rankings: List[TeamSuitabilityItem]
    shap_contributions: List[ShapContribution]
    strengths: List[str]
    weaknesses: List[str]
    squad_requirement_analysis: str
    recent_form_analysis: str
    recommendation_summary: str
    similar_players: List[Dict[str, Any]] = Field(default_factory=list)


class AuctionSimulateRequest(BaseModel):
    team_code: str = Field(..., min_length=2, max_length=6)
    remaining_purse_cr: float = Field(..., ge=1.0, le=150.0)
    target_role: Optional[str] = Field(default=None)
    limit: int = Field(default=8, ge=1, le=20)


class DataSyncRequest(BaseModel):
    download_latest: bool = False
