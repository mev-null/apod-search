"""Failures of what the service layer depends on. Adapters raise them in place of library errors."""


class DependencyUnavailableError(Exception):
    """Base class: an external dependency cannot serve the request."""


class StorageUnavailableError(DependencyUnavailableError):
    """The database is unreachable or rejected the connection."""


class EmbeddingUnavailableError(DependencyUnavailableError):
    """The embedding model cannot be loaded or failed to embed."""
