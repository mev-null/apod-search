"""Entities, values and business rules of astronomy pictures."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

# Changes whenever searchable_text changes: vectors of different text versions are not comparable.
SEARCHABLE_TEXT_VERSION = 1


def searchable_text(title: str, explanation: str) -> str:
    """The text a picture is found by: its title, then its explanation."""
    return f"{title}\n\n{explanation}"


@dataclass(frozen=True)
class PictureDraft:
    """The submitted fields of one picture to store."""

    published_on: date
    title: str
    explanation: str
    image_url: str

    @property
    def searchable_text(self) -> str:
        return searchable_text(self.title, self.explanation)


@dataclass
class AstronomyPicture:
    """One APOD picture; ``published_on`` is the natural key (one picture per day)."""

    id: UUID
    published_on: date
    title: str
    explanation: str
    image_url: str

    @property
    def searchable_text(self) -> str:
        return searchable_text(self.title, self.explanation)


@dataclass(frozen=True)
class EmbeddedPicture:
    """A picture with the vector it is found by in a search."""

    picture: AstronomyPicture
    embedding: list[float]


@dataclass(frozen=True)
class EmbeddingMetadata:
    """How the stored vectors were made. Vectors made any other way are not comparable with them,
    even at the same dimension."""

    model_name: str
    dimension: int
    text_version: int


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
