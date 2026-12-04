"""Domain rules (apod_search.domain.model). No database, no web framework."""

from datetime import date
from uuid import uuid4

import pytest

from apod_search.domain.model import (
    AstronomyPicture,
    PictureDraft,
    SearchHit,
    SearchPosition,
    keep_latest_per_day,
)


def draft(day: int, title: str) -> PictureDraft:
    return PictureDraft(
        published_on=date(2025, 1, day),
        title=title,
        explanation=f"{title} explanation",
        image_url=f"https://example.invalid/{day}.jpg",
    )


def test_keep_latest_per_day_lets_the_later_draft_win() -> None:
    drafts = [draft(1, "first"), draft(2, "other day"), draft(1, "second")]
    assert keep_latest_per_day(drafts) == [draft(1, "second"), draft(2, "other day")]


def test_keep_latest_per_day_leaves_distinct_days_unchanged() -> None:
    drafts = [draft(3, "c"), draft(1, "a"), draft(2, "b")]
    assert keep_latest_per_day(drafts) == drafts


def test_keep_latest_per_day_on_empty_input() -> None:
    assert keep_latest_per_day([]) == []


@pytest.mark.parametrize(("distance", "score"), [(0.0, 1.0), (0.25, 0.75), (1.0, 0.0), (2.0, -1.0)])
def test_search_hit_score_is_one_minus_cosine_distance(distance: float, score: float) -> None:
    picture = AstronomyPicture(
        id=uuid4(),
        published_on=date(2025, 1, 1),
        title="t",
        explanation="e",
        image_url="u",
        embedding=[1.0, 0.0],
    )
    hit = SearchHit(picture, distance)
    assert hit.picture is picture
    assert hit.score == pytest.approx(score)
    assert hit.position == SearchPosition(distance, picture.id)


def test_searchable_text_is_the_title_then_the_explanation() -> None:
    draft = PictureDraft(
        published_on=date(2025, 1, 1),
        title="Saturn's Rings",
        explanation="Saturn's rings in infrared.",
        image_url="https://example.invalid/s.jpg",
    )
    assert draft.searchable_text == "Saturn's Rings\n\nSaturn's rings in infrared."
