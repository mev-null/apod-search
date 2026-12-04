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


def test_request_params_use_a_single_range_query(mod) -> None:
    params = mod.build_request_params(date(2025, 1, 1), date(2025, 1, 31), api_key="KEY")
    assert params == {"api_key": "KEY", "start_date": "2025-01-01", "end_date": "2025-01-31"}


def test_keep_images_filters_and_projects(mod) -> None:
    raw = [
        {
            "date": "2025-01-01",
            "title": "A",
            "explanation": "e",
            "url": "u",
            "hdurl": "h",
            "media_type": "image",
        },
        {"date": "2025-01-02", "title": "V", "explanation": "e", "url": "u", "media_type": "video"},
        {"date": "2025-01-03", "title": "no explanation", "url": "u", "media_type": "image"},
    ]
    kept = mod.keep_images(raw)
    assert kept == [
        {"published_on": "2025-01-01", "title": "A", "explanation": "e", "image_url": "u"}
    ]


def test_batched(mod) -> None:
    assert list(mod.batched([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]


def test_api_key_never_reaches_the_log(
    mod, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A failing APOD request logs its status, but neither the URL nor the API key."""
    import httpx

    secret = "secret-nasa-key-0123456789"
    monkeypatch.setattr(mod.settings, "NASA_API_KEY", secret)
    monkeypatch.setattr(mod.time, "sleep", lambda _seconds: None)
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    real_client = httpx.Client
    monkeypatch.setattr(mod.httpx, "Client", lambda **kw: real_client(transport=transport, **kw))

    with caplog.at_level(logging.DEBUG):
        assert mod.main(["--days", "1"]) == 1

    assert secret not in caplog.text
    assert "APOD request failed: HTTP 503 Service Unavailable" in caplog.text


def test_log_handler_masks_api_keys(mod, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    monkeypatch.setattr(mod.settings, "NASA_API_KEY", "nasa-secret-0123456789")
    monkeypatch.setattr(mod.settings, "API_KEY", "app-secret-9876543210")
    stream = io.StringIO()
    logger = logging.getLogger("test_log_handler_masks_api_keys")
    logger.propagate = False
    logger.addHandler(mod.make_log_handler(stream))
    try:
        logger.warning("GET https://api.nasa.gov/planetary/apod?api_key=%s&date=x", "other-key")
        logger.warning("configured keys: %s %s", "nasa-secret-0123456789", "app-secret-9876543210")
        try:
            raise RuntimeError("failed with nasa-secret-0123456789")
        except RuntimeError:
            logger.exception("traceback")
    finally:
        logger.handlers.clear()

    out = stream.getvalue()
    assert "other-key" not in out
    assert "nasa-secret-0123456789" not in out
    assert "app-secret-9876543210" not in out
    assert "api_key=***&date=x" in out
    assert "configured keys: *** ***" in out
