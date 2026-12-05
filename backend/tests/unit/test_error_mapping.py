"""entrypoints/errors.py: the exception-to-HTTP mapping is complete and consistent."""

import pytest
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from apod_search.domain.errors import DomainError
from apod_search.entrypoints.errors import (
    ERROR_SPECS,
    HTTP_EXCEPTION_CODES,
    INTERNAL_ERROR_SPEC,
    VALIDATION_ERROR_SPEC,
    ErrorCode,
    find_error_spec,
    handle_http_exception,
)
from apod_search.service_layer.errors import DependencyUnavailableError


def descendants(cls: type[Exception]) -> set[type[Exception]]:
    found: set[type[Exception]] = set()
    for sub in cls.__subclasses__():
        found |= {sub} | descendants(sub)
    return found


@pytest.mark.parametrize("base", [DomainError, DependencyUnavailableError])
def test_every_application_exception_is_mapped(base: type[Exception]) -> None:
    unmapped = {cls.__name__ for cls in descendants(base) if cls not in ERROR_SPECS}
    assert not unmapped, f"add to ERROR_SPECS: {sorted(unmapped)}"


def test_every_error_code_is_produced_somewhere() -> None:
    produced = (
        {spec.code for spec in ERROR_SPECS.values()}
        | set(HTTP_EXCEPTION_CODES.values())
        | {INTERNAL_ERROR_SPEC.code, VALIDATION_ERROR_SPEC.code, ErrorCode.BAD_REQUEST}
    )
    assert produced == set(ErrorCode)


def test_unregistered_exception_falls_back_to_internal_error() -> None:
    assert find_error_spec(ValueError("x")) is INTERNAL_ERROR_SPEC


async def test_other_client_errors_become_bad_request() -> None:
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    response = await handle_http_exception(request, StarletteHTTPException(409, "conflict"))
    assert response.status_code == 409
    assert response.media_type == "application/problem+json"
    assert b'"code":"bad_request"' in response.body
