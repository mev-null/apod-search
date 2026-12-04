"""Start-up checks of the app."""

import pytest

from apod_search.config import settings
from apod_search.entrypoints.app import app, lifespan


async def test_the_app_refuses_to_start_without_an_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "API_KEY", "")
    with pytest.raises(RuntimeError, match="API_KEY must be set"):
        async with lifespan(app):
            pass
