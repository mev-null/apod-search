"""Use cases. They see the outside world only through the ports and own the transaction."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from apod_search.domain.errors import PictureNotFoundError
from apod_search.domain.model import AstronomyPicture, PictureDraft, SearchHit, keep_latest_per_day
from apod_search.service_layer.ports import Embedder, UnitOfWork


async def ingest_pictures(
    drafts: Sequence[PictureDraft], uow: UnitOfWork, embedder: Embedder
) -> list[AstronomyPicture]:
    """Embed the explanations and upsert by ``published_on`` in one transaction.

    For duplicate days the later draft wins; an existing picture keeps its ``id``.
    """
    drafts = keep_latest_per_day(drafts)
    if not drafts:
        return []
    embeddings = await embedder.embed([d.explanation for d in drafts])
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
        stored = await uow.pictures.upsert_many(pictures)
        await uow.commit()
    return stored


async def search_pictures(
    query: str, limit: int, uow: UnitOfWork, embedder: Embedder
) -> list[SearchHit]:
    """The ``limit`` pictures nearest to ``query``, highest score first."""
    (embedding,) = await embedder.embed([query])
    async with uow:
        nearest = await uow.pictures.find_nearest(embedding, limit)
    return [SearchHit.from_distance(picture, distance) for picture, distance in nearest]


async def list_pictures(limit: int, offset: int, uow: UnitOfWork) -> list[AstronomyPicture]:
    """Pictures ordered newest ``published_on`` first."""
    async with uow:
        return await uow.pictures.list_recent(limit=limit, offset=offset)


async def get_picture(picture_id: UUID, uow: UnitOfWork) -> AstronomyPicture:
    async with uow:
        picture = await uow.pictures.get(picture_id)
    if picture is None:
        raise PictureNotFoundError(picture_id)
    return picture


async def delete_picture(picture_id: UUID, uow: UnitOfWork) -> None:
    async with uow:
        if not await uow.pictures.delete(picture_id):
            raise PictureNotFoundError(picture_id)
        await uow.commit()
