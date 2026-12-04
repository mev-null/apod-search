from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from apod_search.entrypoints import schemas
from apod_search.entrypoints.dependencies import UnitOfWorkDep
from apod_search.entrypoints.errors import problem_responses
from apod_search.service_layer import services

router = APIRouter(prefix="/pictures", tags=["pictures"])


@router.get("", response_model=list[schemas.PictureRead], responses=problem_responses(422, 503))
async def list_pictures(
    uow: UnitOfWorkDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """保存済みの写真を `published_on` の新しい順に返す。"""
    return await services.list_pictures(limit, offset, uow)


@router.get(
    "/{picture_id}",
    response_model=schemas.PictureRead,
    responses=problem_responses(404, 422, 503),
)
async def get_picture(picture_id: UUID, uow: UnitOfWorkDep):
    return await services.get_picture(picture_id, uow)
