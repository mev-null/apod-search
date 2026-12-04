"""Fixtures for the HTTP contract suite, which runs against a real PostgreSQL with pgvector."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import TEST_API_KEY, FakeEmbedder


@pytest.fixture(autouse=True)
def _empty_database(empty_database: None) -> None:
    """Every contract test starts from an empty table."""


async def _asgi_client(
    fake_embedder: FakeEmbedder, headers: dict[str, str]
) -> AsyncIterator[AsyncClient]:
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_embedder

    app.dependency_overrides[get_embedder] = lambda: fake_embedder
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", headers=headers) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
async def client(fake_embedder: FakeEmbedder) -> AsyncIterator[AsyncClient]:
    """An administrator's ASGI client (sends the API key), embedding stubbed, lifespan not run."""
    async for c in _asgi_client(fake_embedder, {"X-API-Key": TEST_API_KEY}):
        yield c


@pytest.fixture
async def anonymous_client(fake_embedder: FakeEmbedder) -> AsyncIterator[AsyncClient]:
    """The same client without an API key."""
    async for c in _asgi_client(fake_embedder, {}):
        yield c


def picture(published_on: str, title: str, explanation: str | None = None) -> dict[str, str]:
    """Build a valid POST /pictures item."""
    return {
        "title": title,
        "explanation": explanation or f"{title} — description",
        "image_url": f"https://apod.nasa.gov/apod/image/{published_on.replace('-', '')}.jpg",
        "published_on": published_on,
    }
