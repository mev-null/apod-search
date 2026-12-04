"""PictureRepository on PostgreSQL + pgvector. Rows and entities are converted only here."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from apod_search.adapters.database import storage_errors
from apod_search.adapters.orm import AstronomyPictureRecord
from apod_search.domain.model import AstronomyPicture

Record = AstronomyPictureRecord


class SqlAlchemyPictureRepository:
    """Runs inside the session of a unit of work; it never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_many(self, pictures: Sequence[AstronomyPicture]) -> list[AstronomyPicture]:
        """One ``INSERT ... ON CONFLICT (published_on) DO UPDATE``; existing rows keep their id.

        ``published_on`` must be unique within ``pictures``: PostgreSQL cannot update the same
        row twice in one statement.
        """
        if not pictures:
            return []
        if len({p.published_on for p in pictures}) != len(pictures):
            raise ValueError("published_on must be unique within one upsert")

        stmt = insert(Record).values([_to_record_values(p) for p in pictures])
        stmt = stmt.on_conflict_do_update(
            index_elements=[Record.published_on],
            set_={
                "title": stmt.excluded.title,
                "explanation": stmt.excluded.explanation,
                "image_url": stmt.excluded.image_url,
                "embedding": stmt.excluded.embedding,
                "updated_at": func.now(),
            },
        ).returning(Record)
        with storage_errors():
            result = await self._session.scalars(
                stmt, execution_options={"populate_existing": True}
            )
            records = result.all()
        return [_to_entity(r) for r in records]

    async def find_nearest(
        self, embedding: Sequence[float], limit: int
    ) -> list[tuple[AstronomyPicture, float]]:
        # cosine_distance (<=>) matches the vector_cosine_ops HNSW index.
        distance = Record.embedding.cosine_distance(list(embedding))
        stmt = select(Record, distance.label("distance")).order_by(distance).limit(limit)
        with storage_errors():
            rows = (await self._session.execute(stmt)).all()
        return [(_to_entity(record), float(d)) for record, d in rows]

    async def list_recent(self, limit: int, offset: int) -> list[AstronomyPicture]:
        stmt = select(Record).order_by(Record.published_on.desc()).limit(limit).offset(offset)
        with storage_errors():
            records = (await self._session.scalars(stmt)).all()
        return [_to_entity(r) for r in records]

    async def get(self, picture_id: UUID) -> AstronomyPicture | None:
        with storage_errors():
            record = await self._session.get(Record, picture_id)
        return None if record is None else _to_entity(record)

    async def delete(self, picture_id: UUID) -> bool:
        stmt = delete(Record).where(Record.id == picture_id).returning(Record.id)
        with storage_errors():
            deleted = (await self._session.execute(stmt)).scalar_one_or_none()
        return deleted is not None


def _to_entity(record: AstronomyPictureRecord) -> AstronomyPicture:
    return AstronomyPicture(
        id=record.id,
        published_on=record.published_on,
        title=record.title,
        explanation=record.explanation,
        image_url=record.image_url,
        # pgvector returns a numpy array
        embedding=[float(x) for x in record.embedding],
    )


def _to_record_values(picture: AstronomyPicture) -> dict[str, object]:
    return {
        "id": picture.id,
        "published_on": picture.published_on,
        "title": picture.title,
        "explanation": picture.explanation,
        "image_url": picture.image_url,
        "embedding": picture.embedding,
    }
