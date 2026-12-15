from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


GameMode = Literal["AI_VS_AI", "HUMAN_VS_AI", "FULL_SIMULATOR", "MULTIPLAYER"]
AuctionType = Literal["Mega Auction", "Mini Auction", "Custom Pool"]


class CreateAuctionRoomRequest(BaseModel):
    title: str = Field(default="IPL Aurora Mega Auction", min_length=3, max_length=100)
    season: str = Field(default="2026", min_length=4, max_length=12)
    auction_type: AuctionType = Field(default="Mega Auction")
    game_mode: GameMode = Field(default="HUMAN_VS_AI")
    host_name: str = Field(default="Auction Host", min_length=2, max_length=40)
    host_team: Optional[str] = Field(default=None)
    max_participants: int = Field(default=10, ge=1, le=10)
    expire_hours: int = Field(default=24, ge=1, le=168)
    password: Optional[str] = Field(default=None, max_length=64)
    default_purse_cr: float = Field(default=100.0, ge=10.0, le=250.0)
    team_budgets: Optional[Dict[str, float]] = Field(default=None)
    squad_limit: int = Field(default=25, ge=2, le=30)
    overseas_limit: int = Field(default=8, ge=1, le=12)
    bid_increment_cr: float = Field(default=0.25, ge=0.1, le=2.0)
    timer_seconds: int = Field(default=18, ge=6, le=60)
    anti_snipe_seconds: int = Field(default=7, ge=3, le=20)
    pool_size: int = Field(default=30, ge=5, le=120)
    player_ids: Optional[List[str]] = Field(default=None)
    selected_categories: Optional[List[str]] = Field(default=None)
    selected_subcategories: Optional[List[str]] = Field(default=None)
    # AI bidding MUST be disabled by default
    ai_bidding_enabled: bool = Field(default=False)
    ai_unassigned_enabled: bool = Field(default=False)
    ai_selected_teams: List[str] = Field(default_factory=list)


class UpdateAiSettingsRequest(BaseModel):
    ai_bidding_enabled: Optional[bool] = Field(default=None)
    ai_unassigned_enabled: Optional[bool] = Field(default=None)
    ai_selected_teams: Optional[List[str]] = Field(default=None)
    ai_paused: Optional[bool] = Field(default=None)


class UpdateRoomModeRequest(BaseModel):
    game_mode: GameMode
    host_team: Optional[str] = Field(default=None)
    ai_bidding_enabled: Optional[bool] = Field(default=None)
    ai_unassigned_enabled: Optional[bool] = Field(default=None)


class JoinRoomRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: Optional[str] = Field(default=None)
    preferred_team: Optional[str] = Field(default=None)


class SelectTeamRequest(BaseModel):
    team_code: Optional[str] = Field(default=None)


class ReadyToggleRequest(BaseModel):
    is_ready: bool = Field(...)


class HostAssignTeamRequest(BaseModel):
    participant_id: str = Field(..., min_length=1)
    team_code: Optional[str] = Field(default=None)


class PlaceBidRequest(BaseModel):
    team_code: Optional[str] = Field(default=None)
    bid_amount_cr: Optional[float] = Field(default=None, gt=0.0)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    expected_sequence: Optional[int] = Field(default=None, ge=0)


class ResetAuctionRequest(BaseModel):
    confirm: bool = Field(default=True)


class CategorySelectionRequest(BaseModel):
    selected_categories: List[str] = Field(default_factory=list)
    selected_subcategories: List[str] = Field(default_factory=list)
    max_pool_size: Optional[int] = Field(default=None, ge=1, le=200)


class SendChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=280)
    message_type: Literal["user", "host_announcement"] = Field(default="user")
    client_msg_id: Optional[str] = Field(default=None, max_length=120)


class GenerateAuctionSetsRequest(BaseModel):
    room_id: Optional[str] = Field(default=None)
    top_k: int = Field(default=10, ge=1, le=25)
    accelerated_limit: int = Field(default=25, ge=0, le=100)
    include_set_codes: Optional[List[str]] = Field(default=None)


class ConfirmAuctionSetRequest(BaseModel):
    confirm_all_room_sets: bool = Field(default=True)
    selected_set_ids: Optional[List[str]] = Field(default=None)
