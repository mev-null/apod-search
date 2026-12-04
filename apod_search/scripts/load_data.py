"""Load NASA APOD entries into the API.

Fetches a date range from the APOD API in one request, keeps the images and POSTs them to
``/pictures`` in batches (upsert on ``published_on``, so re-running is safe)::

    python -m apod_search.scripts.load_data --days 30
    python -m apod_search.scripts.load_data --start 2025-01-01 --end 2025-01-31

Exit code is 1 when the fetch or any batch fails.
"""

import argparse
import logging
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from datetime import date, datetime, timedelta
from typing import NotRequired, TypedDict
from zoneinfo import ZoneInfo

import httpx
from pydantic import TypeAdapter, ValidationError

from apod_search.config import settings

log = logging.getLogger("load_data")

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4


class ApodEntry(TypedDict):
    """One element of the APOD API response (only the fields this script reads).

    ``explanation`` and ``url`` are occasionally missing, e.g. for some videos.
    """

    date: str
    title: str
    media_type: str
    explanation: NotRequired[str]
    url: NotRequired[str]


class PictureItem(TypedDict):
    """One element of the POST /pictures request body."""

    published_on: str
    title: str
    explanation: str
    image_url: str


_apod_response = TypeAdapter(list[ApodEntry])


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m apod_search.scripts.load_data", description=__doc__.split("\n\n")[0]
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
    """APOD publishes on US Eastern time; a later local date is rejected as "in the future"."""
    return datetime.now(ZoneInfo("America/New_York")).date()


def resolve_range(ns: argparse.Namespace) -> tuple[date, date]:
    if ns.start is not None:
        return ns.start, ns.end
    end = apod_today()
    return end - timedelta(days=ns.days - 1), end


def build_request_params(start: date, end: date, api_key: str) -> dict[str, str]:
    """Query parameters for one APOD range request."""
    return {"api_key": api_key, "start_date": start.isoformat(), "end_date": end.isoformat()}


def keep_images(raw: Iterable[ApodEntry]) -> list[PictureItem]:
    """Keep complete image entries, mapped to the fields POST /pictures accepts."""
    kept: list[PictureItem] = []
    for entry in raw:
        explanation, url = entry.get("explanation"), entry.get("url")
        if entry["media_type"] == "image" and entry["title"] and explanation and url:
            kept.append(
                {
                    "published_on": entry["date"],
                    "title": entry["title"],
                    "explanation": explanation,
                    "image_url": url,
                }
            )
    return kept


def batched[T](items: Sequence[T], size: int) -> Iterator[list[T]]:
    for i in range(0, len(items), size):
        yield list(items[i : i + size])


def fetch_apod(client: httpx.Client, start: date, end: date) -> list[ApodEntry]:
    """One range request, retried with exponential backoff on 429 and 5xx.

    Raises ``pydantic.ValidationError`` when the response is not a list of APOD entries.
    """
    params = build_request_params(start, end, settings.NASA_API_KEY)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = client.get(settings.NASA_APOD_URL, params=params)
        if response.status_code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
            response.raise_for_status()
            return _apod_response.validate_json(response.content)
        retry_after = response.headers.get("Retry-After", "")
        wait = int(retry_after) if retry_after.isdigit() else 2**attempt
        log.warning("APOD returned %s; retrying in %ss", response.status_code, wait)
        time.sleep(wait)
    raise AssertionError("unreachable")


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


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ns = parse_args(argv)
    start, end = resolve_range(ns)
    log.info("fetching APOD %s .. %s", start, end)

    with httpx.Client(timeout=60.0) as client:
        try:
            raw = fetch_apod(client, start, end)
        except (httpx.HTTPError, ValidationError) as e:
            log.error("APOD request failed: %s", e)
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
