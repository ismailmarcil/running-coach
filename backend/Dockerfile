# Image of the API (archi.md §17): code and dependencies only, never data nor secrets
# (see .dockerignore). data/ and the Garmin tokens are mounted by docker-compose.yml.

FROM python:3.12-slim

# uv, copied from its official image (same version as in development)
COPY --from=ghcr.io/astral-sh/uv:0.12.22 /uv /usr/local/bin/uv

# Compile .py files at build time: the container may run as a user who cannot write
# __pycache__ next to them. Copy packages into .venv instead of linking to uv's cache.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Dependencies first, in their own layer: rebuilt only when pyproject.toml or uv.lock change,
# not at each code change. --frozen: install exactly uv.lock, fail if it is out of date.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Then the code. alembic.ini and migrations/ stay next to src/: engine.py finds alembic.ini
# from its own path, which works because the project is installed in editable mode.
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
RUN uv sync --frozen --no-dev

# The `coach` command of .venv, without `uv run`
ENV PATH="/app/.venv/bin:$PATH"

# Default command; docker-compose.yml replaces it with sync, process, then serve.
CMD ["coach", "serve", "--host", "0.0.0.0"]
