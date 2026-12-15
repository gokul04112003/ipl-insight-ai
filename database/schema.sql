-- IPL INSIGHT AI — Core Database Schema
-- Tracks verified historical players, season aggregates, franchise squad snapshots,
-- player trade transactions, prediction history, sync logs, and multiplayer auction rooms.

CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    full_name TEXT,
    normalized_name TEXT NOT NULL,
    nationality TEXT DEFAULT 'India',
    is_overseas INTEGER DEFAULT 0,
    age INTEGER,
    base_price_cr REAL DEFAULT 1.0,
    auction_available INTEGER DEFAULT 1,
    role TEXT NOT NULL,
    current_team TEXT,
    teams_played TEXT,
    seasons_active TEXT,
    matches INTEGER DEFAULT 0,
    innings_batted INTEGER DEFAULT 0,
    runs INTEGER DEFAULT 0,
    balls_faced INTEGER DEFAULT 0,
    fours INTEGER DEFAULT 0,
    sixes INTEGER DEFAULT 0,
    batting_average REAL DEFAULT 0.0,
    strike_rate REAL DEFAULT 0.0,
    boundary_pct REAL DEFAULT 0.0,
    innings_bowled INTEGER DEFAULT 0,
    balls_bowled INTEGER DEFAULT 0,
    runs_conceded INTEGER DEFAULT 0,
    wickets INTEGER DEFAULT 0,
    economy REAL DEFAULT 0.0,
    bowling_average REAL DEFAULT 0.0,
    dot_ball_pct REAL DEFAULT 0.0,
    recent_form_score REAL DEFAULT 0.0,
    consistency_score REAL DEFAULT 0.0,
    impact_score REAL DEFAULT 0.0,
    source_attribution TEXT NOT NULL DEFAULT 'Cricsheet IPL Dataset',
    image_url TEXT,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_players_norm_name ON players (normalized_name);
CREATE INDEX IF NOT EXISTS idx_players_role ON players (role);
CREATE INDEX IF NOT EXISTS idx_players_team ON players (current_team);

CREATE TABLE IF NOT EXISTS player_seasons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    season TEXT NOT NULL,
    team TEXT,
    matches INTEGER DEFAULT 0,
    runs INTEGER DEFAULT 0,
    balls_faced INTEGER DEFAULT 0,
    strike_rate REAL DEFAULT 0.0,
    wickets INTEGER DEFAULT 0,
    balls_bowled INTEGER DEFAULT 0,
    runs_conceded INTEGER DEFAULT 0,
    economy REAL DEFAULT 0.0,
    impact_score REAL DEFAULT 0.0,
    UNIQUE(player_id, season)
);

CREATE TABLE IF NOT EXISTS squad_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_code TEXT NOT NULL,
    team_name TEXT NOT NULL,
    season TEXT NOT NULL,
    snapshot_timestamp TEXT NOT NULL,
    player_id TEXT NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    source_attribution TEXT NOT NULL,
    UNIQUE(team_code, season, player_id)
);

CREATE TABLE IF NOT EXISTS player_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    player_name TEXT NOT NULL,
    previous_team TEXT,
    new_team TEXT NOT NULL,
    transaction_type TEXT NOT NULL,
    transaction_date TEXT NOT NULL,
    transaction_status TEXT NOT NULL DEFAULT 'confirmed',
    source TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tx_player ON player_transactions (player_id);
CREATE INDEX IF NOT EXISTS idx_tx_status ON player_transactions (transaction_status);

