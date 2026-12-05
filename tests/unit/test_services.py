"""Service layer with in-memory fakes: no database, no model."""

from collections.abc import Sequence
from datetime import date
from uuid import uuid4

import pytest

from apod_search.domain.errors import PictureNotFoundError
from apod_search.domain.model import (
    AstronomyPicture,
    EmbeddedPicture,
    EmbeddingMetadata,
    PictureDraft,
)
from apod_search.service_layer import services
from apod_search.service_layer.errors import (
    EmbeddingMismatchError,
    PictureSourceUnavailableError,
    StorageUnavailableError,
)
from tests.conftest import FakeEmbedder
from tests.unit.fakes import FakePictureRepository, FakePictureSource, FakeUnitOfWork

FAKE_METADATA = services.current_embedding_metadata(FakeEmbedder())


class RecordingEmbedder(FakeEmbedder):
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return await super().embed_documents(texts)


def draft(day: int, title: str, explanation: str | None = None) -> PictureDraft:
    return PictureDraft(
        published_on=date(2025, 1, day),
        title=title,
        explanation=explanation or f"{title} explanation",
        image_url=f"https://example.invalid/{day}.jpg",
    )


def stored(day: int, title: str) -> EmbeddedPicture:
    return EmbeddedPicture(
        AstronomyPicture(
            id=uuid4(),
            published_on=date(2025, 1, day),
            title=title,
            explanation=f"{title} explanation",
            image_url=f"https://example.invalid/{day}.jpg",
        ),
        FakeEmbedder._one(f"{title} explanation"),
    )


async def test_upsert_resolves_same_day_duplicates_and_commits() -> None:
    uow, embedder = FakeUnitOfWork(), RecordingEmbedder()
    result = await services.upsert_pictures(
        [draft(1, "first"), draft(2, "other"), draft(1, "second")], uow, embedder
    )
    assert [p.title for p in result] == ["second", "other"]
    assert embedder.calls == [["second\n\nsecond explanation", "other\n\nother explanation"]]
    assert uow.commits == 1
    assert {r.picture.title for r in uow.pictures.rows.values()} == {"second", "other"}


async def test_upsert_keeps_the_id_of_an_existing_day() -> None:
    existing = stored(1, "old")
    uow = FakeUnitOfWork(FakePictureRepository([existing]), FAKE_METADATA)
    (updated,) = await services.upsert_pictures([draft(1, "new")], uow, FakeEmbedder())
    assert updated.id == existing.picture.id
    assert uow.pictures.rows[existing.picture.id].picture.title == "new"


async def test_upsert_of_nothing_neither_embeds_nor_opens_a_transaction() -> None:
    uow, embedder = FakeUnitOfWork(), RecordingEmbedder()
    assert await services.upsert_pictures([], uow, embedder) == []
    assert embedder.calls == []
    assert (uow.commits, uow.rollbacks) == (0, 0)


async def test_upsert_failure_rolls_back_without_commit() -> None:
    repository = FakePictureRepository(fail_with=StorageUnavailableError("down"))
    uow = FakeUnitOfWork(repository)
    with pytest.raises(StorageUnavailableError):
        await services.upsert_pictures([draft(1, "x")], uow, FakeEmbedder())
    assert uow.commits == 0
    assert uow.rollbacks == 1


async def test_search_returns_hits_with_score_highest_first() -> None:
    uow = FakeUnitOfWork(FakePictureRepository([stored(1, "aurora"), stored(2, "comet")]))
    hits = await services.search_pictures("aurora explanation", 2, None, uow, FakeEmbedder())
    assert [h.picture.title for h in hits] == ["aurora", "comet"]
    assert hits[0].score == pytest.approx(1.0)
    assert hits[0].score > hits[1].score
    rest = await services.search_pictures(
        "aurora explanation", 2, hits[0].position, uow, FakeEmbedder()
    )
    assert [h.picture.title for h in rest] == ["comet"]


async def test_search_leaves_out_hits_at_or_below_the_minimum_score() -> None:
    uow = FakeUnitOfWork(FakePictureRepository([stored(1, "aurora"), stored(2, "comet")]))
    hits = await services.search_pictures(
        "aurora explanation", 2, None, uow, FakeEmbedder(), min_score=0.5
    )
    assert [h.picture.title for h in hits] == ["aurora"]


async def test_list_pictures_newest_first_with_paging() -> None:
    uow = FakeUnitOfWork(FakePictureRepository([stored(d, f"day {d}") for d in (2, 3, 1)]))
    page = await services.list_pictures(limit=2, before=date(2025, 1, 3), uow=uow)
    assert [p.title for p in page] == ["day 2", "day 1"]


