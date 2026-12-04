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

from apod_search.domain.model import AstronomyPicture, PictureDraft
from apod_search.service_layer.errors import PictureSourceUnavailableError


class FakePictureRepository:
    def __init__(
        self, pictures: Sequence[AstronomyPicture] = (), fail_with: Exception | None = None
    ):
        self.rows: dict[UUID, AstronomyPicture] = {p.id: p for p in pictures}
        self.fail_with = fail_with

    async def upsert_many(self, pictures: Sequence[AstronomyPicture]) -> list[AstronomyPicture]:
        self._maybe_fail()
        if len({p.published_on for p in pictures}) != len(pictures):
            raise ValueError("published_on must be unique within one upsert")
        by_day = {p.published_on: p for p in self.rows.values()}
        stored = []
        for picture in pictures:
            existing = by_day.get(picture.published_on)
            row = picture if existing is None else replace(picture, id=existing.id)
            self.rows[row.id] = row
            stored.append(row)
        return stored

    async def find_nearest(
        self, embedding: Sequence[float], limit: int
    ) -> list[tuple[AstronomyPicture, float]]:
        self._maybe_fail()
        scored = [(p, _cosine_distance(p.embedding, embedding)) for p in self.rows.values()]
        return sorted(scored, key=lambda pair: pair[1])[:limit]

    async def list_recent(self, limit: int, offset: int) -> list[AstronomyPicture]:
        self._maybe_fail()
        ordered = sorted(self.rows.values(), key=lambda p: p.published_on, reverse=True)
        return ordered[offset : offset + limit]

    async def get(self, picture_id: UUID) -> AstronomyPicture | None:
        self._maybe_fail()
        return self.rows.get(picture_id)

    async def delete(self, picture_id: UUID) -> bool:
        self._maybe_fail()
        return self.rows.pop(picture_id, None) is not None

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with


class FakeUnitOfWork:
    """Records commits and rollbacks; leaving without commit() restores the repository."""

    def __init__(self, pictures: FakePictureRepository | None = None) -> None:
        self._pictures = pictures or FakePictureRepository()
        self.commits = 0
        self.rollbacks = 0
        self._snapshot: dict[UUID, AstronomyPicture] = {}
        self._committed = False

    @property
    def pictures(self) -> FakePictureRepository:
        return self._pictures

    async def __aenter__(self) -> Self:
        self._snapshot = dict(self._pictures.rows)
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
        self._snapshot = dict(self._pictures.rows)

    async def rollback(self) -> None:
        self.rollbacks += 1
        self._pictures.rows = dict(self._snapshot)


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
