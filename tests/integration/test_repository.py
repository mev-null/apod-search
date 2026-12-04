"""SqlAlchemyPictureRepository and SqlAlchemyUnitOfWork against PostgreSQL + pgvector."""

from datetime import date
from uuid import uuid4

import pytest

from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
from apod_search.domain.model import AstronomyPicture
from apod_search.service_layer.errors import StorageUnavailableError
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
        (stored,) = await uow.pictures.upsert_many([original])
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
        await uow.pictures.upsert_many([first])
        await uow.commit()
    async with uow:
        (updated,) = await uow.pictures.upsert_many([picture(1, "new")])
        await uow.commit()
    async with uow:
        pictures = await uow.pictures.list_recent(limit=10, offset=0)
    assert updated.id == first.id
    assert [(p.id, p.title) for p in pictures] == [(first.id, "new")]


async def test_upsert_rejects_duplicate_days_in_one_call(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        with pytest.raises(ValueError):
            await uow.pictures.upsert_many([picture(1, "a"), picture(1, "b")])


async def test_find_nearest_orders_by_cosine_distance(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert_many(
            [picture(1, "a", "spiral galaxy"), picture(2, "b", "aurora"), picture(3, "c", "comet")]
        )
        await uow.commit()
    async with uow:
        nearest = await uow.pictures.find_nearest(_embed("aurora"), limit=2)
    assert len(nearest) == 2
    (best, best_distance), (_, second_distance) = nearest
    assert best.title == "b"
    assert best_distance == pytest.approx(0.0, abs=1e-5)
    assert second_distance > best_distance


async def test_list_recent_orders_newest_first_and_pages(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert_many([picture(d, f"day {d}") for d in (2, 3, 1)])
        await uow.commit()
    async with uow:
        page = await uow.pictures.list_recent(limit=2, offset=1)
    assert [p.title for p in page] == ["day 2", "day 1"]


async def test_delete_reports_whether_the_picture_existed(uow: SqlAlchemyUnitOfWork) -> None:
    target = picture(1, "x")
    async with uow:
        await uow.pictures.upsert_many([target])
        await uow.commit()
    async with uow:
        assert await uow.pictures.delete(target.id) is True
        assert await uow.pictures.delete(target.id) is False
        await uow.commit()
    async with uow:
        assert await uow.pictures.get(target.id) is None


async def test_leaving_without_commit_rolls_back(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert_many([picture(1, "uncommitted")])
    async with uow:
        assert await uow.pictures.list_recent(limit=10, offset=0) == []


async def test_error_inside_the_unit_of_work_rolls_back(uow: SqlAlchemyUnitOfWork) -> None:
    with pytest.raises(RuntimeError):
        async with uow:
            await uow.pictures.upsert_many([picture(1, "doomed")])
            raise RuntimeError("boom")
    async with uow:
        assert await uow.pictures.list_recent(limit=10, offset=0) == []


async def test_explicit_rollback_discards_changes(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.pictures.upsert_many([picture(1, "discarded")])
        await uow.rollback()
        await uow.pictures.upsert_many([picture(2, "kept")])
        await uow.commit()
    async with uow:
        assert [p.title for p in await uow.pictures.list_recent(limit=10, offset=0)] == ["kept"]


async def test_unreachable_database_raises_storage_unavailable() -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    # Port 1 is reserved and never listens, so the connection is refused immediately.
    engine = create_async_engine("postgresql+asyncpg://apod:apod@127.0.0.1:1/none")
    uow = SqlAlchemyUnitOfWork(async_sessionmaker(bind=engine, expire_on_commit=False))
    try:
        with pytest.raises(StorageUnavailableError):
            async with uow:
                await uow.pictures.list_recent(limit=1, offset=0)
    finally:
        await engine.dispose()
