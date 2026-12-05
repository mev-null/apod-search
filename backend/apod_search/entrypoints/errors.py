"""Error responses: RFC 9457 Problem Details, and the one mapping from exceptions to HTTP.

Domain and service-layer exceptions know nothing about HTTP. Their status, ``code`` and title
are defined here only; the routers never catch them. ``code`` values are a contract with
clients: rename a member if needed, but never change a published value.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from apod_search.domain.errors import PictureNotFoundError
from apod_search.entrypoints.page_tokens import InvalidPageTokenError
from apod_search.service_layer.errors import (
    EmbeddingUnavailableError,
    PictureSourceUnavailableError,
    StorageUnavailableError,
)

logger = logging.getLogger(__name__)

PROBLEM_JSON = "application/problem+json"
# Seconds a client should wait before retrying after a 503: long enough for a database restart
# or a model load to make progress, short enough not to stall a retrying client.
RETRY_AFTER_SECONDS = 5


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "validation_error"
    INVALID_PAGE_TOKEN = "invalid_page_token"
    BAD_REQUEST = "bad_request"  # any other 4xx raised by the framework
    PICTURE_NOT_FOUND = "picture_not_found"
    NOT_FOUND = "not_found"  # unknown path
    METHOD_NOT_ALLOWED = "method_not_allowed"
    STORAGE_UNAVAILABLE = "storage_unavailable"
    EMBEDDING_UNAVAILABLE = "embedding_unavailable"
    PICTURE_SOURCE_UNAVAILABLE = "picture_source_unavailable"
    INTERNAL_ERROR = "internal_error"


@dataclass(frozen=True)
class ErrorSpec:
    status: int
    code: ErrorCode
    title: str


ERROR_SPECS: dict[type[Exception], ErrorSpec] = {
    InvalidPageTokenError: ErrorSpec(400, ErrorCode.INVALID_PAGE_TOKEN, "Invalid page token"),
    PictureNotFoundError: ErrorSpec(404, ErrorCode.PICTURE_NOT_FOUND, "Picture not found"),
    StorageUnavailableError: ErrorSpec(503, ErrorCode.STORAGE_UNAVAILABLE, "Storage unavailable"),
    EmbeddingUnavailableError: ErrorSpec(
        503, ErrorCode.EMBEDDING_UNAVAILABLE, "Embedding model unavailable"
    ),
    PictureSourceUnavailableError: ErrorSpec(
        502, ErrorCode.PICTURE_SOURCE_UNAVAILABLE, "Picture source unavailable"
    ),
}

INTERNAL_ERROR_SPEC = ErrorSpec(500, ErrorCode.INTERNAL_ERROR, "Internal server error")
VALIDATION_ERROR_SPEC = ErrorSpec(422, ErrorCode.VALIDATION_ERROR, "Validation error")

# HTTPException raised by the framework (unknown path, wrong method).
HTTP_EXCEPTION_CODES: dict[int, ErrorCode] = {
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
}


def find_error_spec(exc: Exception) -> ErrorSpec:
    """The spec registered for ``exc``'s class or its nearest registered base class."""
    for cls in type(exc).__mro__:
        if cls in ERROR_SPECS:
            return ERROR_SPECS[cls]
    return INTERNAL_ERROR_SPEC


class FieldViolation(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class ProblemDetails(BaseModel):
    """RFC 9457 members plus the extensions ``code`` and ``errors`` (422 only)."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    code: ErrorCode
    errors: list[FieldViolation] | None = None


def problem_responses(*statuses: int) -> dict[int | str, dict[str, object]]:
    """OpenAPI ``responses`` entries documenting the given error statuses as ProblemDetails.

    FastAPI files the model under ``application/json``; ``move_problems_to_problem_json`` then
    moves it to the media type actually sent.
    """
    return {s: {"model": ProblemDetails, "description": HTTPStatus(s).phrase} for s in statuses}


def move_problems_to_problem_json(openapi: dict[str, object]) -> None:
    """Document every 4xx/5xx response body as ``application/problem+json`` (in place)."""
    paths = openapi.get("paths")
    for path_item in paths.values() if isinstance(paths, dict) else ():
        for operation in path_item.values():
            responses = operation.get("responses", {}) if isinstance(operation, dict) else {}
            for status_code, response in responses.items():
                content = response.get("content", {})
                if str(status_code)[:1] in "45" and "application/json" in content:
                    content[PROBLEM_JSON] = content.pop("application/json")


def _problem(
    spec: ErrorSpec,
    detail: str | None = None,
    errors: list[FieldViolation] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ProblemDetails(
        title=spec.title, status=spec.status, detail=detail, code=spec.code, errors=errors
    )
    headers = dict(headers or {})
    if spec.status == status.HTTP_503_SERVICE_UNAVAILABLE:
        headers["Retry-After"] = str(RETRY_AFTER_SECONDS)
    return JSONResponse(
        body.model_dump(mode="json", exclude_none=True),
        status_code=spec.status,
        media_type=PROBLEM_JSON,
        headers=headers,
    )


async def handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    """DomainError and DependencyUnavailableError, through ERROR_SPECS."""
    spec = find_error_spec(exc)
    if spec is INTERNAL_ERROR_SPEC:
        return await handle_unexpected_error(request, exc)
    if spec.status >= 500:
        logger.warning("%s: %s", spec.code, exc, exc_info=exc.__cause__)
    return _problem(spec, detail=str(exc))


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # The offending input is deliberately not echoed back.
    errors = [
        FieldViolation(loc=list(e["loc"]), msg=e["msg"], type=e["type"]) for e in exc.errors()
    ]
    return _problem(VALIDATION_ERROR_SPEC, errors=errors)


async def handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    if exc.status_code >= 500:
        return await handle_unexpected_error(request, exc)
    code = HTTP_EXCEPTION_CODES.get(exc.status_code, ErrorCode.BAD_REQUEST)
    spec = ErrorSpec(exc.status_code, code, HTTPStatus(exc.status_code).phrase)
    detail = exc.detail if isinstance(exc.detail, str) else None
    return _problem(spec, detail=detail, headers=exc.headers)


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """500 without any detail of the exception; the traceback goes to the log only."""
    logger.error("unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return _problem(INTERNAL_ERROR_SPEC)
