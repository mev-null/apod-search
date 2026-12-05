"""apod_search.adapters.embeddings (issue #7) and a sanity check of the test double."""

import asyncio
import math
import threading
import time

import numpy as np
import pytest

from tests.conftest import DIM, FakeEmbedder


def _norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_normalize_returns_unit_vector() -> None:
    from apod_search.adapters.embeddings import normalize

    assert normalize([3.0, 4.0]) == pytest.approx([0.6, 0.8])
    assert normalize([0.0, 0.0]) == [0.0, 0.0], "zero vector must not divide by zero"


async def test_fake_embedder_is_deterministic_and_normalised() -> None:
    e = FakeEmbedder()
    a1, a2, b = await e.embed_documents(["Spiral Galaxy", "spiral   galaxy", "aurora"])
    assert await e.embed_query("spiral galaxy") == a1
    assert a1 == a2
    assert len(a1) == DIM
    assert _norm(a1) == pytest.approx(1.0)
    assert abs(_cos(a1, b)) < 0.5


@pytest.mark.slow
async def test_real_model_matches_configured_dimension() -> None:
    """Downloads ~70 MB on first run. Guards against changing the model without a migration."""
    from apod_search.adapters.embeddings import FastEmbedEmbedder
    from apod_search.config import settings

    e = FastEmbedEmbedder(settings.EMBEDDING_MODEL, settings.EMBEDDING_QUERY_PREFIX)
    (doc,) = await e.embed_documents(["Saturn's Rings\n\nSaturn's rings photographed in infrared"])
    query = await e.embed_query("rings of Saturn")
    assert e.dimension == settings.EMBEDDING_DIM == len(doc) == len(query) == 384
    assert _norm(doc) == pytest.approx(1.0, abs=1e-3)
    assert _norm(query) == pytest.approx(1.0, abs=1e-3)


def test_unloadable_model_raises_embedding_unavailable() -> None:
    from apod_search.adapters.embeddings import FastEmbedEmbedder
    from apod_search.service_layer.errors import EmbeddingUnavailableError

    with pytest.raises(EmbeddingUnavailableError):
        FastEmbedEmbedder("no-such-org/no-such-model")


class _SlowModel:
    """Stands in for fastembed.TextEmbedding: records how many calls run at once."""

    embedding_size = 2
    running = 0
    peak = 0
    lock = threading.Lock()

    def __init__(self, model_name: str) -> None:
        pass

    def embed(self, texts: list[str]):
        cls = type(self)
        with cls.lock:
            cls.running += 1
            cls.peak = max(cls.peak, cls.running)
        time.sleep(0.05)
        with cls.lock:
            cls.running -= 1
        return [np.array([1.0, 0.0]) for _ in texts]


async def test_at_most_concurrency_calls_run_the_model_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import fastembed

    from apod_search.adapters.embeddings import FastEmbedEmbedder

    monkeypatch.setattr(fastembed, "TextEmbedding", _SlowModel)
    e = FastEmbedEmbedder("slow", concurrency=2)
    await asyncio.gather(*(e.embed_query(f"q{i}") for i in range(8)))
    assert _SlowModel.peak == 2


def test_concurrency_must_be_positive() -> None:
    from apod_search.adapters.embeddings import FastEmbedEmbedder

    with pytest.raises(ValueError):
        FastEmbedEmbedder("any", concurrency=0)
