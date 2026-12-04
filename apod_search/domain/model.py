"""Entities, values and business rules. Standard library only: no ORM, web or embedding code."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Self
from uuid import UUID


@dataclass(frozen=True)
class PictureDraft:
    """A picture to be ingested; it has neither an id nor an embedding yet."""

    published_on: date
    title: str
    explanation: str
    image_url: str


@dataclass
class AstronomyPicture:
    """One APOD picture; ``published_on`` is the natural key (one picture per day)."""

    id: UUID
    published_on: date
    title: str
    explanation: str
    image_url: str
    embedding: list[float]


@dataclass(frozen=True)
class SearchHit:
    picture: AstronomyPicture
    score: float

    @classmethod
    def from_distance(cls, picture: AstronomyPicture, distance: float) -> Self:
        """``score`` is the cosine similarity, i.e. ``1 - cosine distance``."""
        return cls(picture, 1.0 - distance)


def keep_latest_per_day(drafts: Sequence[PictureDraft]) -> list[PictureDraft]:
    """Resolve duplicate ``published_on`` values: the later draft wins.

    The result keeps the position of each day's first occurrence.
    """
    latest: dict[date, PictureDraft] = {}
    for draft in drafts:
        latest[draft.published_on] = draft
    return list(latest.values())
