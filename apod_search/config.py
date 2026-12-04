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

    NASA_API_KEY: str = "DEMO_KEY"
    """DEMO_KEY is limited to 30 requests/hour and 50 requests/day per IP (https://api.nasa.gov)."""
    NASA_APOD_URL: str = "https://api.nasa.gov/planetary/apod"

    # Where apod_search.scripts.load_data sends POST /pictures. The default suits running the loader
    # on the same host or inside the app container (docker compose exec app ...).
    LOADER_API_URL: str = "http://127.0.0.1:8000"

    # If set, POST /pictures and DELETE /pictures/{picture_id} require the header
    # ``X-API-Key: <value>``.
    API_KEY: str | None = None

    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIM: int = 384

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
