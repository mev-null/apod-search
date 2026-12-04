from fastapi import APIRouter

from apod_search import schemas
from apod_search.database import UnitOfWorkDep
from apod_search.domain.model import SearchHit
from apod_search.embeddings import EmbedderDep

router = APIRouter(tags=["search"])


@router.post("/search", response_model=list[schemas.SearchHitRead])
async def search(request_body: schemas.SearchRequest, uow: UnitOfWorkDep, embedder: EmbedderDep):
    """検索文に意味の近い写真を、コサイン類似度 (`score`) の高い順に返す。"""
    (query_embedding,) = await embedder.embed([request_body.query])
    async with uow:
        nearest = await uow.pictures.find_nearest(query_embedding, request_body.limit)
    hits = [SearchHit.from_distance(picture, distance) for picture, distance in nearest]
    return [
        schemas.SearchHitRead(
            **schemas.PictureRead.model_validate(hit.picture).model_dump(), score=hit.score
        )
        for hit in hits
    ]
