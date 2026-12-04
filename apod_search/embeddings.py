"""Text embedding: the single place where the model is obtained.

Both the write path (POST /pictures) and the read path (/search) receive the embedder through
``Depends(get_embedder)``, so they always use the same model, and tests can replace it with
``app.dependency_overrides[get_embedder]``.
"""

import math
from functools import lru_cache
from typing import Annotated, Protocol

from fastapi import Depends

from apod_search.config import settings


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def normalize(vec: list[float]) -> list[float]:
    """L2-normalise ``vec``; cosine distance assumes unit vectors.

    A zero vector is returned unchanged rather than divided by zero.
    """
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return list(vec)
    return [x / norm for x in vec]


class FastEmbedEmbedder:
    """fastembed (ONNX runtime, CPU) wrapper.

    Constructing it loads the model, downloading it (~90 MB) on first use.
    """

    def __init__(self, model_name: str | None = None) -> None:
        from fastembed import TextEmbedding  # deferred: importing onnxruntime is slow

        self.model_name = model_name or settings.EMBEDDING_MODEL
        self._model = TextEmbedding(model_name=self.model_name)
        self.dim: int = self._model.embedding_size

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Synchronous and CPU-bound: call it via ``run_in_threadpool`` from async code."""
        return [normalize(v.tolist()) for v in self._model.embed(texts)]


@lru_cache
def get_embedder() -> Embedder:
    """FastAPI dependency returning one embedder per process."""
    return FastEmbedEmbedder()


EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
