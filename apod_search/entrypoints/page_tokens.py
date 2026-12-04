"""Page tokens of the list and search methods (AIP-158).

A token records where the previous page ended. Clients must treat it as opaque; it is URL-safe
base64 of JSON, so its format can change without changing the API.
"""

import base64
import datetime as dt
import hashlib
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError


class InvalidPageTokenError(Exception):
    """The page token is malformed or belongs to a request with other arguments."""


class _Token(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ListPageToken(_Token):
    """The next page of the list starts before ``before``."""

    before: dt.date


class SearchPageToken(_Token):
    """The next page of a search of the query hashed in ``query`` starts after the result at
    cosine distance ``distance`` of picture ``picture_id``."""

    query: str
    distance: float
    picture_id: UUID

    @staticmethod
    def query_digest(query: str) -> str:
        return hashlib.sha256(query.encode()).hexdigest()[:16]


def encode(token: _Token) -> str:
    return base64.urlsafe_b64encode(token.model_dump_json().encode()).decode().rstrip("=")


def decode[T: _Token](raw: str, token_type: type[T]) -> T:
    try:
        payload = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        return token_type.model_validate_json(payload)
    except (ValueError, ValidationError) as e:
        raise InvalidPageTokenError("the page token is not valid for this request") from e