async def test_get_picture_returns_it_or_raises_not_found() -> None:
    row = stored(1, "x")
    uow = FakeUnitOfWork(FakePictureRepository([row]))
    assert await services.get_picture(row.picture.id, uow) == row.picture
    missing = uuid4()
    with pytest.raises(PictureNotFoundError) as excinfo:
        await services.get_picture(missing, uow)
    assert excinfo.value.picture_id == missing


async def test_import_upserts_each_page_in_its_own_transaction() -> None:
    source = FakePictureSource([[draft(1, "a"), draft(2, "b")], [draft(3, "c")]])
    uow = FakeUnitOfWork()
    count = await services.import_pictures(
        date(2025, 1, 1), date(2025, 1, 3), source, uow, FakeEmbedder()
    )
    assert count == 3
    assert source.requested == [(date(2025, 1, 1), date(2025, 1, 3))]
    assert uow.commits == 2
    assert {r.picture.title for r in uow.pictures.rows.values()} == {"a", "b", "c"}


async def test_import_keeps_the_pages_stored_before_a_source_failure() -> None:
    source = FakePictureSource([[draft(1, "a")]], fail_after=True)
    uow = FakeUnitOfWork()
    with pytest.raises(PictureSourceUnavailableError):
        await services.import_pictures(
            date(2025, 1, 1), date(2025, 1, 2), source, uow, FakeEmbedder()
        )
    assert {r.picture.title for r in uow.pictures.rows.values()} == {"a"}


async def test_first_upsert_records_how_the_vectors_are_made() -> None:
    uow = FakeUnitOfWork()
    await services.upsert_pictures([draft(1, "a")], uow, FakeEmbedder())
    assert uow.embedding_metadata.metadata == EmbeddingMetadata("fake-embedder", 384, 1)


@pytest.mark.parametrize(
    "metadata",
    [
        EmbeddingMetadata("another-model", 384, 1),
        EmbeddingMetadata("fake-embedder", 384, 0),
        None,  # pictures stored before metadata was recorded
    ],
)
async def test_upsert_refuses_to_mix_vectors_made_another_way(
    metadata: EmbeddingMetadata | None,
) -> None:
    existing = stored(1, "old")
    uow = FakeUnitOfWork(FakePictureRepository([existing]), metadata)
    with pytest.raises(EmbeddingMismatchError):
        await services.upsert_pictures([draft(2, "new")], uow, FakeEmbedder())
    assert uow.commits == 0
    assert list(uow.pictures.rows) == [existing.picture.id]


async def test_check_embeddings_passes_on_matching_or_empty_storage() -> None:
    await services.check_embeddings(FakeUnitOfWork(), FakeEmbedder())
    uow = FakeUnitOfWork(FakePictureRepository([stored(1, "a")]), FAKE_METADATA)
    await services.check_embeddings(uow, FakeEmbedder())


async def test_check_embeddings_rejects_a_column_of_another_dimension() -> None:
    uow = FakeUnitOfWork(FakePictureRepository(dimension=768))
    with pytest.raises(EmbeddingMismatchError, match="768-d"):
        await services.check_embeddings(uow, FakeEmbedder())


async def test_reembed_replaces_every_vector_and_records_the_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(services, "REEMBED_BATCH_SIZE", 2)
    old = [
        EmbeddedPicture(stored(d, f"day {d}").picture, FakeEmbedder._one("made by another model"))
        for d in (1, 2, 3)
    ]
    uow = FakeUnitOfWork(FakePictureRepository(old), EmbeddingMetadata("another-model", 384, 1))
    progress: list[tuple[int, int]] = []
    count = await services.reembed_pictures(
        uow, FakeEmbedder(), on_progress=lambda done, total: progress.append((done, total))
    )
    assert count == 3
    assert uow.commits == 1
    assert uow.embedding_metadata.metadata == FAKE_METADATA
    for row in old:
        renewed = uow.pictures.rows[row.picture.id]
        assert renewed.embedding == FakeEmbedder._one(row.picture.searchable_text)
    assert progress == [(2, 3), (3, 3)]


async def test_import_reads_nothing_when_the_stored_vectors_were_made_another_way() -> None:
    source = FakePictureSource([[draft(2, "b")]])
    uow = FakeUnitOfWork(
        FakePictureRepository([stored(1, "a")]), EmbeddingMetadata("another-model", 384, 1)
    )
    with pytest.raises(EmbeddingMismatchError):
        await services.import_pictures(
            date(2025, 1, 2), date(2025, 1, 2), source, uow, FakeEmbedder()
        )
    assert source.requested == []
