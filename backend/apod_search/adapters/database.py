"""Engine, session factory and the translation of connection failures."""

from collections.abc import Iterator
from contextlib import contextmanager

import asyncpg
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from apod_search.config import settings
from apod_search.service_layer.errors import StorageUnavailableError

# echo is off unless DEBUG: otherwise every embedding vector is written to the log.
engine = create_async_engine(
    settings.async_database_url,
    connect_args=settings.async_connect_args,
    echo=settings.DEBUG,
    pool_pre_ping=True,
)

session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)

# Connection failures reach us unwrapped from the driver at connect time (OSError for refused or
# timed-out connections, asyncpg.PostgresError for e.g. a bad password or a missing database),
# and as SQLAlchemy errors once a connection drops.
_UNAVAILABLE = (OSError, asyncpg.PostgresError, OperationalError, InterfaceError)


@contextmanager
def storage_errors() -> Iterator[None]:
    """Re-raise database unavailability as ``StorageUnavailableError``."""
    try:
        yield
    except _UNAVAILABLE as e:
        raise StorageUnavailableError("database is unavailable") from e
