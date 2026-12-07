import ssl
from typing import Literal, Self, TypedDict

from pydantic import Field, HttpUrl, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

_SYNC_DRIVER = "postgresql+psycopg2"
_ASYNC_DRIVER = "postgresql+asyncpg"

# The libpq sslmode values this application supports.
SslMode = Literal["disable", "require", "verify-ca", "verify-full"]


class SyncConnectArgs(TypedDict, total=False):
    """psycopg2's TLS arguments: the libpq parameters as they are."""

    sslmode: SslMode
    sslrootcert: str


class AsyncConnectArgs(TypedDict, total=False):
    """asyncpg's TLS argument."""

    ssl: ssl.SSLContext | bool


def _with_driver(url: URL, driver: str) -> URL:
    """Replace the driver of a PostgreSQL URL with ``driver``.

    Accepts ``postgres://``, ``postgresql://`` and any ``postgresql+<driver>://`` form.
    """
    if url.drivername.split("+", 1)[0] not in ("postgres", "postgresql"):
        raise ValueError(f"not a PostgreSQL URL: scheme {url.drivername!r}")
    return url.set(drivername=driver)


def _ssl_context(mode: SslMode, root_cert: str | None) -> ssl.SSLContext | bool:
    """Translate a libpq sslmode into asyncpg's ``ssl`` argument."""
    if mode == "disable":
        return False
    if mode == "require":
        # Encrypts without verifying the server, as libpq's require does.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context
    context = ssl.create_default_context(cafile=root_cert)
    context.check_hostname = mode == "verify-full"
    return context


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    POSTGRES_USER: str = "apod"
    POSTGRES_PASSWORD: str = "apod"
    POSTGRES_DB: str = "apod"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432

    # Takes precedence over the POSTGRES_* parts when set.
    DATABASE_URL: str | None = None

    # TLS to the database, with libpq's meaning. Unset leaves each driver's default.
    POSTGRES_SSLMODE: SslMode | None = None
    # CA bundle that verifies the server certificate; required by verify-ca and verify-full.
    POSTGRES_SSLROOTCERT: str | None = None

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

    @model_validator(mode="after")
    def _root_cert_for_verification(self) -> Self:
        if self.POSTGRES_SSLMODE in ("verify-ca", "verify-full") and not self.POSTGRES_SSLROOTCERT:
            raise ValueError(f"POSTGRES_SSLMODE={self.POSTGRES_SSLMODE} needs POSTGRES_SSLROOTCERT")
        return self

    @property
    def _base_url(self) -> URL:
        if self.DATABASE_URL:
            return make_url(self.DATABASE_URL)
        # URL.create escapes the parts, so a password may hold any character.
        return URL.create(
            "postgresql",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        )

    @property
    def sync_database_url(self) -> URL:
        """URL for synchronous clients (alembic)."""
        return _with_driver(self._base_url, _SYNC_DRIVER)

    @property
    def async_database_url(self) -> URL:
        """URL for the application's async engine."""
        return _with_driver(self._base_url, _ASYNC_DRIVER)

    @property
    def sync_connect_args(self) -> SyncConnectArgs:
        """TLS arguments for psycopg2, which takes the libpq parameters as they are."""
        args: SyncConnectArgs = {}
        if self.POSTGRES_SSLMODE is not None:
            args["sslmode"] = self.POSTGRES_SSLMODE
        if self.POSTGRES_SSLROOTCERT is not None:
            args["sslrootcert"] = self.POSTGRES_SSLROOTCERT
        return args

    @property
    def async_connect_args(self) -> AsyncConnectArgs:
        """TLS arguments for asyncpg, which takes an ``ssl.SSLContext`` instead of sslmode."""
        if self.POSTGRES_SSLMODE is None:
            return {}
        return {"ssl": _ssl_context(self.POSTGRES_SSLMODE, self.POSTGRES_SSLROOTCERT)}


settings = Settings()
