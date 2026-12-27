"""SQLite persistence via SQLAlchemy (synchronous, stdlib sqlite3 driver)."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Store DB next to backend/ so it is stable regardless of cwd.
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("GREENKO_DB_PATH", BASE_DIR / "greenko.db"))
DATABASE_URL = os.environ.get(
    "DATABASE_URL", f"sqlite:///{DB_PATH}"
)
_IS_SQLITE = DATABASE_URL.startswith("sqlite")
_SQLITE_CONNECT_ARGS = (
    {"check_same_thread": False, "timeout": 30} if _IS_SQLITE else {}
)


class Base(DeclarativeBase):
    pass


engine = create_engine(DATABASE_URL, connect_args=_SQLITE_CONNECT_ARGS)

if _IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _connection_record):
        """WAL lets reads run during a write; busy_timeout waits instead of failing."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Columns added after the first schema version. Existing SQLite files are
# upgraded in place with ALTER TABLE so older databases keep working.
_ADDED_COLUMNS = {
    "predictions": {
        "factor_details": "TEXT DEFAULT '[]'",
        "warnings": "TEXT DEFAULT '[]'",
        "in_training_range": "BOOLEAN",
        "factor_descriptions": "TEXT DEFAULT '[]'",
        "explanation": "TEXT DEFAULT ''",
        "explanation_scale": "TEXT DEFAULT ''",
        "calibration_note": "TEXT DEFAULT ''",
    },
}

# Indexes added for large histories. CREATE INDEX IF NOT EXISTS keeps the
# migration idempotent and does not touch existing rows.
_ADDED_INDEXES = (
    "CREATE INDEX IF NOT EXISTS ix_sensor_readings_asset_recorded_at "
    "ON sensor_readings (asset_id, recorded_at, id)",
    "CREATE INDEX IF NOT EXISTS ix_predictions_asset_predicted_at "
    "ON predictions (asset_id, predicted_at, id)",
)


def _migrate_missing_columns() -> None:
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if table not in existing_tables:
                continue
            present = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in present:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def _ensure_indexes() -> None:
    existing_tables = set(inspect(engine).get_table_names())
    if not {"sensor_readings", "predictions"} <= existing_tables:
        return
    with engine.begin() as conn:
        for statement in _ADDED_INDEXES:
            conn.execute(text(statement))


def init_db() -> None:
    from app import models  # noqa: F401  (ensure models are registered)

    Base.metadata.create_all(bind=engine)
    _migrate_missing_columns()
    _ensure_indexes()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
