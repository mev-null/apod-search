import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apod_search.config import settings
from apod_search.entrypoints.dependencies import get_embedder
from apod_search.entrypoints.routers import health, pictures, search

openapi_tags = [
    {"name": "search", "description": "意味の近い APOD の写真を検索する"},
    {
        "name": "pictures",
        "description": "APOD の写真の登録・取得・削除 (登録と削除は API キーで保護できる)",
        "externalDocs": {
            "description": "APOD Archive",
            "url": "https://apod.nasa.gov/apod/archivepix.html",
        },
    },
    {"name": "ops", "description": "稼働状況の確認"},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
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

# Read-mostly demo API: any origin may call it; writes are guarded by X-API-Key instead.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/", tags=["ops"])
def read_root():
    return {"message": "NASA APOD Vector Search API", "docs": "/docs"}


app.include_router(search.router)
app.include_router(pictures.router)
app.include_router(health.router)
