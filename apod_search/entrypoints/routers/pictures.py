from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from apod_search.domain.model import PictureDraft
from apod_search.entrypoints import schemas
from apod_search.entrypoints.dependencies import EmbedderDep, UnitOfWorkDep, require_api_key
from apod_search.entrypoints.errors import problem_responses
from apod_search.service_layer import services

router = APIRouter(prefix="/pictures", tags=["pictures"])


@router.post(
    "",
    response_model=list[schemas.PictureRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
    responses=problem_responses(401, 422, 503),
)
async def upsert_pictures(
    pictures: list[schemas.PictureCreate], uow: UnitOfWorkDep, embedder: EmbedderDep
):
    """APOD の写真を受け取り、説明文を埋め込んで保存する。

    同じ `published_on` の写真が既にあれば上書きする (`id` は維持)。
    全件を 1 つのトランザクションで登録する。
    """
    drafts = [
        PictureDraft(
            published_on=p.published_on,
            title=p.title,
            explanation=p.explanation,
            image_url=p.image_url,
        )
        for p in pictures
    ]
    return await services.ingest_pictures(drafts, uow, embedder)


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


@router.delete(
    "/{picture_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_api_key)],
    responses=problem_responses(401, 404, 422, 503),
)
async def delete_picture(picture_id: UUID, uow: UnitOfWorkDep) -> Response:
    await services.delete_picture(picture_id, uow)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
