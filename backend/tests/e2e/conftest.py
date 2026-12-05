"""Fixtures for the HTTP contract suite, which runs against a real PostgreSQL with pgvector."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient

from apod_search.domain.model import AstronomyPicture, PictureDraft
from tests.conftest import FakeEmbedder


@pytest.fixture(autouse=True)
def _empty_database(empty_database: None) -> None:
    """Every contract test starts from an empty table."""


@pytest.fixture
async def client(fake_embedder: FakeEmbedder) -> AsyncIterator[AsyncClient]:
    """ASGI client with the embedding dependency stubbed. Lifespan is intentionally not run."""
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_embedder, get_search_min_score

    app.dependency_overrides[get_embedder] = lambda: fake_embedder
    # FakeEmbedder scores unrelated texts near 0; keep them so ranking and paging can be tested.
    app.dependency_overrides[get_search_min_score] = lambda: -1.0
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c
    finally:
        app.dependency_overrides.clear()


Seed = Callable[[Sequence[PictureDraft]], Awaitable[list[AstronomyPicture]]]


@pytest.fixture
def seed(fake_embedder: FakeEmbedder) -> Seed:
    """Stores pictures through the upsert use case, with the same fake embedder as ``client``."""
    from apod_search.adapters.database import session_factory
    from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
    from apod_search.service_layer import services

    async def _seed(drafts: Sequence[PictureDraft]) -> list[AstronomyPicture]:
        uow = SqlAlchemyUnitOfWork(session_factory)
        return await services.upsert_pictures(drafts, uow, fake_embedder)

    return _seed


def picture(published_on: str, title: str, explanation: str | None = None) -> PictureDraft:
    return PictureDraft(
        published_on=date.fromisoformat(published_on),
        title=title,
        explanation=explanation or f"{title} — description",
        image_url=f"https://apod.nasa.gov/apod/image/{published_on.replace('-', '')}.jpg",
    )


def as_json(picture: AstronomyPicture) -> dict[str, str]:
    """``picture`` as the API returns it."""
    return {
        "id": str(picture.id),
        "title": picture.title,
        "explanation": picture.explanation,
        "imageUrl": picture.image_url,
        "publishedOn": picture.published_on.isoformat(),
    }
