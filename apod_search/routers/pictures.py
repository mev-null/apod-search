from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from apod_search import schemas
from apod_search.database import UnitOfWorkDep
from apod_search.domain.model import AstronomyPicture, PictureDraft, keep_latest_per_day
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
    pictures: list[schemas.PictureCreate], uow: UnitOfWorkDep, embedder: EmbedderDep
):
    """APOD の写真を受け取り、説明文を埋め込んで保存する。

    同じ `published_on` の写真が既にあれば上書きする (`id` は維持)。
    全件を 1 つのトランザクションで登録する。
    """
    drafts = keep_latest_per_day(
        [
            PictureDraft(
                published_on=p.published_on,
                title=p.title,
                explanation=p.explanation,
                image_url=p.image_url,
            )
            for p in pictures
        ]
    )
    embeddings = await embedder.embed([d.explanation for d in drafts])
    entities = [
        AstronomyPicture(
            id=uuid4(),
            published_on=d.published_on,
            title=d.title,
            explanation=d.explanation,
            image_url=d.image_url,
            embedding=embedding,
        )
        for d, embedding in zip(drafts, embeddings, strict=True)
    ]
    async with uow:
        stored = await uow.pictures.upsert_many(entities)
        await uow.commit()
    return stored


@router.get("", response_model=list[schemas.PictureRead])
async def list_pictures(
    uow: UnitOfWorkDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """保存済みの写真を `published_on` の新しい順に返す。"""
    async with uow:
        return await uow.pictures.list_recent(limit=limit, offset=offset)


@router.get("/{picture_id}", response_model=schemas.PictureRead)
async def get_picture(picture_id: UUID, uow: UnitOfWorkDep):
    async with uow:
        picture = await uow.pictures.get(picture_id)
    if picture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="picture not found")
    return picture


@router.delete(
    "/{picture_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_api_key)],
)
async def delete_picture(picture_id: UUID, uow: UnitOfWorkDep) -> Response:
    async with uow:
        deleted = await uow.pictures.delete(picture_id)
        await uow.commit()
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="picture not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
