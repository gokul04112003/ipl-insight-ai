-- Migration 003: Explicit AI Bidding Controls, Bid Sequence Numbers, and Idempotency Keys (PostgreSQL)

ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS ai_bidding_enabled INTEGER DEFAULT 0;
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS ai_unassigned_enabled INTEGER DEFAULT 0;
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS ai_selected_teams_json TEXT DEFAULT '[]';
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS ai_paused INTEGER DEFAULT 0;
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS bid_sequence INTEGER DEFAULT 0;

ALTER TABLE auction_bids ADD COLUMN IF NOT EXISTS bid_sequence INTEGER DEFAULT 0;
ALTER TABLE auction_bids ADD COLUMN IF NOT EXISTS idempotency_key TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_bids_room_idempotency
ON auction_bids (room_id, idempotency_key)
WHERE idempotency_key IS NOT NULL;

INSERT INTO schema_migrations (version)
VALUES ('003_auction_ai_controls_and_idempotency')
ON CONFLICT (version) DO NOTHING;
