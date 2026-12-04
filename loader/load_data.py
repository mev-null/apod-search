"""Load NASA APOD entries into the API.

Fetches a date range from the APOD Basic JSON API page by page, keeps the images and POSTs them
to ``/pictures`` in batches (upsert on ``published_on``, so re-running is safe)::

    python -m loader.load_data --days 30
    python -m loader.load_data --start 2025-01-01 --end 2025-01-31

Exit code is 1 when the fetch or any batch fails.
"""

import argparse
import logging
import re
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from typing import NotRequired, TextIO, TypedDict
from zoneinfo import ZoneInfo

import httpx
from pydantic import TypeAdapter, ValidationError

from loader.config import settings

log = logging.getLogger("load_data")

LOG_FORMAT = "%(levelname)s %(name)s: %(message)s"
MASK = "***"
_API_KEY_PARAM = re.compile(r"(api_key=)[^&\s'\"]+")

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4
PER_PAGE = 25  # the API's maximum

# The notes APOD appends after the explanation (lectures, "Explore the Universe", ...) start
# after a blank line.
_APPENDED_NOTES = re.compile(r"<br\s*/?>\s*<br\s*/?>", re.IGNORECASE)
_EXPLANATION_LABEL = re.compile(r"^\s*Explanation:\s*")


class ApodEntry(TypedDict):
    """One element of the APOD Basic JSON response (only the fields this script reads).

    ``explanation`` is HTML. ``hdurl`` is the image; ``url`` is the article page, not the image.
    """

    date: str
    title: str
    media_type: str
    explanation: NotRequired[str | None]
    hdurl: NotRequired[str | None]


class PictureItem(TypedDict):
    """One element of the POST /pictures request body."""

    published_on: str
    title: str
    explanation: str
    image_url: str


