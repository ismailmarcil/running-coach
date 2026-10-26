"""Alembic environment: how the migrations connect to the database.

Two ways in:
- `uv run alembic ...` (developer command line): connects to the database from the settings;
- `upgrade_schema(engine)`, called by `coach process`: reuses the connection it passes.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from coach.config import Settings
from coach.db.engine import make_engine
from coach.db.tables import Base

config = context.config
target_metadata = Base.metadata  # what `alembic revision --autogenerate` compares the db with


def run_migrations(connection: Connection) -> None:
    # render_as_batch: SQLite cannot ALTER most things, so Alembic rebuilds the table instead.
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


app_connection = config.attributes.get("connection")
if app_connection is not None:
    run_migrations(app_connection)  # from upgrade_schema: leave the app's logging untouched
else:
    if config.config_file_name is not None:
        fileConfig(config.config_file_name)  # INFO lines when run from the alembic command
    with make_engine(Settings().db_path).connect() as connection:
        run_migrations(connection)
