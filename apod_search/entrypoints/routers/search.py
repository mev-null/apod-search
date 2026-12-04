from fastapi import APIRouter

from apod_search.entrypoints import schemas
from apod_search.entrypoints.dependencies import EmbedderDep, UnitOfWorkDep
from apod_search.entrypoints.errors import problem_responses
from apod_search.service_layer import services

router = APIRouter(tags=["search"])


@router.post(
    "/search",
    response_model=list[schemas.SearchHitRead],
    responses=problem_responses(422, 503),
)
async def search(request_body: schemas.SearchRequest, uow: UnitOfWorkDep, embedder: EmbedderDep):
    """検索文に意味の近い写真を、コサイン類似度 (`score`) の高い順に返す。"""
    hits = await services.search_pictures(request_body.query, request_body.limit, uow, embedder)
    return [
        schemas.SearchHitRead(
            **schemas.PictureRead.model_validate(hit.picture).model_dump(), score=hit.score
        )
        for hit in hits
    ]