_apod_response = TypeAdapter(list[ApodEntry])


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m loader.load_data", description=(__doc__ or "").split("\n\n")[0]
    )
    parser.add_argument(
        "--days", type=int, help="load the last N days, today included (default 30)"
    )
    parser.add_argument("--start", type=date.fromisoformat, help="first date, YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="last date, YYYY-MM-DD")
    parser.add_argument(
        "--api-url",
        default=settings.LOADER_API_URL,
        help="base URL of the API (default: LOADER_API_URL, %(default)s)",
    )
    parser.add_argument("--batch-size", type=int, default=50, help="items per POST /pictures")
    ns = parser.parse_args(argv)

    if ns.days is not None and (ns.start or ns.end):
        parser.error("use either --days or --start/--end, not both")
    if (ns.start is None) != (ns.end is None):
        parser.error("--start and --end must be given together")
    if ns.start is None and ns.days is None:
        ns.days = 30
    if ns.days is not None and ns.days < 1:
        parser.error("--days must be at least 1")
    if ns.start is not None and ns.start > ns.end:
        parser.error("--start must not be after --end")
    if ns.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    return ns


def apod_today() -> date:
    """Today in US Eastern time, the time zone APOD publishes in."""
    return datetime.now(ZoneInfo("America/New_York")).date()


def resolve_range(ns: argparse.Namespace) -> tuple[date, date]:
    if ns.start is not None:
        return ns.start, ns.end
    end = apod_today()
    return end - timedelta(days=ns.days - 1), end


def build_request_params(start: date, end: date, page: int) -> dict[str, str]:
    """Query parameters for one page of an APOD range; dates use the legacy ``YYMMDD`` code."""
    return {
        "date_from": start.strftime("%y%m%d"),
        "date_to": end.strftime("%y%m%d"),
        "per_page": str(PER_PAGE),
        "page": str(page),
    }


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def explanation_text(html: str) -> str:
    """The explanation as plain text: no tags or entities, no leading label, no appended notes."""
    extractor = _TextExtractor()
    extractor.feed(_APPENDED_NOTES.split(html, maxsplit=1)[0])
    extractor.close()
    text = " ".join("".join(extractor.parts).split())
    return _EXPLANATION_LABEL.sub("", text)


def keep_images(raw: Iterable[ApodEntry]) -> list[PictureItem]:
    """Keep complete image entries, mapped to the fields POST /pictures accepts."""
    kept: list[PictureItem] = []
    for entry in raw:
        explanation = explanation_text(entry.get("explanation") or "")
        image_url = entry.get("hdurl")
        if entry["media_type"] == "image" and entry["title"] and explanation and image_url:
            kept.append(
                {
                    "published_on": entry["date"],
                    "title": entry["title"],
                    "explanation": explanation,
                    "image_url": image_url,
                }
            )
    return kept


def batched[T](items: Sequence[T], size: int) -> Iterator[list[T]]:
    for i in range(0, len(items), size):
        yield list(items[i : i + size])


def fetch_apod(client: httpx.Client, start: date, end: date) -> list[ApodEntry]:
    """Every entry in the range, following the pages announced in ``X-WP-TotalPages``.

    Raises ``pydantic.ValidationError`` when a page is not a list of APOD entries.
    """
    entries: list[ApodEntry] = []
    page, total_pages = 1, 1
    while page <= total_pages:
        response = _get_with_retry(client, build_request_params(start, end, page))
        entries.extend(_apod_response.validate_json(response.content))
        total_pages = int(response.headers.get("X-WP-TotalPages", "1"))
        page += 1
    return entries


def _get_with_retry(client: httpx.Client, params: dict[str, str]) -> httpx.Response:
    """One page request, retried with exponential backoff on 429 and 5xx."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = client.get(settings.NASA_APOD_URL, params=params)
        if response.status_code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
            response.raise_for_status()
            return response
        retry_after = response.headers.get("Retry-After", "")
        wait = int(retry_after) if retry_after.isdigit() else 2**attempt
        log.warning("APOD returned %s; retrying in %ss", response.status_code, wait)
        time.sleep(wait)
    raise AssertionError("unreachable")


def describe_apod_error(error: Exception) -> str:
    """A short log message for a failed APOD request: the status alone for HTTP errors."""
    if isinstance(error, httpx.HTTPStatusError):
        response = error.response
        return f"HTTP {response.status_code} {response.reason_phrase}"
    return str(error)


def post_batches(
    client: httpx.Client, api_url: str, items: list[PictureItem], size: int
) -> tuple[int, int]:
    """POST ``items`` to ``{api_url}/pictures``; returns ``(upserted, failed_batches)``."""
    headers = {"X-API-Key": settings.API_KEY} if settings.API_KEY else {}
    upserted = failed = 0
    for n, batch in enumerate(batched(items, size), start=1):
        try:
            response = client.post(f"{api_url.rstrip('/')}/pictures", json=batch, headers=headers)
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            failed += 1
            log.error("batch %d failed: HTTP %s %s", n, e.response.status_code, e.response.text)
        except httpx.RequestError as e:
            failed += 1
            log.error("batch %d failed: cannot reach %s (%s)", n, api_url, e)
        else:
            upserted += len(response.json())
    return upserted, failed


class SecretMaskingFormatter(logging.Formatter):
    """Replaces ``api_key=<value>`` and every given secret with ``***`` in the formatted line.

    It masks the final text, so messages, arguments and tracebacks are all covered.
    """

    def __init__(self, fmt: str, secrets: Iterable[str | None]) -> None:
        super().__init__(fmt)
        self._secrets: list[str] = [s for s in secrets if s]

    def format(self, record: logging.LogRecord) -> str:
        text = _API_KEY_PARAM.sub(rf"\g<1>{MASK}", super().format(record))
        for secret in self._secrets:
            text = text.replace(secret, MASK)
        return text


def make_log_handler(stream: TextIO) -> logging.Handler:
    """A handler that masks the API's X-API-Key in everything it writes."""
    handler = logging.StreamHandler(stream)
    handler.setFormatter(SecretMaskingFormatter(LOG_FORMAT, [settings.API_KEY]))
    return handler


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, handlers=[make_log_handler(sys.stderr)])
    # httpx logs every request at INFO; the loader reports its own progress.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ns = parse_args(argv)
    start, end = resolve_range(ns)
    log.info("fetching APOD %s .. %s", start, end)

    with httpx.Client(timeout=60.0) as client:
        try:
            raw = fetch_apod(client, start, end)
        except (httpx.HTTPError, ValidationError) as e:
            log.error("APOD request failed: %s", describe_apod_error(e))
            return 1
        images = keep_images(raw)
        upserted, failed = post_batches(client, ns.api_url, images, ns.batch_size)

    log.info(
        "fetched=%d images=%d upserted=%d failed_batches=%d",
        len(raw),
        len(images),
        upserted,
        failed,
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
