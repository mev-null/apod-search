from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from apod_search import schemas
from apod_search.adapters.orm import AstronomyPictureRecord


async def upsert_items(
    db: AsyncSession, items: Sequence[schemas.PictureCreate], embeddings: Sequence[list[float]]
) -> list[AstronomyPictureRecord]:
    """Insert or update ``items`` keyed on ``published_on`` in one statement and one transaction.

    An existing row keeps its ``id``; within one batch the last item for a date wins
    (PostgreSQL cannot update the same row twice in one INSERT ... ON CONFLICT).
    """
    rows_by_date = {
        item.published_on: {
            "id": uuid4(),
            "title": item.title,
            "explanation": item.explanation,
            "image_url": item.image_url,
            "published_on": item.published_on,
            "embedding": embedding,
        }
        for item, embedding in zip(items, embeddings, strict=True)
    }
    if not rows_by_date:
        return []

    stmt = insert(AstronomyPictureRecord).values(list(rows_by_date.values()))
    stmt = stmt.on_conflict_do_update(
        index_elements=[AstronomyPictureRecord.published_on],
        set_={
            "title": stmt.excluded.title,
            "explanation": stmt.excluded.explanation,
            "image_url": stmt.excluded.image_url,
            "embedding": stmt.excluded.embedding,
            "updated_at": func.now(),
        },
    ).returning(AstronomyPictureRecord)

    result = await db.scalars(stmt, execution_options={"populate_existing": True})
    rows = list(result.all())
    await db.commit()
    return rows


async def search(
    db: AsyncSession, query_embedding: list[float], limit: int
) -> list[tuple[AstronomyPictureRecord, float]]:
    """Nearest rows by cosine distance, with ``score = 1 - distance``.

    ``cosine_distance`` (``<=>``) matches the ``vector_cosine_ops`` HNSW index.
    """
    distance = AstronomyPictureRecord.embedding.cosine_distance(query_embedding)
    stmt = (
        select(AstronomyPictureRecord, (1 - distance).label("score"))
        .order_by(distance)
        .limit(limit)
    )
    result = await db.execute(stmt)
    return [(row, float(score)) for row, score in result.all()]


async def list_items(db: AsyncSession, limit: int, offset: int) -> list[AstronomyPictureRecord]:
    """Rows ordered newest ``published_on`` first."""
    stmt = (
        select(AstronomyPictureRecord)
        .order_by(AstronomyPictureRecord.published_on.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await db.scalars(stmt)).all())


async def get_item(db: AsyncSession, item_id: UUID) -> AstronomyPictureRecord | None:
    return await db.get(AstronomyPictureRecord, item_id)


async def delete_item(db: AsyncSession, item_id: UUID) -> bool:
    """Delete the row; ``False`` when it does not exist."""
    item = await db.get(AstronomyPictureRecord, item_id)
    if item is None:
        return False
    await db.delete(item)
    await db.commit()
    return True
