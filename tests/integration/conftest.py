"""Fixtures for the adapter tests, which run against a real PostgreSQL with pgvector."""

import pytest

from apod_search.adapters.database import session_factory
from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork


@pytest.fixture(autouse=True)
def _empty_database(empty_database: None) -> None:
    """Every adapter test starts from an empty table."""


@pytest.fixture
def uow() -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(session_factory)
