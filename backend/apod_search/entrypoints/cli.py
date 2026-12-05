"""Command line entry point: ingest a date range of NASA APOD pictures, or re-embed the stored ones.

    python -m apod_search.entrypoints.cli --days 30
    python -m apod_search.entrypoints.cli --start 2025-01-01 --end 2025-01-31
    python -m apod_search.entrypoints.cli --reembed

Each page of the source is ingested in its own transaction (upsert on ``published_on``, so
re-running is safe). ``--reembed`` embeds every stored picture again with the configured model,
in one transaction, without reading the source. Exit code is 1 when a page cannot be fetched or
stored, or when the stored vectors were made by another model.
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from apod_search.adapters.apod_client import ApodClient
from apod_search.adapters.database import engine
from apod_search.config import settings
from apod_search.entrypoints.dependencies import get_embedder, get_unit_of_work
from apod_search.service_layer import services
from apod_search.service_layer.errors import DependencyUnavailableError, EmbeddingMismatchError

log = logging.getLogger("apod_search.ingest")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m apod_search.entrypoints.cli",
        description="Ingest a date range of NASA APOD pictures.",
    )
    parser.add_argument(
        "--days", type=int, help="ingest the last N days, today included (default 30)"
    )
    parser.add_argument("--start", type=date.fromisoformat, help="first date, YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="last date, YYYY-MM-DD")
    parser.add_argument(
        "--reembed",
        action="store_true",
        help="embed the stored pictures again with the configured model; ingests nothing",
    )
    ns = parser.parse_args(argv)

    if ns.reembed:
        if ns.days is not None or ns.start or ns.end:
            parser.error("--reembed takes no dates")
        return ns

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
    return ns


def apod_today() -> date:
    """Today in US Eastern time, the time zone APOD publishes in."""
    return datetime.now(ZoneInfo("America/New_York")).date()


def resolve_range(ns: argparse.Namespace) -> tuple[date, date]:
    if ns.start is not None:
        return ns.start, ns.end
    end = apod_today()
    return end - timedelta(days=ns.days - 1), end


async def run(start: date, end: date) -> int:
    log.info("ingesting APOD %s .. %s", start, end)
    try:
        embedder = await asyncio.to_thread(get_embedder)
        async with httpx.AsyncClient(timeout=60.0) as http:
            source = ApodClient(http, str(settings.NASA_APOD_URL))
            stored = await services.import_pictures(
                start, end, source, get_unit_of_work(), embedder
            )
    except EmbeddingMismatchError as e:
        log.error("ingest failed: %s; run with --reembed first", e)
        return 1
    except DependencyUnavailableError as e:
        log.error("ingest failed: %s", e)
        return 1
    finally:
        await engine.dispose()
    log.info("stored=%d", stored)
    return 0


async def reembed() -> int:
    try:
        embedder = await asyncio.to_thread(get_embedder)
        log.info("re-embedding the stored pictures with %r", embedder.model_name)
        count = await services.reembed_pictures(
            get_unit_of_work(),
            embedder,
            on_progress=lambda done, total: log.info("re-embedded %d/%d", done, total),
        )
    except (DependencyUnavailableError, EmbeddingMismatchError) as e:
        log.error("re-embedding failed: %s", e)
        return 1
    finally:
        await engine.dispose()
    log.info("re-embedded=%d", count)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # httpx logs every request at INFO; the command reports its own progress.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ns = parse_args(argv)
    if ns.reembed:
        return asyncio.run(reembed())
    start, end = resolve_range(ns)
    return asyncio.run(run(start, end))


if __name__ == "__main__":
    sys.exit(main())
