"""HTTP request and response models (Pydantic). Converted to and from the domain by the routers.

JSON field names are lowerCamelCase, as in Google's REST APIs.
"""

import datetime as dt
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class Picture(_ApiModel):
    """APOD の写真 1 件。"""

    id: UUID
    title: str
    explanation: str
    image_url: str
    published_on: dt.date


class ListPicturesResponse(_ApiModel):
    """写真の一覧の 1 ページ。公開日 (`publishedOn`) の新しい順。

    最後のページでは `nextPageToken` が空になる。
    """

    pictures: list[Picture]
    next_page_token: str


class SearchResult(_ApiModel):
    """検索結果 1 件。`score` は検索文とのコサイン類似度で、1 に近いほど意味が近い。"""

    picture: Picture
    score: float


class SearchPicturesResponse(_ApiModel):
    """検索結果の 1 ページ。`score` の高い順。

    最後のページでは `nextPageToken` が空になる。
    """

    results: list[SearchResult]
    next_page_token: str
