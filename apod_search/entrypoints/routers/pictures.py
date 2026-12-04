from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Query

from apod_search.domain.model import SearchPosition
from apod_search.entrypoints import page_tokens, schemas
from apod_search.entrypoints.dependencies import EmbedderDep, SearchMinScoreDep, UnitOfWorkDep
from apod_search.entrypoints.errors import problem_responses
from apod_search.entrypoints.page_tokens import ListPageToken, SearchPageToken
from apod_search.service_layer import services

router = APIRouter(prefix="/v1", tags=["pictures"])

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_QUERY_LENGTH = 500

PageSize = Annotated[
    int,
    Query(
        alias="pageSize",
        ge=0,
        description=(
            f"1 ページの件数。省略または 0 のときは {DEFAULT_PAGE_SIZE} 件、"
            f"{MAX_PAGE_SIZE} を超える値は {MAX_PAGE_SIZE} 件として扱う。"
        ),
    ),
]
PageToken = Annotated[
    str,
    Query(
        alias="pageToken",
        description="前のページの応答にある `nextPageToken`。省略すると最初のページを返す。",
    ),
]


def _effective_page_size(page_size: int) -> int:
    return min(page_size or DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE)


@router.get(
    "/pictures",
    response_model=schemas.ListPicturesResponse,
    responses=problem_responses(400, 422, 503),
)
async def list_pictures(uow: UnitOfWorkDep, page_size: PageSize = 0, page_token: PageToken = ""):
    """APOD の写真を公開日 (`publishedOn`) の新しい順に返す。"""
    size = _effective_page_size(page_size)
    before = page_tokens.decode(page_token, ListPageToken).before if page_token else None
    # One extra row tells whether another page follows.
    pictures = await services.list_pictures(size + 1, before, uow)
    next_page_token = ""
    if len(pictures) > size:
        pictures = pictures[:size]
        next_page_token = page_tokens.encode(ListPageToken(before=pictures[-1].published_on))
    return schemas.ListPicturesResponse(
        pictures=[schemas.Picture.model_validate(p) for p in pictures],
        next_page_token=next_page_token,
    )


@router.get(
    "/pictures:search",
    response_model=schemas.SearchPicturesResponse,
    responses=problem_responses(400, 422, 503),
)
async def search_pictures(
    query: Annotated[
        str,
        Query(
            min_length=1,
            max_length=MAX_QUERY_LENGTH,
            description=(
                f"検索する文章（{MAX_QUERY_LENGTH} 文字以内）。"
                "写真の説明文が英語のため、英語で書くと精度が高い。"
            ),
        ),
    ],
    uow: UnitOfWorkDep,
    embedder: EmbedderDep,
    min_score: SearchMinScoreDep,
    page_size: PageSize = 0,
    page_token: PageToken = "",
):
    """`query` の文章に意味の近い APOD の写真を、類似度 (`score`) の高い順に返す。

    類似度が一定値以下の写真は返さない。
    """
    size = _effective_page_size(page_size)
    digest = SearchPageToken.query_digest(query)
    after = None
    if page_token:
        token = page_tokens.decode(page_token, SearchPageToken)
        if token.query != digest:
            raise page_tokens.InvalidPageTokenError("the page token belongs to another query")
        after = SearchPosition(token.distance, token.picture_id)
    hits = await services.search_pictures(query, size + 1, after, uow, embedder, min_score)
    next_page_token = ""
    if len(hits) > size:
        hits = hits[:size]
        last = hits[-1].position
        next_page_token = page_tokens.encode(
            SearchPageToken(query=digest, distance=last.distance, picture_id=last.picture_id)
        )
    return schemas.SearchPicturesResponse(
        results=[schemas.SearchResult.model_validate(h) for h in hits],
        next_page_token=next_page_token,
    )


@router.get(
    "/pictures/{picture_id}",
    response_model=schemas.Picture,
    responses=problem_responses(404, 422, 503),
)
async def get_picture(
    picture_id: Annotated[UUID, Path(description="写真の ID")], uow: UnitOfWorkDep
):
    """指定した ID の APOD の写真を返す。"""
    return await services.get_picture(picture_id, uow)
