"""Use cases. They see the outside world only through the ports and own the transaction."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID, uuid4

from apod_search.domain.errors import PictureNotFoundError
from apod_search.domain.model import (
    AstronomyPicture,
    PictureDraft,
    SearchHit,
    SearchPosition,
    keep_latest_per_day,
)
from apod_search.service_layer.ports import Embedder, PictureSource, UnitOfWork


async def upsert_pictures(
    drafts: Sequence[PictureDraft], uow: UnitOfWork, embedder: Embedder
) -> list[AstronomyPicture]:
    """Embed the explanations and upsert by ``published_on`` in one transaction.

    For duplicate days the later draft wins; an existing picture keeps its ``id``.
    """
    drafts = keep_latest_per_day(drafts)
    if not drafts:
        return []
    embeddings = await embedder.embed_documents([d.searchable_text for d in drafts])
    pictures = [
        AstronomyPicture(
            id=uuid4(),
            published_on=d.published_on,
            title=d.title,
            explanation=d.explanation,
            image_url=d.image_url,
            embedding=embedding,
        )
        for d, embedding in zip(drafts, embeddings, strict=True)
    ]
    async with uow:
        stored = await uow.pictures.upsert(pictures)
        await uow.commit()
    return stored


async def import_pictures(
    start: date, end: date, source: PictureSource, uow: UnitOfWork, embedder: Embedder
) -> int:
    """Upsert every page ``source`` publishes in the range, one transaction per page.

    Returns the number of pictures stored. Pages upserted before a failure stay stored.
    """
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
