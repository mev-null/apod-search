"""Fixtures for the HTTP contract suite, which runs against a real PostgreSQL with pgvector."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import FakeEmbedder


@pytest.fixture(autouse=True)
def _empty_database(empty_database: None) -> None:
    """Every contract test starts from an empty table."""


@pytest.fixture
async def client(fake_embedder: FakeEmbedder) -> AsyncIterator[AsyncClient]:
    """ASGI client with the embedding dependency stubbed. Lifespan is intentionally not run."""
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_embedder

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
