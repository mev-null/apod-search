import datetime as dt

from pydantic import BaseModel, ConfigDict


class SearchQuery(BaseModel):
    """Request"""

    query: str
    limit: int = 10


class SearchResultItem(BaseModel):
    """Response"""

    # SQLAlchemy -> Pydantic
    model_config = ConfigDict(from_attributes=True)

    title: str
    date: dt.date
    url: str


class ItemToDelete(BaseModel):
    """Request body for deleting an item"""

    title: str
    date: str
    url: str


class DataSave(BaseModel):
    """データベースに保存するためのスキーマ"""

    title: str
    explanation: str
    url: str
    date: dt.date
    embedding: list[float]
