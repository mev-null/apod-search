from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool

from apod_search import crud, schemas
from apod_search.database import DbSession
from apod_search.embeddings import EmbedderDep
from apod_search.security import require_api_key

router = APIRouter(prefix="/pictures", tags=["pictures"])


@router.post(
    "",
    response_model=list[schemas.PictureRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
async def upsert_pictures(
    pictures: list[schemas.PictureCreate], db: DbSession, embedder: EmbedderDep
):
    """APOD の写真を受け取り、説明文を埋め込んで保存する。

    同じ `published_on` の写真が既にあれば上書きする (`id` は維持)。
    全件を 1 つのトランザクションで登録する。
    """
    embeddings = await run_in_threadpool(embedder.embed, [p.explanation for p in pictures])
    return await crud.upsert_items(db, pictures, embeddings)


@router.get("", response_model=list[schemas.PictureRead])
async def list_pictures(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """保存済みの写真を `published_on` の新しい順に返す。"""
    return await crud.list_items(db, limit=limit, offset=offset)


@router.get("/{picture_id}", response_model=schemas.PictureRead)
async def get_picture(picture_id: UUID, db: DbSession):
    picture = await crud.get_item(db, picture_id)
    if picture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="picture not found")
    return picture


@router.delete(
    "/{picture_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_api_key)],
)
async def delete_picture(picture_id: UUID, db: DbSession) -> Response:
    if not await crud.delete_item(db, picture_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="picture not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
