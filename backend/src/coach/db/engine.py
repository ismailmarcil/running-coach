"""Connection to the SQLite database: the only place that creates an Engine.

Every user of the database (coach process, the API, Alembic, the tests) goes through
make_engine, so the SQLite settings below can never be forgotten.
"""

from pathlib import Path
from sqlite3 import Connection as SQLiteConnection
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event

# backend/alembic.ini (this file is backend/src/coach/db/engine.py)
ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"


def make_engine(db_path: Path) -> Engine:
    """Engine for the SQLite file at db_path (`Path(":memory:")` for an in-memory database)."""
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}")
    event.listen(engine, "connect", _configure_sqlite)
    return engine


def upgrade_schema(engine: Engine) -> None:
    """Apply the missing Alembic migrations (creates the tables on a new database)."""
    config = Config(ALEMBIC_INI)
    with engine.begin() as connection:
        config.attributes["connection"] = connection  # picked up by migrations/env.py
        command.upgrade(config, "head")


def _configure_sqlite(connection: SQLiteConnection, _connection_record: Any) -> None:
    """Run on every new connection: SQLite forgets these settings when a connection closes."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")  # off by default: no cascade, no FK check
    cursor.execute("PRAGMA journal_mode=WAL")  # readers do not block on a writer
    cursor.close()
