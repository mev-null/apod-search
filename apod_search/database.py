from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from apod_search.adapters.database import session_factory


async def get_async_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding one session per request."""
    async with session_factory() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_async_db)]
