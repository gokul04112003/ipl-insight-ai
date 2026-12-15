from sqlalchemy import Column, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from app.database.connection import Base


class PlayerModel(Base):
    __tablename__ = "players"

    player_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    full_name = Column(String)
    normalized_name = Column(String, nullable=False, index=True)
    nationality = Column(String, default="India")
    is_overseas = Column(Integer, default=0)
    age = Column(Integer)
    base_price_cr = Column(Float, default=1.0)
    auction_available = Column(Integer, default=1)
    role = Column(String, nullable=False, index=True)
    current_team = Column(String, index=True)
    teams_played = Column(String)
    seasons_active = Column(String)
    matches = Column(Integer, default=0)
    innings_batted = Column(Integer, default=0)
    runs = Column(Integer, default=0)
    balls_faced = Column(Integer, default=0)
    fours = Column(Integer, default=0)
    sixes = Column(Integer, default=0)
    batting_average = Column(Float, default=0.0)
    strike_rate = Column(Float, default=0.0)
    boundary_pct = Column(Float, default=0.0)
    innings_bowled = Column(Integer, default=0)
    balls_bowled = Column(Integer, default=0)
    runs_conceded = Column(Integer, default=0)
    wickets = Column(Integer, default=0)
    economy = Column(Float, default=0.0)
    bowling_average = Column(Float, default=0.0)
    dot_ball_pct = Column(Float, default=0.0)
    recent_form_score = Column(Float, default=0.0)
    consistency_score = Column(Float, default=0.0)
    impact_score = Column(Float, default=0.0)
    source_attribution = Column(String, nullable=False, default="Cricsheet IPL Dataset")
    image_url = Column(String)
    updated_at = Column(String, nullable=False)


