"""The ASGI application, re-exported as the uvicorn target ``apod_search.main:app``."""

from apod_search.entrypoints.app import app

__all__ = ["app"]
