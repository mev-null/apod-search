import datetime as dt
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Date, DateTime, Index, func
from sqlmodel import Field, SQLModel

from api.settings import settings


class Apod(SQLModel, table=True):
    """One APOD entry; ``date`` is the natural key (one picture per day)."""

    __tablename__ = "apod"
    __table_args__ = (
        # The operator class must match the query operator (cosine_distance, <=>),
        # otherwise the index is never used.
        Index(
            "ix_apod_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    title: str
    explanation: str
    url: str
    date: dt.date = Field(sa_column=Column(Date, unique=True, nullable=False, index=True))
    embedding: list[float] = Field(sa_column=Column(Vector(settings.EMBEDDING_DIM), nullable=False))
    created_at: dt.datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: dt.datetime | None = Field(
        default=None,
        sa_column=Column(
            DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
        ),
    )


class NasaApodInput(SQLModel):
    """model class of json from APOD API"""

    title: str | None = None
    explanation: str | None = None
    url: str | None = None
    date: str | None = None
