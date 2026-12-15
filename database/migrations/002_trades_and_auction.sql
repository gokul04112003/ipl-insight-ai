-- Migration 002: Live Squad Trade Transactions & Multiplayer Auction Tables (PostgreSQL)

ALTER TABLE players ADD COLUMN IF NOT EXISTS full_name TEXT;
ALTER TABLE players ADD COLUMN IF NOT EXISTS nationality TEXT DEFAULT 'India';
ALTER TABLE players ADD COLUMN IF NOT EXISTS is_overseas INTEGER DEFAULT 0;
ALTER TABLE players ADD COLUMN IF NOT EXISTS age INTEGER;
ALTER TABLE players ADD COLUMN IF NOT EXISTS base_price_cr DOUBLE PRECISION DEFAULT 1.0;
ALTER TABLE players ADD COLUMN IF NOT EXISTS auction_available INTEGER DEFAULT 1;

CREATE TABLE IF NOT EXISTS player_transactions (
    id SERIAL PRIMARY KEY,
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

CREATE TABLE IF NOT EXISTS auction_rooms (
    room_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    season TEXT NOT NULL,
    auction_type TEXT NOT NULL,
    game_mode TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting',
    host_participant_id TEXT NOT NULL,
    host_name TEXT NOT NULL,
    invite_token_hash TEXT UNIQUE,
    invite_expires_at TEXT,
    invite_revoked INTEGER DEFAULT 0,
    password_hash TEXT,
    max_participants INTEGER DEFAULT 10,
    default_purse_cr DOUBLE PRECISION DEFAULT 100.0,
    squad_limit INTEGER DEFAULT 25,
    overseas_limit INTEGER DEFAULT 8,
    bid_increment_cr DOUBLE PRECISION DEFAULT 0.25,
    timer_seconds INTEGER DEFAULT 20,
    anti_snipe_seconds INTEGER DEFAULT 8,
    current_player_index INTEGER DEFAULT 0,
    current_player_id TEXT,
    current_bid_cr DOUBLE PRECISION DEFAULT 0.0,
    current_highest_team TEXT,
    current_highest_participant_id TEXT,
    timer_ends_at TEXT,
    player_queue_json TEXT NOT NULL,
    team_states_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auction_participants (
    id SERIAL PRIMARY KEY,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    participant_id TEXT NOT NULL,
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
    id SERIAL PRIMARY KEY,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    player_id TEXT NOT NULL,
    player_name TEXT NOT NULL,
    team_code TEXT NOT NULL,
    participant_id TEXT,
    bidder_name TEXT NOT NULL,
    is_ai INTEGER DEFAULT 0,
    bid_amount_cr DOUBLE PRECISION NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bids_room_player ON auction_bids (room_id, player_id);

CREATE TABLE IF NOT EXISTS auction_results (
    id SERIAL PRIMARY KEY,
    room_id TEXT NOT NULL REFERENCES auction_rooms(room_id) ON DELETE CASCADE,
    player_id TEXT NOT NULL,
    player_name TEXT NOT NULL,
    role TEXT NOT NULL,
    is_overseas INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    winning_team TEXT,
    winning_bid_cr DOUBLE PRECISION DEFAULT 0.0,
    base_price_cr DOUBLE PRECISION DEFAULT 1.0,
    finalized_at TEXT NOT NULL,
    UNIQUE(room_id, player_id)
);

INSERT INTO schema_migrations (version)
VALUES ('002_trades_and_auction')
ON CONFLICT (version) DO NOTHING;
