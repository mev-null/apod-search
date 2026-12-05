"""UnitOfWork on an SQLAlchemy async session."""

from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apod_search.adapters.database import storage_errors
from apod_search.adapters.repository import (
    SqlAlchemyEmbeddingMetadataRepository,
    SqlAlchemyPictureRepository,
)


class SqlAlchemyUnitOfWork:
    """Opens a session on ``async with`` and closes it on exit.

    Closing ends the transaction, so anything not committed is rolled back, on success and on
    error alike.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None
        self._pictures: SqlAlchemyPictureRepository | None = None
        self._embedding_metadata: SqlAlchemyEmbeddingMetadataRepository | None = None

    @property
    def pictures(self) -> SqlAlchemyPictureRepository:
        if self._pictures is None:
            raise RuntimeError("use the unit of work inside 'async with'")
        return self._pictures

    @property
    def embedding_metadata(self) -> SqlAlchemyEmbeddingMetadataRepository:
        if self._embedding_metadata is None:
            raise RuntimeError("use the unit of work inside 'async with'")
        return self._embedding_metadata

    async def __aenter__(self) -> Self:
        self._session = self._session_factory()
        self._pictures = SqlAlchemyPictureRepository(self._session)
        self._embedding_metadata = SqlAlchemyEmbeddingMetadataRepository(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        session, self._session = self._session, None
        self._pictures = self._embedding_metadata = None
        if session is not None:
            with storage_errors():
                await session.close()

    async def commit(self) -> None:
        with storage_errors():
            await self._require_session().commit()

    async def rollback(self) -> None:
        with storage_errors():
            await self._require_session().rollback()

    def _require_session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("use the unit of work inside 'async with'")
        return self._session
