"""Ports: what the service layer needs from the outside world, declared as Protocols."""

from collections.abc import AsyncIterator, Sequence
from datetime import date
from types import TracebackType
from typing import Protocol, Self
from uuid import UUID

from apod_search.domain.model import AstronomyPicture, PictureDraft


class PictureRepository(Protocol):
    async def upsert_many(self, pictures: Sequence[AstronomyPicture]) -> list[AstronomyPicture]:
        """Insert or update keyed on ``published_on``; an existing row keeps its ``id``."""
        ...

    async def find_nearest(
        self, embedding: Sequence[float], limit: int
    ) -> list[tuple[AstronomyPicture, float]]:
        """Pictures with their cosine distance to ``embedding``, nearest first."""
        ...

    async def list_recent(self, limit: int, offset: int) -> list[AstronomyPicture]:
        """Pictures ordered newest ``published_on`` first."""
        ...

    async def get(self, picture_id: UUID) -> AstronomyPicture | None: ...

    async def delete(self, picture_id: UUID) -> bool:
        """``False`` when the picture does not exist."""
        ...


class UnitOfWork(Protocol):
    """One transaction. Leaving ``async with`` without ``commit()`` discards the changes."""

    @property
    def pictures(self) -> PictureRepository: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class Embedder(Protocol):
    @property
    def dimension(self) -> int: ...

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One unit-length vector per text, in order."""
        ...


class PictureSource(Protocol):
    def pages(self, start: date, end: date) -> AsyncIterator[list[PictureDraft]]:
        """The drafts published from ``start`` to ``end``, one page at a time.

        Raises ``PictureSourceUnavailableError`` when a page cannot be read.
        """
        ...
