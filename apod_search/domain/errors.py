"""Business failures. They carry no HTTP status or error code; entrypoints map them."""

from uuid import UUID


class DomainError(Exception):
    """Base class of business failures."""


class PictureNotFoundError(DomainError):
    def __init__(self, picture_id: UUID) -> None:
        super().__init__(f"picture {picture_id} does not exist")
        self.picture_id = picture_id
