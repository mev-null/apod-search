from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from api import crud, schemas
from api.database import get_async_db
from api.embeddings import Embedder, get_embedder
from api.models import NasaApodInput

router = APIRouter()


@router.post("/data", response_model=list[schemas.SearchResultItem], tags=["Data Management"])
async def load_data(
    items: list[NasaApodInput],
    db: AsyncSession = Depends(get_async_db),
    embedder: Embedder = Depends(get_embedder),
):
    """
    APODデータのリストを受け取り、ベクトル埋め込みを生成してデータベースに保存

    Args:
      items (list[NasaApodInput]): それぞれが`title`, `explanation`, `url`, `date`を持つオブジェクトのリスト。
      db (AsyncSession): データベースへの非同期セッション。

    Returns:
      list[models.Apod]: データベースへの保存に成功した項目のリスト。各項目はSQLAlchemyのモデルオブジェクト
    """
    # 1. explanationテキストをまとめてベクトル化 (CPU処理のためスレッドプールで実行)
    embeddings = await run_in_threadpool(embedder.embed, [item.explanation for item in items])

    created_items = []
    for item, embedding in zip(items, embeddings, strict=True):
        # 2. 保存用のPydanticスキーマインスタンスを作成
        item_to_save = schemas.DataSave(
            title=item.title,
            explanation=item.explanation,
            url=item.url,
            date=item.date,
            embedding=embedding,
        )

        # 3. CRUD関数を呼び出してデータベースに保存
        created_item = await crud.create_item(db=db, item=item_to_save)
        created_items.append(created_item)

    return created_items


@router.delete("/data", status_code=200, tags=["Data Management"])
async def delete_item(
    item_to_delete: schemas.ItemToDelete, db: AsyncSession = Depends(get_async_db)
):
    """
    Deletes a specific item from the database based on its title, date, and url.
    """
    deleted_item = await crud.delete_item_by_details(db, item_to_delete)

    if deleted_item is None:
        raise HTTPException(status_code=404, detail="Item not found")

    return {
        "message": "Item deleted successfully",
        "deleted_item": {
            "title": deleted_item.title,
            "date": deleted_item.date,
            "url": deleted_item.url,
        },
    }
