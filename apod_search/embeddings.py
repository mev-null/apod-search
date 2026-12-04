"""FastAPI wiring of the embedder (interim: moves to entrypoints/dependencies.py).

Both the write path (POST /pictures) and the read path (/search) receive the embedder through
``Depends(get_embedder)``, so they always use the same model, and tests can replace it with
``app.dependency_overrides[get_embedder]``.
"""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from apod_search.adapters.embeddings import FastEmbedEmbedder
from apod_search.config import settings
from apod_search.service_layer.ports import Embedder


@lru_cache
def get_embedder() -> Embedder:
    """FastAPI dependency returning one embedder per process."""
    return FastEmbedEmbedder(settings.EMBEDDING_MODEL)


EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
