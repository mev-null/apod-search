"""PictureRepository on PostgreSQL + pgvector. Rows and entities are converted only here."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import func, literal, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from apod_search.adapters.database import storage_errors
from apod_search.adapters.orm import AstronomyPictureRecord, EmbeddingMetadataRecord
from apod_search.domain.model import (
    AstronomyPicture,
    EmbeddedPicture,
    EmbeddingMetadata,
    SearchPosition,
)

Record = AstronomyPictureRecord


class SqlAlchemyPictureRepository:
    """Runs inside the session of a unit of work; it never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert(self, pictures: Sequence[EmbeddedPicture]) -> list[AstronomyPicture]:
        """One ``INSERT ... ON CONFLICT (published_on) DO UPDATE``; existing rows keep their id.

        ``published_on`` must be unique within ``pictures``: PostgreSQL cannot update the same
        row twice in one statement.
        """
        if not pictures:
            return []
        if len({p.picture.published_on for p in pictures}) != len(pictures):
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
        ).returning(*_PICTURE_COLUMNS)
        with storage_errors():
            rows = (await self._session.execute(stmt)).all()
        return [AstronomyPicture(**row._asdict()) for row in rows]

    async def search(
        self, embedding: Sequence[float], limit: int, after: SearchPosition | None
    ) -> list[tuple[AstronomyPicture, float]]:
        # Exact: every row is compared, so every page is complete.
        distance = Record.embedding.cosine_distance(list(embedding))
        stmt = select(Record, distance.label("distance")).order_by(distance, Record.id).limit(limit)
        if after is not None:
            stmt = stmt.where(
                tuple_(distance, Record.id)
                > tuple_(literal(after.distance), literal(after.picture_id))
            )
        with storage_errors():
            rows = (await self._session.execute(stmt)).all()
        return [(_to_entity(record), float(d)) for record, d in rows]

    async def list(self, limit: int, before: date | None) -> list[AstronomyPicture]:
        stmt = select(Record).order_by(Record.published_on.desc()).limit(limit)
        if before is not None:
            stmt = stmt.where(Record.published_on < before)
        with storage_errors():
            records = (await self._session.scalars(stmt)).all()
        return [_to_entity(r) for r in records]

    async def get(self, picture_id: UUID) -> AstronomyPicture | None:
        with storage_errors():
            record = await self._session.get(Record, picture_id)
        return None if record is None else _to_entity(record)

    async def count(self) -> int:
        with storage_errors():
            return await self._session.scalar(select(func.count()).select_from(Record)) or 0

    async def embedding_dimension(self) -> int:
        """Read from the catalog, where pgvector keeps a column's dimension as its typmod."""
        stmt = text(
            "SELECT atttypmod FROM pg_attribute"
            " WHERE attrelid = to_regclass(:table) AND attname = :column"
        ).bindparams(table=Record.__tablename__, column=Record.embedding.key)
        with storage_errors():
            return int(await self._session.scalar(stmt) or 0)


class SqlAlchemyEmbeddingMetadataRepository:
    """Runs inside the session of a unit of work; it never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self) -> EmbeddingMetadata | None:
        with storage_errors():
            record = await self._session.scalar(select(EmbeddingMetadataRecord))
        if record is None:
            return None
        return EmbeddingMetadata(record.model_name, record.dimension, record.text_version)

    async def save(self, metadata: EmbeddingMetadata) -> None:
        values = {
            "model_name": metadata.model_name,
            "dimension": metadata.dimension,
            "text_version": metadata.text_version,
        }
        stmt = insert(EmbeddingMetadataRecord).values(singleton=True, **values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[EmbeddingMetadataRecord.singleton],
            set_={**values, "updated_at": func.now()},
        )
        with storage_errors():
            await self._session.execute(stmt)


# The columns of an AstronomyPicture: everything but the vector.
_PICTURE_COLUMNS = (
    Record.id,
    Record.published_on,
    Record.title,
    Record.explanation,
    Record.image_url,
)


def _to_entity(record: AstronomyPictureRecord) -> AstronomyPicture:
    return AstronomyPicture(
        id=record.id,
        published_on=record.published_on,
        title=record.title,
        explanation=record.explanation,
        image_url=record.image_url,
    )


def _to_record_values(embedded: EmbeddedPicture) -> dict[str, object]:
    picture = embedded.picture
    return {
        "id": picture.id,
        "published_on": picture.published_on,
        "title": picture.title,
        "explanation": picture.explanation,
        "image_url": picture.image_url,
        "embedding": embedded.embedding,
    }
