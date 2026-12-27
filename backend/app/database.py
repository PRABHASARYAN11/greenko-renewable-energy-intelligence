"""SQLite persistence via SQLAlchemy (synchronous, stdlib sqlite3 driver)."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Store DB next to backend/ so it is stable regardless of cwd.
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("GREENKO_DB_PATH", BASE_DIR / "greenko.db"))
DATABASE_URL = os.environ.get(
    "DATABASE_URL", f"sqlite:///{DB_PATH}"
)


class Base(DeclarativeBase):
    pass


engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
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


def init_db() -> None:
    from app import models  # noqa: F401  (ensure models are registered)

    Base.metadata.create_all(bind=engine)
    _migrate_missing_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
