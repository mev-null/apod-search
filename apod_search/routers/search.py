from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from apod_search import crud, schemas
from apod_search.database import DbSession
from apod_search.embeddings import EmbedderDep

router = APIRouter(tags=["search"])


@router.post("/search", response_model=list[schemas.SearchHitRead])
async def search(request_body: schemas.SearchRequest, db: DbSession, embedder: EmbedderDep):
    """検索文に意味の近い写真を、コサイン類似度 (`score`) の高い順に返す。"""
    (query_embedding,) = await run_in_threadpool(embedder.embed, [request_body.query])
    hits = await crud.search(db, query_embedding, request_body.limit)
    return [
        schemas.SearchHitRead(**schemas.PictureRead.model_validate(row).model_dump(), score=score)
        for row, score in hits
    ]
