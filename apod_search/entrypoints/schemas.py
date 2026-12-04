"""HTTP request and response models (Pydantic). Converted to and from the domain by the routers."""

import datetime as dt
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SearchRequest(BaseModel):
    """Request body of POST /search."""

    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=100)


class PictureRead(BaseModel):
    """A stored picture."""

    # domain entity (dataclass) -> Pydantic
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    explanation: str
    image_url: str
    published_on: dt.date


class SearchHitRead(PictureRead):
    """A search hit; ``score`` is the cosine similarity (1 - cosine distance)."""

    score: float
