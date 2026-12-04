"""Load NASA APOD entries into the API.

Fetches a date range from the APOD API in one request, keeps the images and POSTs them to
``/data`` in batches (upsert on ``date``, so re-running is safe)::

    python -m api.scripts.load_data --days 30
    python -m api.scripts.load_data --start 2025-01-01 --end 2025-01-31

Exit code is 1 when the fetch or any batch fails.
"""

import argparse
import logging
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from api.settings import settings

log = logging.getLogger("load_data")

NASA_APOD_URL = "https://api.nasa.gov/planetary/apod"
FIELDS = ("date", "title", "explanation", "url")
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m api.scripts.load_data", description=__doc__.split("\n\n")[0]
    )
    parser.add_argument(
        "--days", type=int, help="load the last N days, today included (default 30)"
    )
    parser.add_argument("--start", type=date.fromisoformat, help="first date, YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="last date, YYYY-MM-DD")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000", help="base URL of the API")
    parser.add_argument("--batch-size", type=int, default=50, help="items per POST /data")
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


def keep_images(raw: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep complete image entries, projected to the fields POST /data accepts."""
    return [
        {k: item[k] for k in FIELDS}
        for item in raw
        if item.get("media_type") == "image" and all(item.get(k) for k in FIELDS)
    ]


def batched[T](items: Sequence[T], size: int) -> Iterator[list[T]]:
    for i in range(0, len(items), size):
        yield list(items[i : i + size])


def fetch_apod(client: httpx.Client, start: date, end: date) -> list[dict[str, Any]]:
    """One range request, retried with exponential backoff on 429 and 5xx."""
    params = build_request_params(start, end, settings.NASA_API_KEY)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = client.get(NASA_APOD_URL, params=params)
        if response.status_code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
            response.raise_for_status()
            return response.json()
        retry_after = response.headers.get("Retry-After", "")
        wait = int(retry_after) if retry_after.isdigit() else 2**attempt
        log.warning("APOD returned %s; retrying in %ss", response.status_code, wait)
        time.sleep(wait)
    raise AssertionError("unreachable")


def post_batches(
    client: httpx.Client, api_url: str, items: list[dict], size: int
) -> tuple[int, int]:
    """POST ``items`` to ``{api_url}/data``; returns ``(upserted, failed_batches)``."""
    headers = {"X-API-Key": settings.API_KEY} if settings.API_KEY else {}
    upserted = failed = 0
    for n, batch in enumerate(batched(items, size), start=1):
        try:
            response = client.post(f"{api_url.rstrip('/')}/data", json=batch, headers=headers)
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
        except httpx.HTTPError as e:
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