class PlayerSeasonModel(Base):
    __tablename__ = "player_seasons"
    __table_args__ = (UniqueConstraint("player_id", "season", name="uq_player_season"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False)
    season = Column(String, nullable=False)
    team = Column(String)
    matches = Column(Integer, default=0)
    runs = Column(Integer, default=0)
    balls_faced = Column(Integer, default=0)
    strike_rate = Column(Float, default=0.0)
    wickets = Column(Integer, default=0)
    balls_bowled = Column(Integer, default=0)
    runs_conceded = Column(Integer, default=0)
    economy = Column(Float, default=0.0)
    impact_score = Column(Float, default=0.0)


class SquadSnapshotModel(Base):
    __tablename__ = "squad_snapshots"
    __table_args__ = (UniqueConstraint("team_code", "season", "player_id", name="uq_squad_snapshot"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    team_code = Column(String, nullable=False)
    team_name = Column(String, nullable=False)
    season = Column(String, nullable=False)
    snapshot_timestamp = Column(String, nullable=False)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)
    source_attribution = Column(String, nullable=False)


class PlayerTransactionModel(Base):
    __tablename__ = "player_transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False, index=True)
    player_name = Column(String, nullable=False)
    previous_team = Column(String)
    new_team = Column(String, nullable=False)
    transaction_type = Column(String, nullable=False)
    transaction_date = Column(String, nullable=False)
    transaction_status = Column(String, nullable=False, default="confirmed", index=True)
    source = Column(String, nullable=False)
    notes = Column(Text)
    created_at = Column(String, nullable=False)


class PredictionHistoryModel(Base):
    __tablename__ = "prediction_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, nullable=False)
    player_name = Column(String, nullable=False)
    venue_profile = Column(String, nullable=False)
    target_role = Column(String)
    best_team = Column(String, nullable=False)
    best_score = Column(Float, nullable=False)
    predicted_performance = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    payload_json = Column(Text, nullable=False)
    created_at = Column(String, nullable=False)


class SyncLogModel(Base):
    __tablename__ = "sync_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String, nullable=False)
    status = Column(String, nullable=False)
    records = Column(Integer, default=0)
    duplicates_resolved = Column(Integer, default=0)
    details = Column(Text)
    timestamp = Column(String, nullable=False)


class AuctionRoomModel(Base):
    __tablename__ = "auction_rooms"

    room_id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    season = Column(String, nullable=False)
    auction_type = Column(String, nullable=False)
    game_mode = Column(String, nullable=False)
    status = Column(String, nullable=False, default="waiting")
    created_by_user_id = Column(String, index=True)
    host_participant_id = Column(String, nullable=False)
    host_name = Column(String, nullable=False)
    invite_token_hash = Column(String, unique=True)
    invite_expires_at = Column(String)
    invite_revoked = Column(Integer, default=0)
    password_hash = Column(String)
    max_participants = Column(Integer, default=10)
    default_purse_cr = Column(Float, default=100.0)
    squad_limit = Column(Integer, default=25)
    overseas_limit = Column(Integer, default=8)
    bid_increment_cr = Column(Float, default=0.25)
    timer_seconds = Column(Integer, default=20)
    anti_snipe_seconds = Column(Integer, default=8)
    current_player_index = Column(Integer, default=0)
    current_player_id = Column(String)
    current_bid_cr = Column(Float, default=0.0)
    current_highest_team = Column(String)
    current_highest_participant_id = Column(String)
    timer_ends_at = Column(String)
    ai_bidding_enabled = Column(Integer, default=0)
    ai_unassigned_enabled = Column(Integer, default=0)
    ai_selected_teams_json = Column(Text, nullable=False, default="[]")
    ai_paused = Column(Integer, default=0)
    bid_sequence = Column(Integer, default=0)
    selected_categories_json = Column(Text, nullable=False, default="[]")
    category_player_pool_json = Column(Text, nullable=False, default="[]")
    category_selection_locked = Column(Integer, default=0)
    category_selection_updated_at = Column(String)
    unsold_round_number = Column(Integer, default=0)
    player_queue_json = Column(Text, nullable=False)
    team_states_json = Column(Text, nullable=False)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class AuctionParticipantModel(Base):
    __tablename__ = "auction_participants"
    __table_args__ = (UniqueConstraint("room_id", "participant_id", name="uq_room_participant"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey("auction_rooms.room_id", ondelete="CASCADE"), nullable=False)
    participant_id = Column(String, nullable=False)
    user_id = Column(String, index=True)
    username = Column(String, nullable=False)
    role = Column(String, nullable=False, default="player")
    assigned_team = Column(String)
    is_ready = Column(Integer, default=0)
    is_connected = Column(Integer, default=1)
    session_token_hash = Column(String, nullable=False)
    joined_at = Column(String, nullable=False)
    last_seen_at = Column(String, nullable=False)


class AuctionBidModel(Base):
    __tablename__ = "auction_bids"

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey("auction_rooms.room_id", ondelete="CASCADE"), nullable=False, index=True)
    player_id = Column(String, nullable=False, index=True)
    player_name = Column(String, nullable=False)
    team_code = Column(String, nullable=False)
    participant_id = Column(String)
    bidder_name = Column(String, nullable=False)
    is_ai = Column(Integer, default=0)
    bid_amount_cr = Column(Float, nullable=False)
    bid_sequence = Column(Integer, default=0)
    idempotency_key = Column(String, index=True)
    created_at = Column(String, nullable=False)


class AuctionResultModel(Base):
    __tablename__ = "auction_results"
    __table_args__ = (UniqueConstraint("room_id", "player_id", name="uq_room_player_result"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey("auction_rooms.room_id", ondelete="CASCADE"), nullable=False)
    player_id = Column(String, nullable=False)
    player_name = Column(String, nullable=False)
    role = Column(String, nullable=False)
    is_overseas = Column(Integer, default=0)
    status = Column(String, nullable=False)
    winning_team = Column(String)
    winning_bid_cr = Column(Float, default=0.0)
    base_price_cr = Column(Float, default=1.0)
    finalized_at = Column(String, nullable=False)


class UserModel(Base):
    __tablename__ = "users"

    user_id = Column(String, primary_key=True)
    username = Column(String, nullable=False, unique=True, index=True)
    role = Column(String, nullable=False, default="user")
    password_hash = Column(String, nullable=False)
    created_at = Column(String, nullable=False)
    last_seen_at = Column(String, nullable=False)


class UserSessionModel(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String, nullable=False, unique=True, index=True)
    expires_at = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class AuctionChatMessageModel(Base):
    __tablename__ = "auction_chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey("auction_rooms.room_id", ondelete="CASCADE"), nullable=False, index=True)
    participant_id = Column(String)
    sender_name = Column(String, nullable=False)
    team_code = Column(String)
    message_type = Column(String, nullable=False, default="user")
    message = Column(Text, nullable=False)
    client_msg_id = Column(String, index=True)
    created_at = Column(String, nullable=False)


class PlayerStatisticsModel(Base):
    __tablename__ = "player_statistics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False, unique=True)
    matches = Column(Integer, default=0)
    runs = Column(Integer, default=0)
    wickets = Column(Integer, default=0)
    batting_average = Column(Float, default=0.0)
    strike_rate = Column(Float, default=0.0)
    bowling_average = Column(Float, default=0.0)
    economy = Column(Float, default=0.0)
    recent_matches = Column(Integer, default=0)
    recent_runs = Column(Integer, default=0)
    recent_wickets = Column(Integer, default=0)
    recent_strike_rate = Column(Float, default=0.0)
    recent_economy = Column(Float, default=0.0)
    last3_seasons_score = Column(Float, default=0.0)
    recent_performance_score = Column(Float, default=0.0)
    consistency_score = Column(Float, default=0.0)
    impact_score = Column(Float, default=0.0)
    fitness_score = Column(Float, default=100.0)
    source_attribution = Column(String, nullable=False)
    data_freshness = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class PlayerRoleModel(Base):
    __tablename__ = "player_roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False, unique=True)
    primary_role = Column(String, nullable=False, index=True)
    subcategory = Column(String, nullable=False)
    secondary_roles_json = Column(Text, nullable=False, default="[]")
    role_source = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class PlayerStatusModel(Base):
    __tablename__ = "player_status"

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False, unique=True)
    nationality = Column(String, nullable=False, default="India")
    nationality_group = Column(String, nullable=False, default="Indian")
    is_overseas = Column(Integer, default=0)
    capped_status = Column(String, nullable=False, default="Uncapped")
    international_verified = Column(Integer, default=0)
    is_available = Column(Integer, default=1)
    status_source = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class AiPlayerRankingModel(Base):
    __tablename__ = "ai_player_rankings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False, unique=True)
    primary_role = Column(String, nullable=False, index=True)
    overall_score = Column(Float, nullable=False)
    role_score = Column(Float, nullable=False)
    ranking_position = Column(Integer, nullable=False, index=True)
    role_rank = Column(Integer, nullable=False)
    breakdown_json = Column(Text, nullable=False)
    ranking_explanation = Column(Text, nullable=False)
    data_freshness = Column(String, nullable=False)
    model_version = Column(String, nullable=False)
    computed_at = Column(String, nullable=False)


class AuctionSetModel(Base):
    __tablename__ = "auction_sets"

    set_id = Column(String, primary_key=True)
    room_id = Column(String, ForeignKey("auction_rooms.room_id", ondelete="CASCADE"), index=True)
    set_code = Column(String, nullable=False)
    set_order = Column(Integer, nullable=False)
    set_name = Column(String, nullable=False)
    top_k = Column(Integer, nullable=False, default=10)
    status = Column(String, nullable=False, default="pending")
    total_players = Column(Integer, nullable=False, default=0)
    confirmed_at = Column(String)
    created_at = Column(String, nullable=False)


class AuctionSetPlayerModel(Base):
    __tablename__ = "auction_set_players"
    __table_args__ = (UniqueConstraint("set_id", "player_id", name="uq_set_player"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    set_id = Column(String, ForeignKey("auction_sets.set_id", ondelete="CASCADE"), nullable=False, index=True)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False)
    sequence_order = Column(Integer, nullable=False)
    ai_rank = Column(Integer, nullable=False)
    overall_score = Column(Float, nullable=False)
    nationality_group = Column(String, nullable=False)
    capped_status = Column(String, nullable=False)
    primary_role = Column(String, nullable=False)
    status = Column(String, nullable=False, default="PENDING")


class AuctionQueueModel(Base):
    __tablename__ = "auction_queue"
    __table_args__ = (
        UniqueConstraint("room_id", "player_id", name="uq_room_queue_player"),
        UniqueConstraint("room_id", "sequence_no", name="uq_room_queue_seq"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey("auction_rooms.room_id", ondelete="CASCADE"), nullable=False, index=True)
    set_id = Column(String, ForeignKey("auction_sets.set_id", ondelete="SET NULL"))
    set_code = Column(String, nullable=False)
    set_name = Column(String, nullable=False)
    player_id = Column(String, ForeignKey("players.player_id", ondelete="CASCADE"), nullable=False)
    sequence_no = Column(Integer, nullable=False)
    ai_rank = Column(Integer, nullable=False)
    overall_score = Column(Float, nullable=False)
    pool_status = Column(String, nullable=False, default="PENDING")
    payload_json = Column(Text, nullable=False)
    created_at = Column(String, nullable=False)
