"""Table definitions (SQLAlchemy 2.0 declarative mapping)."""

from datetime import date, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from apod_search.config import settings


class Base(DeclarativeBase):
    pass


class AstronomyPictureRecord(Base):
    """One row of ``astronomy_pictures``."""

    __tablename__ = "astronomy_pictures"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str]
    explanation: Mapped[str]
    image_url: Mapped[str]
    published_on: Mapped[date] = mapped_column(unique=True, index=True)
    # Read only by the search's distance expression, never into an entity: loading it through an
    # instance raises instead of issuing a query.
    embedding: Mapped[list[float]] = mapped_column(
        Vector(settings.EMBEDDING_DIM), deferred=True, deferred_raiseload=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EmbeddingMetadataRecord(Base):
    """The single row of ``embedding_metadata``: how the stored vectors were made."""

    __tablename__ = "embedding_metadata"
    __table_args__ = (CheckConstraint("singleton", name="embedding_metadata_single_row"),)

    singleton: Mapped[bool] = mapped_column(primary_key=True, default=True)
    model_name: Mapped[str]
    dimension: Mapped[int]
    text_version: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
