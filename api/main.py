from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from api.embeddings import get_embedder
from api.routers import data, search
from api.settings import settings

openapi_tags = [
    {
        "name": "APOD",
        "description": "NASA APOD への参考リンク",
        "externalDocs": {
            "description": "APOD Archive",
            "url": "https://apod.nasa.gov/apod/archivepix.html",
        },
    }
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


@app.get("/")
def read_root():
    return {"message": "Welcome to the NASA Vector Search API!"}


app.include_router(search.router)
app.include_router(data.router)
