"""Embedder on fastembed (ONNX runtime, CPU)."""

import asyncio
import math
from collections.abc import Sequence

from apod_search.service_layer.errors import EmbeddingUnavailableError


def normalize(vec: list[float]) -> list[float]:
    """L2-normalise ``vec``; cosine distance assumes unit vectors.

    A zero vector is returned unchanged rather than divided by zero.
    """
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return list(vec)
    return [x / norm for x in vec]


class FastEmbedEmbedder:
    """Constructing it loads the model, downloading it (~70 MB) on first use.

    At most ``concurrency`` calls run the model at once; the others wait their turn. The model
    already spreads one call over the CPU cores, so calls run side by side only compete for them.
    """

    def __init__(self, model_name: str, query_prefix: str = "", concurrency: int = 2) -> None:
        if concurrency < 1:
            raise ValueError("concurrency must be at least 1")
        from fastembed import TextEmbedding  # deferred: importing onnxruntime is slow

        try:
            self._model = TextEmbedding(model_name=model_name)
        except Exception as e:
            raise EmbeddingUnavailableError(f"cannot load embedding model {model_name!r}") from e
        self.model_name = model_name
        self._query_prefix = query_prefix
        self._slots = asyncio.Semaphore(concurrency)
        self._dimension: int = self._model.embedding_size

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._embed(list(texts))

    async def embed_query(self, text: str) -> list[float]:
        """Prepends the model's query instruction, as asymmetric retrieval models expect."""
        (vector,) = await self._embed([self._query_prefix + text])
        return vector

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        """Runs the CPU-bound model in a worker thread so the event loop stays free."""
        try:
            async with self._slots:
                return await asyncio.to_thread(self._embed_sync, texts)
        except Exception as e:
            raise EmbeddingUnavailableError("embedding failed") from e

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        return [normalize(v.tolist()) for v in self._model.embed(texts)]
