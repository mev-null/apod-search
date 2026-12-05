"""In-memory implementations of the ports for service-layer tests.

They conform to the Protocols structurally, as the adapters do; pyright checks that where they
are passed to the services.
"""

import math
from collections.abc import AsyncIterator, Sequence
from dataclasses import replace
from datetime import date
from types import TracebackType
from typing import Self
from uuid import UUID

from apod_search.domain.model import (
    AstronomyPicture,
    EmbeddedPicture,
    EmbeddingMetadata,
    PictureDraft,
    SearchPosition,
)
from apod_search.service_layer.errors import PictureSourceUnavailableError


class FakePictureRepository:
    """Keeps each picture with its vector, as the table does."""

    def __init__(
        self,
        pictures: Sequence[EmbeddedPicture] = (),
        fail_with: Exception | None = None,
        dimension: int = 384,
    ):
        self.rows: dict[UUID, EmbeddedPicture] = {p.picture.id: p for p in pictures}
        self.fail_with = fail_with
        self.dimension = dimension

    async def count(self) -> int:
        self._maybe_fail()
        return len(self.rows)

    async def embedding_dimension(self) -> int:
        self._maybe_fail()
        return self.dimension

    async def upsert(self, pictures: Sequence[EmbeddedPicture]) -> list[AstronomyPicture]:
        self._maybe_fail()
        if len({p.picture.published_on for p in pictures}) != len(pictures):
            raise ValueError("published_on must be unique within one upsert")
        by_day = {row.picture.published_on: row.picture for row in self.rows.values()}
        stored = []
        for embedded in pictures:
            existing = by_day.get(embedded.picture.published_on)
            picture = embedded.picture
            if existing is not None:
                picture = replace(picture, id=existing.id)
            self.rows[picture.id] = EmbeddedPicture(picture, embedded.embedding)
            stored.append(picture)
        return stored

    async def search(
        self, embedding: Sequence[float], limit: int, after: SearchPosition | None
    ) -> list[tuple[AstronomyPicture, float]]:
        self._maybe_fail()
        scored = sorted(
            ((r.picture, _cosine_distance(r.embedding, embedding)) for r in self.rows.values()),
            key=lambda pair: (pair[1], pair[0].id),
        )
        if after is not None:
            scored = [(p, d) for p, d in scored if (d, p.id) > (after.distance, after.picture_id)]
        return scored[:limit]

    async def list(self, limit: int, before: date | None) -> list[AstronomyPicture]:
        self._maybe_fail()
        pictures = [r.picture for r in self.rows.values()]
        pictures = [p for p in pictures if before is None or p.published_on < before]
        return sorted(pictures, key=lambda p: p.published_on, reverse=True)[:limit]

    async def get(self, picture_id: UUID) -> AstronomyPicture | None:
        self._maybe_fail()
        row = self.rows.get(picture_id)
        return None if row is None else row.picture

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with


class FakeEmbeddingMetadataRepository:
    def __init__(self, metadata: EmbeddingMetadata | None = None) -> None:
        self.metadata = metadata

    async def get(self) -> EmbeddingMetadata | None:
        return self.metadata

    async def save(self, metadata: EmbeddingMetadata) -> None:
        self.metadata = metadata


class FakeUnitOfWork:
    """Records commits and rollbacks; leaving without commit() restores the repositories."""

    def __init__(
        self,
        pictures: FakePictureRepository | None = None,
        embedding_metadata: EmbeddingMetadata | None = None,
    ) -> None:
        self._pictures = pictures or FakePictureRepository()
        self._embedding_metadata = FakeEmbeddingMetadataRepository(embedding_metadata)
        self.commits = 0
        self.rollbacks = 0
        self._snapshot: tuple[dict[UUID, EmbeddedPicture], EmbeddingMetadata | None] = ({}, None)
        self._committed = False

    @property
    def pictures(self) -> FakePictureRepository:
        return self._pictures

    @property
    def embedding_metadata(self) -> FakeEmbeddingMetadataRepository:
        return self._embedding_metadata

    def _take_snapshot(self) -> None:
        self._snapshot = (dict(self._pictures.rows), self._embedding_metadata.metadata)

    async def __aenter__(self) -> Self:
        self._take_snapshot()
        self._committed = False
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if not self._committed:
            await self.rollback()

    async def commit(self) -> None:
        self.commits += 1
        self._committed = True
        self._take_snapshot()

    async def rollback(self) -> None:
        self.rollbacks += 1
        rows, metadata = self._snapshot
        self._pictures.rows = dict(rows)
        self._embedding_metadata.metadata = metadata


class FakePictureSource:
    """Yields the given pages, then fails if ``fail_after`` is set."""

    def __init__(self, pages: Sequence[list[PictureDraft]], fail_after: bool = False) -> None:
        self._pages = pages
        self._fail_after = fail_after
        self.requested: list[tuple[date, date]] = []

    async def pages(self, start: date, end: date) -> AsyncIterator[list[PictureDraft]]:
        self.requested.append((start, end))
        for page in self._pages:
            yield page
        if self._fail_after:
            raise PictureSourceUnavailableError("source failed")


def _cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return 1.0 - dot / norm if norm else 1.0
