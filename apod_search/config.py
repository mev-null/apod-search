from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

_SYNC_DRIVER = "postgresql+psycopg2"
_ASYNC_DRIVER = "postgresql+asyncpg"


def _with_driver(url: str, driver: str) -> str:
    """Replace the scheme of a PostgreSQL URL with ``driver``.

    Accepts ``postgres://``, ``postgresql://`` and any ``postgresql+<driver>://`` form.
    """
    scheme, sep, rest = url.partition("://")
    if not sep or scheme.split("+", 1)[0] not in ("postgres", "postgresql"):
        raise ValueError(f"not a PostgreSQL URL: scheme {scheme!r}")
    return f"{driver}://{rest}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    POSTGRES_USER: str = "apod"
    POSTGRES_PASSWORD: str = "apod"
    POSTGRES_DB: str = "apod"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432

    # Takes precedence over the POSTGRES_* parts when set.
    DATABASE_URL: str | None = None

    # APOD Basic JSON API, the source the ingest command reads; it needs no API key.
    NASA_APOD_URL: HttpUrl = HttpUrl("https://science.nasa.gov/wp-json/wp/v2/apod-basic")

    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    # Prepended to search queries, not to documents: BGE's instruction for short queries
    # that retrieve longer passages.
    EMBEDDING_QUERY_PREFIX: str = "Represent this sentence for searching relevant passages: "
    EMBEDDING_DIM: int = 384
    # How many embedding calls may run the model at once in one process.
    EMBEDDING_CONCURRENCY: int = Field(default=2, ge=1)
    # Search results scoring this or less (cosine similarity) are left out.
    SEARCH_MIN_SCORE: float = 0.5

    # True makes SQLAlchemy echo every statement, embedding vectors included: development only.
    DEBUG: bool = False

    @property
    def _base_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def sync_database_url(self) -> str:
        """URL for synchronous clients (alembic)."""
        return _with_driver(self._base_url, _SYNC_DRIVER)

    @property
    def async_database_url(self) -> str:
        """URL for the application's async engine."""
        return _with_driver(self._base_url, _ASYNC_DRIVER)


settings = Settings()
