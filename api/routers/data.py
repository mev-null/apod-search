from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool

from api import crud, schemas
from api.database import DbSession
from api.embeddings import EmbedderDep
from api.security import require_api_key

router = APIRouter(prefix="/data", tags=["data"])


@router.post(
    "",
    response_model=list[schemas.ApodOut],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
async def upsert_data(items: list[schemas.ApodIn], db: DbSession, embedder: EmbedderDep):
    """APOD の項目を受け取り、説明文を埋め込んで保存する。

    同じ `date` の項目が既にあれば上書きする (`id` は維持)。
    全件を 1 つのトランザクションで登録する。
    """
    embeddings = await run_in_threadpool(embedder.embed, [item.explanation for item in items])
    return await crud.upsert_items(db, items, embeddings)


@router.get("", response_model=list[schemas.ApodOut])
async def list_data(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """保存済みの項目を `date` の新しい順に返す。"""
    return await crud.list_items(db, limit=limit, offset=offset)


@router.get("/{item_id}", response_model=schemas.ApodOut)
async def get_data(item_id: UUID, db: DbSession):
    item = await crud.get_item(db, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="item not found")
    return item


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_api_key)],
)
async def delete_data(item_id: UUID, db: DbSession) -> Response:
    if not await crud.delete_item(db, item_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="item not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
