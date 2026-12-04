"""Composition root: the only place where concrete adapters are created and injected.

Tests replace them with ``app.dependency_overrides[get_embedder]`` (or ``get_unit_of_work``).
"""

import secrets
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from apod_search.adapters.database import session_factory
from apod_search.adapters.embeddings import FastEmbedEmbedder
from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
from apod_search.config import settings
from apod_search.service_layer.ports import Embedder, UnitOfWork


def get_unit_of_work() -> UnitOfWork:
    """One unit of work per request, not yet entered; the services open and close it."""
    return SqlAlchemyUnitOfWork(session_factory)


@lru_cache
def get_embedder() -> Embedder:
    """One embedder per process, so writes and searches always use the same model."""
    return FastEmbedEmbedder(settings.EMBEDDING_MODEL)


async def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Guard for write endpoints.

    When ``settings.API_KEY`` is empty (local development) every request passes; otherwise the
    ``X-API-Key`` header must match it (compared in constant time).
    """
    expected = settings.API_KEY
    if not expected:
        return
    if x_api_key is None or not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing X-API-Key",
            headers={"WWW-Authenticate": "APIKey"},
        )


UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_unit_of_work)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
