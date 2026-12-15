-- Migration 001: Initial IPL INSIGHT AI Schema (PostgreSQL compatible DDL)
-- See database/schema.sql for full baseline tables and indexes.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO schema_migrations (version)
VALUES ('001_initial_schema')
ON CONFLICT (version) DO NOTHING;
