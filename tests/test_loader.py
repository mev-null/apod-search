"""loader.load_data — no network: the HTTP tests use httpx.MockTransport (issue #12)."""

import logging
from datetime import date

import pytest


@pytest.fixture
def mod():
    from loader import load_data

    return load_data


def test_parse_args_days_default(mod) -> None:
    ns = mod.parse_args([])
    assert ns.days == 30
    assert ns.api_url == "http://127.0.0.1:8000"
    assert ns.batch_size == 50


def test_parse_args_explicit_range(mod) -> None:
    ns = mod.parse_args(["--start", "2025-01-01", "--end", "2025-01-31", "--api-url", "http://x:1"])
    assert (ns.start, ns.end) == (date(2025, 1, 1), date(2025, 1, 31))
    assert ns.api_url == "http://x:1"


def test_parse_args_rejects_days_with_range(mod) -> None:
    with pytest.raises(SystemExit):
        mod.parse_args(["--days", "5", "--start", "2025-01-01", "--end", "2025-01-02"])


def test_request_params_use_legacy_date_codes_and_paging(mod) -> None:
    params = mod.build_request_params(date(2025, 1, 1), date(2025, 1, 31), page=2)
    assert params == {"date_from": "250101", "date_to": "250131", "per_page": "25", "page": "2"}


# Shaped like a real APOD Basic explanation: a leading label, links, and appended notes.
EXPLANATION_HTML = (
    "<strong>Explanation:</strong> What\u2019s in the center of spiral galaxy "
    '<a href="https://example.invalid/m77" target="_blank">M77</a>? Stars &amp; dust.'
    "<br /><br /><b> Free APOD Lecture: </b> Wednesday at 7 pm <br />"
)


def test_explanation_text_strips_markup_label_and_appended_notes(mod) -> None:
    assert mod.explanation_text(EXPLANATION_HTML) == (
        "What\u2019s in the center of spiral galaxy M77? Stars & dust."
    )


def test_keep_images_filters_and_projects(mod) -> None:
    raw = [
        {
            "date": "2025-01-01",
            "title": "A",
            "explanation": EXPLANATION_HTML,
            "url": "https://science.nasa.gov/image-article/a/",
            "hdurl": "https://assets.example.invalid/a.jpg",
            "media_type": "image",
        },
        {
            "date": "2025-01-02",
            "title": "V",
            "explanation": "e",
            "hdurl": "h",
            "media_type": "video",
        },
        {"date": "2025-01-03", "title": "no explanation", "hdurl": "h", "media_type": "image"},
        {"date": "2025-01-04", "title": "no image", "explanation": "e", "media_type": "image"},
    ]
    assert mod.keep_images(raw) == [
        {
            "published_on": "2025-01-01",
            "title": "A",
            "explanation": "What\u2019s in the center of spiral galaxy M77? Stars & dust.",
            "image_url": "https://assets.example.invalid/a.jpg",
        }
    ]


def apod_entry(day: int) -> dict[str, str]:
    return {
        "date": f"2025-01-{day:02d}",
        "title": f"day {day}",
        "explanation": f"<strong>Explanation:</strong> picture of day {day}",
        "url": f"https://science.nasa.gov/image-article/{day}/",
        "hdurl": f"https://assets.example.invalid/{day}.jpg",
        "media_type": "image",
    }


def test_main_follows_pages_and_posts_the_images(mod, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    import httpx

    pages = {"1": [apod_entry(3), apod_entry(2)], "2": [apod_entry(1)]}
    seen_params: list[dict[str, str]] = []
    posted: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            seen_params.append(dict(request.url.params))
            body = pages[request.url.params["page"]]
            return httpx.Response(200, json=body, headers={"X-WP-TotalPages": "2"})
        batch = json.loads(request.content)
        posted.extend(batch)
        return httpx.Response(201, json=batch)

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(mod.httpx, "Client", lambda **kw: real_client(transport=transport, **kw))

    assert (
        mod.main(["--start", "2025-01-01", "--end", "2025-01-03", "--api-url", "http://api"]) == 0
    )

    assert [p["page"] for p in seen_params] == ["1", "2"]
    assert {(p["date_from"], p["date_to"]) for p in seen_params} == {("250101", "250103")}
    assert sorted(p["published_on"] for p in posted) == ["2025-01-01", "2025-01-02", "2025-01-03"]
    assert posted[0]["explanation"] == "picture of day 3"
    assert posted[0]["image_url"] == "https://assets.example.invalid/3.jpg"


def test_batched(mod) -> None:
    assert list(mod.batched([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]


def test_failed_apod_request_logs_only_its_status(
    mod, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A failing APOD request is retried, then logged by status, without the request URL."""
    import httpx

    monkeypatch.setattr(mod.time, "sleep", lambda _seconds: None)
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    real_client = httpx.Client
    monkeypatch.setattr(mod.httpx, "Client", lambda **kw: real_client(transport=transport, **kw))

    with caplog.at_level(logging.DEBUG):
        assert mod.main(["--days", "1"]) == 1

    assert "date_from=" not in caplog.text
    assert "APOD request failed: HTTP 503 Service Unavailable" in caplog.text


def test_log_handler_masks_api_keys(mod, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    monkeypatch.setattr(mod.settings, "API_KEY", "app-secret-9876543210")
    stream = io.StringIO()
    logger = logging.getLogger("test_log_handler_masks_api_keys")
    logger.propagate = False
    logger.addHandler(mod.make_log_handler(stream))
    try:
        logger.warning("GET https://api.nasa.gov/planetary/apod?api_key=%s&date=x", "other-key")
        logger.warning("configured key: %s", "app-secret-9876543210")
        try:
            raise RuntimeError("failed with app-secret-9876543210")
        except RuntimeError:
            logger.exception("traceback")
    finally:
        logger.handlers.clear()

    out = stream.getvalue()
    assert "other-key" not in out
    assert "app-secret-9876543210" not in out
    assert "api_key=***&date=x" in out
    assert "configured key: ***" in out
