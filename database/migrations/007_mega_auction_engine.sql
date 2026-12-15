-- 007_mega_auction_engine.sql
-- Adds normalized player statistics, roles, capped/uncapped status, AI player rankings,
-- Mega Auction 10-set configuration tables, and persistent room auction queues.

ALTER TABLE players ADD COLUMN image_url TEXT;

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
