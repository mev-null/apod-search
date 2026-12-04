"""Composition root: the only place where concrete adapters are created and injected.

Tests replace them with ``app.dependency_overrides[get_embedder]`` (or ``get_unit_of_work``).
"""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from apod_search.adapters.database import session_factory
from apod_search.adapters.embeddings import FastEmbedEmbedder
from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
from apod_search.config import settings
from apod_search.service_layer.ports import Embedder, UnitOfWork


def get_unit_of_work() -> UnitOfWork:
    """A new unit of work for one request."""
    return SqlAlchemyUnitOfWork(session_factory)


@lru_cache
def get_embedder() -> Embedder:
    """One embedder per process, so writes and searches always use the same model."""
    return FastEmbedEmbedder(
        settings.EMBEDDING_MODEL, settings.EMBEDDING_QUERY_PREFIX, settings.EMBEDDING_CONCURRENCY
    )


def get_search_min_score() -> float:
    """The score a search result must exceed to be returned."""
    return settings.SEARCH_MIN_SCORE


UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_unit_of_work)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
SearchMinScoreDep = Annotated[float, Depends(get_search_min_score)]
