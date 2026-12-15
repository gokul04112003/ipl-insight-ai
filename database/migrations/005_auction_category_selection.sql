-- Migration 005: Add room-specific player category selection, pool tracking, and unsold round state

ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS selected_categories_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS category_player_pool_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS category_selection_locked INTEGER DEFAULT 0;
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS category_selection_updated_at TEXT;
ALTER TABLE auction_rooms ADD COLUMN IF NOT EXISTS unsold_round_number INTEGER DEFAULT 0;
