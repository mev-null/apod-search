"""Entities, values and business rules of astronomy pictures."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True)
class PictureDraft:
    """The submitted fields of one picture to store."""

    published_on: date
    title: str
    explanation: str
    image_url: str

    @property
    def searchable_text(self) -> str:
        """The text the picture is found by: its title, then its explanation."""
        return f"{self.title}\n\n{self.explanation}"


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
class SearchPosition:
    """A place in the search order: by cosine distance, then by picture id."""

    distance: float
    picture_id: UUID


@dataclass(frozen=True)
class SearchHit:
    picture: AstronomyPicture
    distance: float

    @property
    def score(self) -> float:
        """The cosine similarity, i.e. ``1 - cosine distance``."""
        return 1.0 - self.distance

    @property
    def position(self) -> SearchPosition:
        return SearchPosition(self.distance, self.picture.id)


def keep_latest_per_day(drafts: Sequence[PictureDraft]) -> list[PictureDraft]:
    """Resolve duplicate ``published_on`` values: the later draft wins.

    The result keeps the position of each day's first occurrence.
    """
    latest: dict[date, PictureDraft] = {}
    for draft in drafts:
        latest[draft.published_on] = draft
    return list(latest.values())
