from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession

import schemas, crud
from database import get_async_db
from api.embeddings import Embedder, get_embedder

router = APIRouter()


@router.post("/search", response_model=List[schemas.SearchResultItem])
async def search(
    request_body: schemas.SearchQuery,
    db: AsyncSession = Depends(get_async_db),
    embedder: Embedder = Depends(get_embedder),
):
    """
    ユーザーからの検索クエリを元に、データベースから類似画像を検索

    Args:
      -request_body (schemas.SearchQuery): `query` (検索テキスト) と `limit`(取得件数) を含むリクエストボディ。
      -db (AsyncSession): データベースへの非同期セッション。

    Returns:
      List[schemas.SearchResultItem]: 検索結果のリスト。各項目は`title`,`date`, `url`を含むJSONオブジェクトに整形

    """
    (query_embedding,) = await run_in_threadpool(embedder.embed, [request_body.query])
    results = await crud.search_vector(db, query_embedding, request_body.limit)

    return results
