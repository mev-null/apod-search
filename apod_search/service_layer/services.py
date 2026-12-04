"""Use cases. They see the outside world only through the ports and own the transaction."""

from collections.abc import Callable, Sequence
from datetime import date
from uuid import UUID, uuid4

from apod_search.domain.errors import PictureNotFoundError
from apod_search.domain.model import (
    SEARCHABLE_TEXT_VERSION,
    AstronomyPicture,
    EmbeddedPicture,
    EmbeddingMetadata,
    PictureDraft,
    SearchHit,
    SearchPosition,
    keep_latest_per_day,
)
from apod_search.service_layer.errors import EmbeddingMismatchError
from apod_search.service_layer.ports import Embedder, PictureSource, UnitOfWork

REEMBED_BATCH_SIZE = 100


def current_embedding_metadata(embedder: Embedder) -> EmbeddingMetadata:
    """The metadata of the vectors ``embedder`` makes from the current searchable text."""
    return EmbeddingMetadata(embedder.model_name, embedder.dimension, SEARCHABLE_TEXT_VERSION)


async def _require_dimension(uow: UnitOfWork, embedder: Embedder) -> None:
    """Raises ``EmbeddingMismatchError`` unless the storage holds vectors of ``embedder``'s size.

    Runs inside ``uow``.
    """
    column = await uow.pictures.embedding_dimension()
    if column != embedder.dimension:
        raise EmbeddingMismatchError(
            f"the database holds {column}-d vectors, but {embedder.model_name!r} makes "
            f"{embedder.dimension}-d ones; changing the dimension needs a migration"
        )


async def _require_compatible(uow: UnitOfWork, embedder: Embedder) -> EmbeddingMetadata | None:
    """Raises ``EmbeddingMismatchError`` unless the stored vectors match ``embedder``.

    Runs inside ``uow``. Returns the stored metadata.
    """
    await _require_dimension(uow, embedder)
    current = current_embedding_metadata(embedder)
    stored = await uow.embedding_metadata.get()
    if stored is None and await uow.pictures.count() > 0:
        raise EmbeddingMismatchError(
            f"the stored pictures have no embedding metadata; re-embed them with {current}"
        )
    if stored is not None and stored != current:
        raise EmbeddingMismatchError(
            f"the stored vectors were made with {stored}, not {current}; re-embed them"
        )
    return stored


async def check_embeddings(uow: UnitOfWork, embedder: Embedder) -> None:
    """Raises ``EmbeddingMismatchError`` unless the stored vectors match ``embedder``."""
    async with uow:
        await _require_compatible(uow, embedder)


async def reembed_pictures(
    uow: UnitOfWork,
    embedder: Embedder,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """Embed every stored picture again with ``embedder`` and record its metadata.

    One transaction: searches see the old vectors until all are replaced. Returns the number of
    pictures re-embedded. Only the dimension must already match. After each batch,
    ``on_progress`` receives the number of pictures done and the total.
    """
    count = 0
    async with uow:
        await _require_dimension(uow, embedder)
        total = await uow.pictures.count()
        before = None
        while batch := await uow.pictures.list(REEMBED_BATCH_SIZE, before):
            embeddings = await embedder.embed_documents([p.searchable_text for p in batch])
            await uow.pictures.upsert(
                [EmbeddedPicture(p, e) for p, e in zip(batch, embeddings, strict=True)]
            )
            count += len(batch)
            before = batch[-1].published_on
            if on_progress is not None:
                on_progress(count, total)
        await uow.embedding_metadata.save(current_embedding_metadata(embedder))
        await uow.commit()
    return count


async def upsert_pictures(
    drafts: Sequence[PictureDraft], uow: UnitOfWork, embedder: Embedder
) -> list[AstronomyPicture]:
    """Embed the searchable texts and upsert by ``published_on`` in one transaction.

    For duplicate days the later draft wins; an existing picture keeps its ``id``. Raises
    ``EmbeddingMismatchError`` if the stored vectors were made another way; the first upsert
    records how they are made.
    """
    drafts = keep_latest_per_day(drafts)
    if not drafts:
        return []
    embeddings = await embedder.embed_documents([d.searchable_text for d in drafts])
    pictures = [
        EmbeddedPicture(
            AstronomyPicture(
                id=uuid4(),
                published_on=d.published_on,
                title=d.title,
                explanation=d.explanation,
                image_url=d.image_url,
            ),
            embedding,
        )
        for d, embedding in zip(drafts, embeddings, strict=True)
    ]
    async with uow:
        if await _require_compatible(uow, embedder) is None:
            await uow.embedding_metadata.save(current_embedding_metadata(embedder))
        stored = await uow.pictures.upsert(pictures)
        await uow.commit()
    return stored


async def import_pictures(
    start: date, end: date, source: PictureSource, uow: UnitOfWork, embedder: Embedder
) -> int:
    """Upsert every page ``source`` publishes in the range, one transaction per page.

    Returns the number of pictures stored. Pages upserted before a failure stay stored. Raises
    ``EmbeddingMismatchError`` before reading ``source`` if the stored vectors were made another
    way.
    """
    await check_embeddings(uow, embedder)
    stored = 0
    async for drafts in source.pages(start, end):
        stored += len(await upsert_pictures(drafts, uow, embedder))
    return stored


async def search_pictures(
    query: str,
    limit: int,
    after: SearchPosition | None,
    uow: UnitOfWork,
    embedder: Embedder,
    min_score: float = -1.0,
) -> list[SearchHit]:
    """Up to ``limit`` pictures nearest to ``query``, highest score first, after ``after`` if set.

    Pictures scoring ``min_score`` or less are left out.
    """
    embedding = await embedder.embed_query(query)
    async with uow:
        nearest = await uow.pictures.search(embedding, limit, after)
    hits = [SearchHit(picture, distance) for picture, distance in nearest]
    return [hit for hit in hits if hit.score > min_score]


async def list_pictures(limit: int, before: date | None, uow: UnitOfWork) -> list[AstronomyPicture]:
    """Up to ``limit`` pictures newest ``published_on`` first, only those before ``before``."""
    async with uow:
        return await uow.pictures.list(limit=limit, before=before)


async def get_picture(picture_id: UUID, uow: UnitOfWork) -> AstronomyPicture:
    async with uow:
        picture = await uow.pictures.get(picture_id)
    if picture is None:
        raise PictureNotFoundError(picture_id)
    return picture
