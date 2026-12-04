from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from apod_search import schemas
from apod_search.database import UnitOfWorkDep
from apod_search.domain.errors import PictureNotFoundError
from apod_search.domain.model import PictureDraft
from apod_search.embeddings import EmbedderDep
from apod_search.security import require_api_key
from apod_search.service_layer import services

router = APIRouter(prefix="/pictures", tags=["pictures"])


@router.post(
    "",
    response_model=list[schemas.PictureRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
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


@router.get("", response_model=list[schemas.PictureRead])
async def list_pictures(
    uow: UnitOfWorkDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """保存済みの写真を `published_on` の新しい順に返す。"""
    return await services.list_pictures(limit, offset, uow)


@router.get("/{picture_id}", response_model=schemas.PictureRead)
async def get_picture(picture_id: UUID, uow: UnitOfWorkDep):
    try:
        return await services.get_picture(picture_id, uow)
    except PictureNotFoundError as e:  # interim: an exception handler takes this over
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="picture not found") from e


@router.delete(
    "/{picture_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_api_key)],
)
async def delete_picture(picture_id: UUID, uow: UnitOfWorkDep) -> Response:
    try:
        await services.delete_picture(picture_id, uow)
    except PictureNotFoundError as e:  # interim: an exception handler takes this over
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="picture not found") from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
