from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from apod_search.config import settings

# echo is off unless DEBUG: otherwise every embedding vector is written to the log.
engine = create_async_engine(settings.async_database_url, echo=settings.DEBUG, pool_pre_ping=True)

async_session = async_sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,  # keep ORM objects usable after commit
)

# Base class for SQLAlchemy ORM models.
Base = declarative_base()


async def get_async_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding one session per request."""
    async with async_session() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_async_db)]
