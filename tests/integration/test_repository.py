"""SqlAlchemyPictureRepository and SqlAlchemyUnitOfWork against PostgreSQL + pgvector."""

from dataclasses import replace
from datetime import date
from uuid import uuid4

import pytest

from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
from apod_search.domain.model import AstronomyPicture, EmbeddingMetadata, SearchPosition
from tests.conftest import FakeEmbedder

_embed = FakeEmbedder._one


def picture(day: int, title: str, text: str | None = None) -> AstronomyPicture:
    text = text or f"{title} explanation"
    return AstronomyPicture(
        id=uuid4(),
        published_on=date(2025, 1, day),
        title=title,
        explanation=text,
        image_url=f"https://example.invalid/{day}.jpg",
        embedding=_embed(text),
    )


async def test_upsert_inserts_and_converts_round_trip(uow: SqlAlchemyUnitOfWork) -> None:
    original = picture(1, "M31")
    async with uow:
        (stored,) = await uow.pictures.upsert([original])
        await uow.commit()
    async with uow:
        fetched = await uow.pictures.get(original.id)
    assert stored.id == original.id
    assert fetched is not None
    assert (fetched.published_on, fetched.title, fetched.explanation, fetched.image_url) == (
        original.published_on,
        original.title,
        original.explanation,
        original.image_url,
    )
    assert isinstance(fetched.embedding, list)
    assert fetched.embedding == pytest.approx(original.embedding, abs=1e-6)


async def test_upsert_on_same_day_updates_and_keeps_id(uow: SqlAlchemyUnitOfWork) -> None:
    first = picture(1, "old")
    async with uow:
        await uow.pictures.upsert([first])
        await uow.commit()
    async with uow:
        (updated,) = await uow.pictures.upsert([picture(1, "new")])
        await uow.commit()
    async with uow:
        pictures = await uow.pictures.list(limit=10, before=None)
    assert updated.id == first.id
    assert [(p.id, p.title) for p in pictures] == [(first.id, "new")]


async def test_upsert_rejects_duplicate_days_in_one_call(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        with pytest.raises(ValueError):
            await uow.pictures.upsert([picture(1, "a"), picture(1, "b")])


async def test_search_orders_by_cosine_distance(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert(
            [picture(1, "a", "spiral galaxy"), picture(2, "b", "aurora"), picture(3, "c", "comet")]
        )
        await uow.commit()
    async with uow:
        nearest = await uow.pictures.search(_embed("aurora"), limit=2, after=None)
    assert len(nearest) == 2
    (best, best_distance), (_, second_distance) = nearest
    assert best.title == "b"
    assert best_distance == pytest.approx(0.0, abs=1e-5)
    assert second_distance > best_distance


async def test_list_orders_newest_first_and_starts_before_a_day(
    uow: SqlAlchemyUnitOfWork,
) -> None:
    async with uow:
        await uow.pictures.upsert([picture(d, f"day {d}") for d in (2, 4, 3, 1)])
        await uow.commit()
    async with uow:
        first = await uow.pictures.list(limit=2, before=None)
        rest = await uow.pictures.list(limit=2, before=first[-1].published_on)
    assert [p.title for p in first] == ["day 4", "day 3"]
    assert [p.title for p in rest] == ["day 2", "day 1"]


async def test_search_continues_after_a_position(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert([picture(d, f"day {d}") for d in (1, 2, 3)])
        await uow.commit()
    async with uow:
        all_hits = await uow.pictures.search(_embed("day 1"), limit=3, after=None)
        first, distance = all_hits[0]
        tail = await uow.pictures.search(
            _embed("day 1"), limit=3, after=SearchPosition(distance, first.id)
        )
    assert [p.id for p, _ in tail] == [p.id for p, _ in all_hits[1:]]


async def test_search_orders_equal_distances_by_id(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert([picture(d, f"day {d}", "same text") for d in (1, 2, 3)])
        await uow.commit()
    async with uow:
        hits = await uow.pictures.search(_embed("same text"), limit=3, after=None)
        first, distance = hits[0]
        rest = await uow.pictures.search(
            _embed("same text"), limit=3, after=SearchPosition(distance, first.id)
        )
    assert [p.id for p, _ in hits] == sorted(p.id for p, _ in hits)
    assert [p.id for p, _ in rest] == [p.id for p, _ in hits[1:]]


async def test_count_and_embedding_dimension(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert([picture(d, f"day {d}") for d in (1, 2)])
        await uow.commit()
    async with uow:
        assert await uow.pictures.count() == 2
        assert await uow.pictures.embedding_dimension() == 384


async def test_upsert_of_a_stored_picture_replaces_its_vector(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        (original,) = await uow.pictures.upsert([picture(1, "a", "old text")])
        await uow.commit()
    async with uow:
        await uow.pictures.upsert([replace(original, embedding=_embed("new text"))])
        await uow.commit()
    async with uow:
        fetched = await uow.pictures.get(original.id)
    assert fetched is not None
    assert fetched.embedding == pytest.approx(_embed("new text"), abs=1e-6)


async def test_embedding_metadata_is_saved_once_and_replaced(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        assert await uow.embedding_metadata.get() is None
        await uow.embedding_metadata.save(EmbeddingMetadata("model-a", 384, 1))
        await uow.commit()
    async with uow:
        await uow.embedding_metadata.save(EmbeddingMetadata("model-b", 384, 2))
        await uow.commit()
    async with uow:
        assert await uow.embedding_metadata.get() == EmbeddingMetadata("model-b", 384, 2)
