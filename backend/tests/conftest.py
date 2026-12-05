"""Settings and fixtures shared by every test.

The database fixtures are not autouse: ``tests/e2e`` and ``tests/integration`` request
``empty_database`` from their own conftest, so ``tests/unit`` runs without PostgreSQL.

Locally the database is ``docker compose up -d db`` and, if needed,
``TEST_DATABASE_URL=postgresql://apod:apod@localhost:5432/apod_test uv run pytest``; CI uses the
``pgvector/pgvector:pg16`` service container. The database named in the URL is created on first
run if it does not exist.

The embedding model is never loaded here. ``get_embedder`` (apod_search.entrypoints.dependencies)
is overridden with a deterministic offline fake, so the tests exercise ordering, idempotency and
dimension handling without a model download. The single test that loads the real model is
marked ``slow``.

Environment variables are set *before* ``apod_search.*`` is imported because settings are read
at import time; every ``apod_search`` import below therefore happens inside fixtures.
"""

from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator, Sequence
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from sqlalchemy import text

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://apod:apod@localhost:5432/apod_test")
DIM = 384
ROOT = Path(__file__).resolve().parent.parent

os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("EMBEDDING_DIM", str(DIM))


class FakeEmbedder:
    """Deterministic stand-in for the real model.

    Identical texts (modulo case/whitespace) map to identical unit vectors; different texts map
    to pseudo-random unit vectors whose cosine similarity is ~0. That is exactly what the search
    tests need: an exact-text query must come back first with score ~1, everything else far below.
    """

    model_name = "fake-embedder"
    dimension = DIM

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._one(text)

    @staticmethod
    def _one(text_: str) -> list[float]:
        seed = hashlib.sha256(" ".join(text_.lower().split()).encode()).digest()
        vals: list[float] = []
        counter = 0
        while len(vals) < DIM:
            block = hashlib.sha256(seed + counter.to_bytes(2, "big")).digest()
            vals.extend((b / 127.5) - 1.0 for b in block)
            counter += 1
        vals = vals[:DIM]
        norm = math.sqrt(sum(v * v for v in vals)) or 1.0
        return [v / norm for v in vals]


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()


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


@pytest.fixture(scope="session")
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


@pytest.fixture
async def empty_database(migrated_database: None) -> AsyncIterator[None]:
    """An empty table; the engine is disposed afterwards so no connection outlives the loop.

    (asyncpg connections are bound to the event loop that created them.)
    """
    from apod_search.adapters.database import engine

    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE astronomy_pictures, embedding_metadata"))
    yield
    await engine.dispose()
