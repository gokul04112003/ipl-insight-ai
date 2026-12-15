from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import DATABASE_SCHEMA_PATH, settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

DATABASE_URL = settings.normalized_database_url
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine_kwargs = {
    "pool_pre_ping": True,
    "future": True,
}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_recycle"] = 300
    engine_kwargs["pool_size"] = 5
    engine_kwargs["max_overflow"] = 10

engine = create_engine(DATABASE_URL, **engine_kwargs)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def _ensure_table_columns(target_engine=None) -> None:
    """Adds new columns idempotently on pre-existing databases."""
    active_engine = target_engine or engine
    inspector = inspect(active_engine)
    tables = set(inspector.get_table_names())

    migrations = {
        "players": {
            "full_name": "TEXT",
            "nationality": "TEXT DEFAULT 'India'",
            "is_overseas": "INTEGER DEFAULT 0",
            "age": "INTEGER",
            "base_price_cr": "REAL DEFAULT 1.0",
            "auction_available": "INTEGER DEFAULT 1",
            "image_url": "TEXT",
        },
        "auction_rooms": {
            "created_by_user_id": "TEXT",
            "ai_bidding_enabled": "INTEGER DEFAULT 0",
            "ai_unassigned_enabled": "INTEGER DEFAULT 0",
            "ai_selected_teams_json": "TEXT DEFAULT '[]'",
            "ai_paused": "INTEGER DEFAULT 0",
            "bid_sequence": "INTEGER DEFAULT 0",
            "selected_categories_json": "TEXT DEFAULT '[]'",
            "category_player_pool_json": "TEXT DEFAULT '[]'",
            "category_selection_locked": "INTEGER DEFAULT 0",
            "category_selection_updated_at": "TEXT",
            "unsold_round_number": "INTEGER DEFAULT 0",
        },
        "auction_participants": {
            "user_id": "TEXT",
        },
        "auction_bids": {
            "bid_sequence": "INTEGER DEFAULT 0",
            "idempotency_key": "TEXT",
        },
    }

    with active_engine.begin() as conn:
        for table_name, additions in migrations.items():
            if table_name not in tables:
                continue
            existing = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_def in additions.items():
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
        if "auction_bids" in tables:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_bids_room_idempotency "
                    "ON auction_bids (room_id, idempotency_key) WHERE idempotency_key IS NOT NULL"
                )
            )
        if "auction_chat_messages" in tables:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_room_client_msg "
                    "ON auction_chat_messages (room_id, client_msg_id) WHERE client_msg_id IS NOT NULL"
                )
            )


def init_db() -> None:
    """Initializes database tables cleanly for SQLite or PostgreSQL."""
    if IS_SQLITE:
        if DATABASE_SCHEMA_PATH.exists():
            ddl = DATABASE_SCHEMA_PATH.read_text(encoding="utf-8")
            stmts = [s.strip() for s in ddl.split(";") if s.strip()]
            table_stmts = [
                s for s in stmts if not s.upper().startswith(("CREATE INDEX", "CREATE UNIQUE INDEX"))
            ]
            index_stmts = [
                s for s in stmts if s.upper().startswith(("CREATE INDEX", "CREATE UNIQUE INDEX"))
            ]
            with engine.begin() as conn:
                for cleaned in table_stmts:
                    conn.execute(text(cleaned))
            _ensure_table_columns()
            with engine.begin() as conn:
                for cleaned in index_stmts:
                    conn.execute(text(cleaned))
        else:
            _ensure_table_columns()
    else:
        from app.models import db_models  # noqa: F401

        unpooled_url = settings.normalized_unpooled_database_url
        if unpooled_url:
            # Neon best practice: use direct unpooled connection for schema migrations/DDL
            migration_engine = create_engine(unpooled_url, pool_pre_ping=True, future=True)
            try:
                Base.metadata.create_all(bind=migration_engine)
                _ensure_table_columns(migration_engine)
            finally:
                migration_engine.dispose()
        else:
            Base.metadata.create_all(bind=engine)
            _ensure_table_columns(engine)

    from app.auction.ownership_repair import repair_room_ownership

    with session_scope() as db:
        repaired = repair_room_ownership(db)
        if repaired["repaired_rooms"] or repaired["repaired_participants"]:
            logger.info("Repaired auction ownership records: %s", repaired)
    logger.info("Database schema verified (%s).", DATABASE_URL.split("://")[0])


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
