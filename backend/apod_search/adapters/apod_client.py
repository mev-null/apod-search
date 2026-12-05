"""Client of NASA's APOD Basic JSON API.

Documented in "APOD Feed And API User Guide",
https://api.nasa.gov/assets/files/apod/APOD-APIs-and-RSS-info.pdf
"""

import asyncio
import logging
import re
from collections.abc import AsyncIterator, Iterable
from datetime import date
from html.parser import HTMLParser
from typing import NotRequired, TypedDict

import httpx
from pydantic import TypeAdapter, ValidationError

from apod_search.domain.model import PictureDraft
from apod_search.service_layer.errors import PictureSourceUnavailableError

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4
PER_PAGE = 25  # the API's maximum

# The notes APOD appends after the explanation (lectures, "Explore the Universe", ...) start
# after a blank line.
_APPENDED_NOTES = re.compile(r"<br\s*/?>\s*<br\s*/?>", re.IGNORECASE)
_EXPLANATION_LABEL = re.compile(r"^(?:\s*Explanation\s*:\s*)+")
# The source puts a space after every link, so removing the tags leaves spaces before
# punctuation and possessives ("Cepheus .", "NASA 's") and inside brackets ("( M31 )").
_SPACE_BEFORE = re.compile(r"\s+(?=[.,;:?!)\]”]|['’]s\b)")
_SPACE_AFTER = re.compile(r"(?<=[(\[“])\s+")


class ApodEntry(TypedDict):
    """One element of the response (only the fields read here).

    ``explanation`` is HTML. ``hdurl`` is the image; ``url`` is the article page, not the image.
    """

    date: str
    title: str
    media_type: str
    explanation: NotRequired[str | None]
    hdurl: NotRequired[str | None]


_apod_page = TypeAdapter(list[ApodEntry])


def build_request_params(start: date, end: date, page: int) -> dict[str, str]:
    """Query parameters for one page of a range; dates use the legacy ``YYMMDD`` code."""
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
    text = _SPACE_AFTER.sub("", _SPACE_BEFORE.sub("", text))
    return _EXPLANATION_LABEL.sub("", text)


def to_drafts(entries: Iterable[ApodEntry]) -> list[PictureDraft]:
    """The image entries that have a title, an explanation and an image, as drafts."""
    drafts: list[PictureDraft] = []
    for entry in entries:
        explanation = explanation_text(entry.get("explanation") or "")
        image_url = entry.get("hdurl")
        if entry["media_type"] == "image" and entry["title"] and explanation and image_url:
            drafts.append(
                PictureDraft(
                    published_on=date.fromisoformat(entry["date"]),
                    title=entry["title"],
                    explanation=explanation,
                    image_url=image_url,
                )
            )
    return drafts


class ApodClient:
    """PictureSource on the APOD API; retries 429 and 5xx with exponential backoff."""

    def __init__(self, http: httpx.AsyncClient, url: str) -> None:
        self._http = http
        self._url = url

    async def pages(self, start: date, end: date) -> AsyncIterator[list[PictureDraft]]:
        """The drafts of each page in turn, following ``X-WP-TotalPages``.

        Raises ``PictureSourceUnavailableError`` when a page cannot be fetched or parsed.
        """
        page, total_pages = 1, 1
        while page <= total_pages:
            response = await self._get(build_request_params(start, end, page))
            try:
                entries = _apod_page.validate_json(response.content)
            except ValidationError as e:
                raise PictureSourceUnavailableError("APOD returned an unexpected page") from e
            yield to_drafts(entries)
            total_pages = int(response.headers.get("X-WP-TotalPages", "1"))
            page += 1

    async def _get(self, params: dict[str, str]) -> httpx.Response:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = await self._http.get(self._url, params=params)
            except httpx.RequestError as e:
                raise PictureSourceUnavailableError(f"cannot reach APOD ({e})") from e
            if response.status_code in RETRY_STATUSES and attempt < MAX_ATTEMPTS:
                retry_after = response.headers.get("Retry-After", "")
                wait = int(retry_after) if retry_after.isdigit() else 2**attempt
                log.warning("APOD returned %s; retrying in %ss", response.status_code, wait)
                await asyncio.sleep(wait)
                continue
            if response.is_error:
                raise PictureSourceUnavailableError(
                    f"APOD returned HTTP {response.status_code} {response.reason_phrase}"
                )
            return response
        raise AssertionError("unreachable")
