"""APOD Basic JSON client; the HTTP tests use httpx.MockTransport, never the network."""

from datetime import date

import httpx
import pytest

from apod_search.adapters import apod_client
from apod_search.adapters.apod_client import ApodClient, explanation_text, to_drafts
from apod_search.domain.model import PictureDraft
from apod_search.service_layer.errors import PictureSourceUnavailableError

URL = "https://apod.example.invalid/apod-basic"

# Shaped like a real APOD Basic explanation: a leading label, links, and appended notes.
EXPLANATION_HTML = (
    "<strong>Explanation:</strong> What’s in the center of spiral galaxy "
    '<a href="https://example.invalid/m77" target="_blank">M77</a>? Stars &amp; dust.'
    "<br /><br /><b> Free APOD Lecture: </b> Wednesday at 7 pm <br />"
)


def entry(day: int, **overrides: str) -> dict[str, str]:
    return {
        "date": f"2025-01-{day:02d}",
        "title": f"day {day}",
        "explanation": f"<strong>Explanation:</strong> picture of day {day}",
        "url": f"https://science.example.invalid/article/{day}/",
        "hdurl": f"https://assets.example.invalid/{day}.jpg",
        "media_type": "image",
        **overrides,
    }


def test_request_params_use_legacy_date_codes_and_paging() -> None:
    params = apod_client.build_request_params(date(2025, 1, 1), date(2025, 1, 31), page=2)
    assert params == {"date_from": "250101", "date_to": "250131", "per_page": "25", "page": "2"}


def test_explanation_text_strips_markup_label_and_appended_notes() -> None:
    assert explanation_text(EXPLANATION_HTML) == (
        "What’s in the center of spiral galaxy M77? Stars & dust."
    )


def test_explanation_text_closes_the_spaces_left_by_links() -> None:
    html = (
        "<strong>Explanation :</strong> Seen from "
        '<a href="https://example.invalid/nasa">NASA</a> \'s camera in '
        '<a href="https://example.invalid/c">Cepheus</a> . The nebula ( '
        '<a href="https://example.invalid/m">Monoceros</a> ) glows , '
        '“ <a href="https://example.invalid/q">quietly</a> ” , at '
        '<a href="https://example.invalid/e">ESA</a> ’s request.'
    )
    assert explanation_text(html) == (
        "Seen from NASA's camera in Cepheus. The nebula (Monoceros) glows, "
        "“quietly”, at ESA’s request."
    )


def test_explanation_text_removes_a_repeated_label() -> None:
    html = "<strong>Explanation:</strong> Explanation : What is Treble Clef?"
    assert explanation_text(html) == "What is Treble Clef?"


def test_to_drafts_keeps_complete_images_with_the_hdurl() -> None:
    raw = [
        entry(1, explanation=EXPLANATION_HTML),
        entry(2, media_type="video"),
        {k: v for k, v in entry(3).items() if k != "explanation"},
        {k: v for k, v in entry(4).items() if k != "hdurl"},
    ]
    assert to_drafts(raw) == [  # pyright: ignore[reportArgumentType]
        PictureDraft(
            published_on=date(2025, 1, 1),
            title="day 1",
            explanation="What’s in the center of spiral galaxy M77? Stars & dust.",
            image_url="https://assets.example.invalid/1.jpg",
        )
    ]


async def test_pages_follow_x_wp_totalpages() -> None:
    pages = {"1": [entry(3), entry(2)], "2": [entry(1)]}
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.url.params))
        body = pages[request.url.params["page"]]
        return httpx.Response(200, json=body, headers={"X-WP-TotalPages": "2"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = ApodClient(http, URL)
        result = [page async for page in client.pages(date(2025, 1, 1), date(2025, 1, 3))]

    assert [[d.published_on.day for d in page] for page in result] == [[3, 2], [1]]
    assert [p["page"] for p in seen] == ["1", "2"]
    assert {(p["date_from"], p["date_to"]) for p in seen} == {("250101", "250103")}


async def test_server_errors_are_retried_then_reported_by_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(apod_client.asyncio, "sleep", no_sleep)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = ApodClient(http, URL)
        with pytest.raises(PictureSourceUnavailableError, match="HTTP 503 Service Unavailable"):
            _ = [page async for page in client.pages(date(2025, 1, 1), date(2025, 1, 1))]

    assert calls == apod_client.MAX_ATTEMPTS


async def test_unexpected_body_is_reported_as_unavailable() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"code": "x"}))
    async with httpx.AsyncClient(transport=transport) as http:
        client = ApodClient(http, URL)
        with pytest.raises(PictureSourceUnavailableError, match="unexpected page"):
            _ = [page async for page in client.pages(date(2025, 1, 1), date(2025, 1, 1))]
