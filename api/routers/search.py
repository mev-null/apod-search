from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from api import crud, schemas
from api.database import DbSession
from api.embeddings import EmbedderDep

router = APIRouter(tags=["search"])


@router.post("/search", response_model=list[schemas.SearchResultItem])
async def search(request_body: schemas.SearchQuery, db: DbSession, embedder: EmbedderDep):
    """検索文に意味の近い項目を、コサイン類似度 (`score`) の高い順に返す。"""
    (query_embedding,) = await run_in_threadpool(embedder.embed, [request_body.query])
    hits = await crud.search(db, query_embedding, request_body.limit)
    return [
        schemas.SearchResultItem(**schemas.ApodOut.model_validate(row).model_dump(), score=score)
        for row, score in hits
    ]
