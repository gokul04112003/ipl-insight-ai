-- 006_auction_chat_messages.sql
-- Adds persistent room-scoped auction chat & system notifications.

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
CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_room_client_msg
    ON auction_chat_messages (room_id, client_msg_id)
    WHERE client_msg_id IS NOT NULL;
