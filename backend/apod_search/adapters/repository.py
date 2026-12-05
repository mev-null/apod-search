"""PictureRepository on PostgreSQL + pgvector. Rows and entities are converted only here."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import RowMapping, func, literal, select, text, tuple_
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
            rows = (await self._session.execute(stmt)).mappings().all()
        return [_to_entity(row) for row in rows]

    async def search(
        self, embedding: Sequence[float], limit: int, after: SearchPosition | None
    ) -> list[tuple[AstronomyPicture, float]]:
        # Exact: every row is compared, so every page is complete. An HNSW index would return
        # at most hnsw.ef_search rows (40 by default) per query and cut pages of up to 100
        # results short.
        distance = Record.embedding.cosine_distance(list(embedding))
        stmt = (
            select(*_PICTURE_COLUMNS, distance.label("distance"))
            .order_by(distance, Record.id)
            .limit(limit)
        )
        if after is not None:
            stmt = stmt.where(
                tuple_(distance, Record.id)
                > tuple_(literal(after.distance), literal(after.picture_id))
            )
        with storage_errors():
            rows = (await self._session.execute(stmt)).mappings().all()
        return [(_to_entity(row), float(row["distance"])) for row in rows]

    async def list(self, limit: int, before: date | None) -> list[AstronomyPicture]:
        stmt = select(*_PICTURE_COLUMNS).order_by(Record.published_on.desc()).limit(limit)
        if before is not None:
            stmt = stmt.where(Record.published_on < before)
        with storage_errors():
            rows = (await self._session.execute(stmt)).mappings().all()
        return [_to_entity(row) for row in rows]

    async def get(self, picture_id: UUID) -> AstronomyPicture | None:
        stmt = select(*_PICTURE_COLUMNS).where(Record.id == picture_id)
        with storage_errors():
            row = (await self._session.execute(stmt)).mappings().one_or_none()
        return None if row is None else _to_entity(row)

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
        meta = EmbeddingMetadataRecord
        stmt = select(meta.model_name, meta.dimension, meta.text_version)
        with storage_errors():
            row = (await self._session.execute(stmt)).one_or_none()
        return None if row is None else EmbeddingMetadata(*row)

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


def _to_entity(row: RowMapping) -> AstronomyPicture:
    """From a row that selects ``_PICTURE_COLUMNS``."""
    return AstronomyPicture(
        id=row["id"],
        published_on=row["published_on"],
        title=row["title"],
        explanation=row["explanation"],
        image_url=row["image_url"],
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
