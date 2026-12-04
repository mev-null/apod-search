"""Failures of external dependencies."""


class DependencyUnavailableError(Exception):
    """Base class: an external dependency cannot serve the request."""


class StorageUnavailableError(DependencyUnavailableError):
    """The database is unreachable or rejected the connection."""


class EmbeddingUnavailableError(DependencyUnavailableError):
    """The embedding model cannot be loaded or failed to embed."""


class PictureSourceUnavailableError(DependencyUnavailableError):
    """The external source of pictures cannot be read."""


class EmbeddingMismatchError(Exception):
    """The stored vectors were not made by the current embedding model and text version."""