CREATE TABLE IF NOT EXISTS prediction_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL,
    player_name TEXT NOT NULL,
    venue_profile TEXT NOT NULL,
    target_role TEXT,
    best_team TEXT NOT NULL,
    best_score REAL NOT NULL,
    predicted_performance REAL NOT NULL,
    confidence REAL NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    status TEXT NOT NULL,
    records INTEGER DEFAULT 0,
    duplicates_resolved INTEGER DEFAULT 0,
    details TEXT,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auction_rooms (
    room_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    season TEXT NOT NULL,
    auction_type TEXT NOT NULL,
    game_mode TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting',
    created_by_user_id TEXT,
    host_participant_id TEXT NOT NULL,
    host_name TEXT NOT NULL,
    invite_token_hash TEXT UNIQUE,
    invite_expires_at TEXT,
    invite_revoked INTEGER DEFAULT 0,
    password_hash TEXT,
    max_participants INTEGER DEFAULT 10,
    default_purse_cr REAL DEFAULT 100.0,
    squad_limit INTEGER DEFAULT 25,
    overseas_limit INTEGER DEFAULT 8,
    bid_increment_cr REAL DEFAULT 0.25,
    timer_seconds INTEGER DEFAULT 20,
    anti_snipe_seconds INTEGER DEFAULT 8,
    current_player_index INTEGER DEFAULT 0,
    current_player_id TEXT,
    current_bid_cr REAL DEFAULT 0.0,
    current_highest_team TEXT,
    current_highest_participant_id TEXT,
    timer_ends_at TEXT,
    ai_bidding_enabled INTEGER DEFAULT 0,
    ai_unassigned_enabled INTEGER DEFAULT 0,
    ai_selected_teams_json TEXT NOT NULL DEFAULT '[]',
    ai_paused INTEGER DEFAULT 0,
    bid_sequence INTEGER DEFAULT 0,
    selected_categories_json TEXT NOT NULL DEFAULT '[]',
    category_player_pool_json TEXT NOT NULL DEFAULT '[]',
    category_selection_locked INTEGER DEFAULT 0,
    category_selection_updated_at TEXT,
    unsold_round_number INTEGER DEFAULT 0,
    player_queue_json TEXT NOT NULL,
    team_states_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auction_participants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    participant_id TEXT NOT NULL,
    user_id TEXT,
    username TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'player',
    assigned_team TEXT,
    is_ready INTEGER DEFAULT 0,
    is_connected INTEGER DEFAULT 1,
    session_token_hash TEXT NOT NULL,
    joined_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    UNIQUE(room_id, participant_id)
);

