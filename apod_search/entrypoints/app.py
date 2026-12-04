import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from starlette.exceptions import HTTPException as StarletteHTTPException

from apod_search.config import settings
from apod_search.domain.errors import DomainError
from apod_search.entrypoints.dependencies import get_embedder
from apod_search.entrypoints.errors import (
    handle_app_error,
    handle_http_exception,
    handle_unexpected_error,
    handle_validation_error,
    move_problems_to_problem_json,
)
from apod_search.entrypoints.routers import health, pictures, search
from apod_search.service_layer.errors import DependencyUnavailableError

openapi_tags = [
    {"name": "search", "description": "意味の近い APOD の写真を検索する"},
    {
        "name": "pictures",
        "description": "APOD の写真の登録・取得・削除 (登録と削除は管理者のみ。X-API-Key が必要)",
        "externalDocs": {
            "description": "APOD Archive",
            "url": "https://apod.nasa.gov/apod/archivepix.html",
        },
    },
    {"name": "ops", "description": "稼働状況の確認"},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.API_KEY:
        raise RuntimeError("API_KEY must be set: it protects writes to /pictures")
    # Load the model once at startup (not at import time) and fail fast if its dimension does
    # not match the database column.
    embedder = await asyncio.to_thread(get_embedder)
    if embedder.dimension != settings.EMBEDDING_DIM:
        raise RuntimeError(
            f"embedding model {settings.EMBEDDING_MODEL!r} produces "
            f"{embedder.dimension}-d vectors, but EMBEDDING_DIM is {settings.EMBEDDING_DIM}; "
            "changing the model needs a migration"
        )
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Astronomy Picture of the Day Vector Search",
    description="APOD(Astronomy Picture of the Day)の画像検索エンジン",
    openapi_tags=openapi_tags,
)

# Any origin may call the API; writes are guarded by X-API-Key instead.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/", tags=["ops"])
def read_root():
    return {"message": "NASA APOD Vector Search API", "docs": "/docs"}


app.include_router(search.router)
app.include_router(pictures.router)
app.include_router(health.router)

# Register the exception handlers.
app.add_exception_handler(DomainError, handle_app_error)
app.add_exception_handler(DependencyUnavailableError, handle_app_error)
app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_exception_handler(StarletteHTTPException, handle_http_exception)
app.add_exception_handler(Exception, handle_unexpected_error)


def openapi() -> dict[str, object]:
    """The generated schema, with error bodies under the media type actually sent."""
    if app.openapi_schema is None:
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
            tags=app.openapi_tags,
        )
        move_problems_to_problem_json(schema)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = openapi
