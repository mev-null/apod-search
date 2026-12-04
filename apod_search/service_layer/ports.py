"""Ports: what the service layer needs from the outside world, declared as Protocols."""

from collections.abc import AsyncIterator, Sequence
from datetime import date
from types import TracebackType
from typing import Protocol, Self
from uuid import UUID

from apod_search.domain.model import (
    AstronomyPicture,
    EmbeddedPicture,
    EmbeddingMetadata,
    PictureDraft,
    SearchPosition,
)


class PictureRepository(Protocol):
    async def upsert(self, pictures: Sequence[EmbeddedPicture]) -> list[AstronomyPicture]:
        """Insert or update keyed on ``published_on``; an existing row keeps its ``id``."""
        ...

    async def search(
        self, embedding: Sequence[float], limit: int, after: SearchPosition | None
    ) -> list[tuple[AstronomyPicture, float]]:
        """Pictures with their cosine distance to ``embedding``, nearest first.

        Equal distances are ordered by picture id; only pictures after ``after`` if set.
        """
        ...

    async def list(self, limit: int, before: date | None) -> list[AstronomyPicture]:
        """Pictures ordered newest ``published_on`` first, only those before ``before`` if set."""
        ...

    async def get(self, picture_id: UUID) -> AstronomyPicture | None: ...

    async def count(self) -> int: ...

    async def embedding_dimension(self) -> int:
        """The dimension of the vectors the storage holds."""
        ...


class EmbeddingMetadataRepository(Protocol):
    async def get(self) -> EmbeddingMetadata | None:
        """The metadata of the stored vectors; None before any is saved."""
        ...

    async def save(self, metadata: EmbeddingMetadata) -> None: ...


class UnitOfWork(Protocol):
    """One transaction. Leaving ``async with`` without ``commit()`` discards the changes."""

    @property
    def pictures(self) -> PictureRepository: ...

    @property
    def embedding_metadata(self) -> EmbeddingMetadataRepository: ...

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
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """One unit-length vector per document to be searched, in order."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """The unit-length vector of a search query."""
        ...


class PictureSource(Protocol):
    def pages(self, start: date, end: date) -> AsyncIterator[list[PictureDraft]]:
        """The drafts published from ``start`` to ``end``, one page at a time.

        Raises ``PictureSourceUnavailableError`` when a page cannot be read.
        """
        ...
