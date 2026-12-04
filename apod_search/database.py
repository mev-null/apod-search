"""FastAPI wiring of the unit of work (interim: moves to entrypoints/dependencies.py)."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends

from apod_search.adapters.database import session_factory
from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
from apod_search.service_layer.ports import UnitOfWork


async def get_unit_of_work() -> AsyncIterator[UnitOfWork]:
    """FastAPI dependency: one unit of work per request, not yet entered."""
    yield SqlAlchemyUnitOfWork(session_factory)


UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_unit_of_work)]