CREATE TABLE IF NOT EXISTS auction_bids (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    player_id TEXT NOT NULL,
    player_name TEXT NOT NULL,
    team_code TEXT NOT NULL,
    participant_id TEXT,
    bidder_name TEXT NOT NULL,
    is_ai INTEGER DEFAULT 0,
    bid_amount_cr REAL NOT NULL,
    bid_sequence INTEGER DEFAULT 0,
    idempotency_key TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bids_room_player ON auction_bids (room_id, player_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_bids_room_idempotency ON auction_bids (room_id, idempotency_key) WHERE idempotency_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS auction_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    player_id TEXT NOT NULL,
    player_name TEXT NOT NULL,
    role TEXT NOT NULL,
    is_overseas INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    winning_team TEXT,
    winning_bid_cr REAL DEFAULT 0.0,
    base_price_cr REAL DEFAULT 1.0,
    finalized_at TEXT NOT NULL,
    UNIQUE(room_id, player_id)
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'user',
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auction_rooms_creator ON auction_rooms (created_by_user_id);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions (user_id);

CREATE TABLE IF NOT EXISTS auction_chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    participant_id TEXT,
    sender_name TEXT NOT NULL,
    team_code TEXT,
    message_type TEXT NOT NULL DEFAULT 'user',
    message TEXT NOT NULL,
    client_msg_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_room_id ON auction_chat_messages (room_id, id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_room_client_msg ON auction_chat_messages (room_id, client_msg_id) WHERE client_msg_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS player_statistics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL UNIQUE REFERENCES players(player_id) ON DELETE CASCADE,
    matches INTEGER DEFAULT 0,
    runs INTEGER DEFAULT 0,
    wickets INTEGER DEFAULT 0,
    batting_average REAL DEFAULT 0.0,
    strike_rate REAL DEFAULT 0.0,
    bowling_average REAL DEFAULT 0.0,
    economy REAL DEFAULT 0.0,
    recent_matches INTEGER DEFAULT 0,
    recent_runs INTEGER DEFAULT 0,
    recent_wickets INTEGER DEFAULT 0,
    recent_strike_rate REAL DEFAULT 0.0,
    recent_economy REAL DEFAULT 0.0,
    last3_seasons_score REAL DEFAULT 0.0,
    recent_performance_score REAL DEFAULT 0.0,
    consistency_score REAL DEFAULT 0.0,
    impact_score REAL DEFAULT 0.0,
    fitness_score REAL DEFAULT 100.0,
    source_attribution TEXT NOT NULL,
    data_freshness TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS player_roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL UNIQUE REFERENCES players(player_id) ON DELETE CASCADE,
    primary_role TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    secondary_roles_json TEXT NOT NULL DEFAULT '[]',
    role_source TEXT NOT NULL DEFAULT 'Verified IPL Dataset + Classifier',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS player_status (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL UNIQUE REFERENCES players(player_id) ON DELETE CASCADE,
    nationality TEXT NOT NULL DEFAULT 'India',
    nationality_group TEXT NOT NULL DEFAULT 'Indian',
    is_overseas INTEGER DEFAULT 0,
    capped_status TEXT NOT NULL DEFAULT 'Uncapped',
    international_verified INTEGER DEFAULT 0,
    is_available INTEGER DEFAULT 1,
    status_source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_player_rankings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL UNIQUE REFERENCES players(player_id) ON DELETE CASCADE,
    primary_role TEXT NOT NULL,
    overall_score REAL NOT NULL,
    role_score REAL NOT NULL,
    ranking_position INTEGER NOT NULL,
    role_rank INTEGER NOT NULL,
    breakdown_json TEXT NOT NULL,
    ranking_explanation TEXT NOT NULL,
    data_freshness TEXT NOT NULL,
    model_version TEXT NOT NULL,
    computed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auction_sets (
    set_id TEXT PRIMARY KEY,
    room_id TEXT REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    set_code TEXT NOT NULL,
    set_order INTEGER NOT NULL,
    set_name TEXT NOT NULL,
    top_k INTEGER NOT NULL DEFAULT 10,
    status TEXT NOT NULL DEFAULT 'pending',
    total_players INTEGER NOT NULL DEFAULT 0,
    confirmed_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auction_set_players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    set_id TEXT NOT NULL REFERENCES auction_sets(set_id) ON DELETE CASCADE,
    player_id TEXT NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    sequence_order INTEGER NOT NULL,
    ai_rank INTEGER NOT NULL,
    overall_score REAL NOT NULL,
    nationality_group TEXT NOT NULL,
    capped_status TEXT NOT NULL,
    primary_role TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    UNIQUE(set_id, player_id)
);

CREATE TABLE IF NOT EXISTS auction_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    set_id TEXT REFERENCES auction_sets(set_id) ON DELETE SET NULL,
    set_code TEXT NOT NULL,
    set_name TEXT NOT NULL,
    player_id TEXT NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    sequence_no INTEGER NOT NULL,
    ai_rank INTEGER NOT NULL,
    overall_score REAL NOT NULL,
    pool_status TEXT NOT NULL DEFAULT 'PENDING',
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(room_id, player_id),
    UNIQUE(room_id, sequence_no)
);

CREATE INDEX IF NOT EXISTS idx_ai_rank_pos ON ai_player_rankings (ranking_position);
CREATE INDEX IF NOT EXISTS idx_auction_sets_room ON auction_sets (room_id, set_order);
CREATE INDEX IF NOT EXISTS idx_auction_set_players_set ON auction_set_players (set_id, sequence_order);
CREATE INDEX IF NOT EXISTS idx_auction_queue_room_seq ON auction_queue (room_id, sequence_no);
