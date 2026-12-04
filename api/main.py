from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from api.embeddings import get_embedder
from api.routers import data, ops, search
from api.settings import settings

openapi_tags = [
    {"name": "search", "description": "意味の近い APOD の項目を検索する"},
    {
        "name": "data",
        "description": "APOD の項目の登録・取得・削除 (登録と削除は API キーで保護できる)",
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
    embedder = await run_in_threadpool(get_embedder)
    if embedder.dim != settings.EMBEDDING_DIM:
        raise RuntimeError(
            f"embedding model {settings.EMBEDDING_MODEL!r} produces {embedder.dim}-d vectors, "
            f"but EMBEDDING_DIM is {settings.EMBEDDING_DIM}; changing the model needs a migration"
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
app.include_router(data.router)
app.include_router(ops.router)
