import secrets
from typing import Annotated

from fastapi import Header, HTTPException, status

from apod_search.config import settings


async def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Guard for write endpoints.

    When ``settings.API_KEY`` is empty (local development) every request passes; otherwise the
    ``X-API-Key`` header must match it (compared in constant time).
    """
    expected = settings.API_KEY
    if not expected:
        return
    if x_api_key is None or not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing X-API-Key",
            headers={"WWW-Authenticate": "APIKey"},
        )
