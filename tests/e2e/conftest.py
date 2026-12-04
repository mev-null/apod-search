"""Fixtures for the HTTP contract suite, which runs against a real PostgreSQL with pgvector.

* CI: the ``pgvector/pgvector:pg16`` service container (see .github/workflows/ci.yml).
* Locally: ``docker compose up -d db`` and, if needed,
  ``TEST_DATABASE_URL=postgresql://apod:apod@localhost:5432/apod_test uv run pytest``.
  The database named in the URL is created on first run if it does not exist.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from tests.conftest import TEST_DB_URL, FakeEmbedder

ROOT = Path(__file__).resolve().parents[2]


def _ensure_database_exists(url: str) -> None:
    """Create the test database if it is missing (connects to the maintenance DB)."""
    import psycopg2
    from psycopg2 import sql

    parts = urlsplit(url)
    dbname = parts.path.lstrip("/")
    admin_url = urlunsplit(parts._replace(path="/postgres"))
    conn = psycopg2.connect(admin_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname)))
    finally:
        conn.close()


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    """Apply alembic migrations once per session against TEST_DATABASE_URL."""
    _ensure_database_exists(TEST_DB_URL)
    env = {**os.environ, "DATABASE_URL": TEST_DB_URL}
    subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(ROOT / "apod_search" / "alembic.ini"),
            "upgrade",
            "head",
        ],
        check=True,
        cwd=ROOT,
        env=env,
    )
    yield


@pytest.fixture(autouse=True)
async def clean_tables() -> AsyncIterator[None]:
    """Start every test from an empty table; dispose the engine so no connection outlives the loop.

    (asyncpg connections are bound to the event loop that created them.)
    """
    from apod_search.database import engine

    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE astronomy_pictures"))
    yield
    await engine.dispose()


@pytest.fixture
async def client(fake_embedder: FakeEmbedder) -> AsyncIterator[AsyncClient]:
    """ASGI client with the embedding dependency stubbed. Lifespan is intentionally not run."""
    from apod_search.embeddings import get_embedder
    from apod_search.main import app

    app.dependency_overrides[get_embedder] = lambda: fake_embedder
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def picture(published_on: str, title: str, explanation: str | None = None) -> dict[str, str]:
    """Build a valid POST /pictures item."""
    return {
        "title": title,
        "explanation": explanation or f"{title} — description",
        "image_url": f"https://apod.nasa.gov/apod/image/{published_on.replace('-', '')}.jpg",
        "published_on": published_on,
    }
