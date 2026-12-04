"""Table definitions (SQLAlchemy 2.0 declarative mapping).

These classes describe rows, not domain entities: nothing here imports ``apod_search.domain``.
"""

from datetime import date, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Index, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from apod_search.config import settings


class Base(DeclarativeBase):
    pass


class AstronomyPictureRecord(Base):
    """One row of ``astronomy_pictures``."""

    __tablename__ = "astronomy_pictures"
    __table_args__ = (
        # The operator class must match the query operator (cosine_distance, <=>),
        # otherwise the index is never used.
        Index(
            "ix_astronomy_pictures_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str]
    explanation: Mapped[str]
    image_url: Mapped[str]
    published_on: Mapped[date] = mapped_column(unique=True, index=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
