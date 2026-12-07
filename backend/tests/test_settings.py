"""apod_search.config — URL construction, TLS arguments, defaults (issue #9). No database."""

import pytest


@pytest.fixture
def make_settings():
    from apod_search.config import Settings

    def _make(**overrides):
        # _env_file=None: never read a developer's .env in tests. It is a documented
        # pydantic-settings init argument that the type stubs do not declare.
        return Settings(_env_file=None, **overrides)  # pyright: ignore[reportCallIssue]

    return _make


@pytest.fixture
def root_cert() -> str:
    """Any valid CA bundle: certifi's, which httpx depends on."""
    import certifi

    return certifi.where()


def _render(url) -> str:
    return url.render_as_string(hide_password=False)


def test_defaults(make_settings) -> None:
    s = make_settings()
    assert s.EMBEDDING_DIM == 384
    assert s.EMBEDDING_MODEL == "BAAI/bge-small-en-v1.5"
    assert s.SEARCH_MIN_SCORE == 0.5
    assert s.EMBEDDING_CONCURRENCY == 2
    assert s.DEBUG is False


def test_url_built_from_parts_when_database_url_unset(make_settings) -> None:
    s = make_settings(
        DATABASE_URL=None,
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        POSTGRES_HOST="h",
        POSTGRES_PORT=5433,
        POSTGRES_DB="d",
    )
    assert _render(s.sync_database_url) == "postgresql+psycopg2://u:p@h:5433/d"
    assert _render(s.async_database_url) == "postgresql+asyncpg://u:p@h:5433/d"


def test_password_with_url_delimiters_is_kept_intact(make_settings) -> None:
    from sqlalchemy.engine import make_url

    password = "p@ss:w/rd#?%"
    s = make_settings(DATABASE_URL=None, POSTGRES_PASSWORD=password)
    assert s.async_database_url.password == password
    assert s.async_database_url.host == "localhost"
    # The rendered form, as a URL string, still parses back to the same password.
    assert make_url(_render(s.sync_database_url)).password == password


@pytest.mark.parametrize(
    "given",
    [
        "postgresql://u:p@h:5432/d",
        "postgres://u:p@h:5432/d",  # Heroku/Railway style
        "postgresql+psycopg2://u:p@h:5432/d",  # already qualified: must not be double-mangled
        "postgresql+asyncpg://u:p@h:5432/d",
    ],
)
def test_driver_is_normalised_whatever_the_input_scheme(make_settings, given: str) -> None:
    s = make_settings(DATABASE_URL=given)
    assert _render(s.sync_database_url) == "postgresql+psycopg2://u:p@h:5432/d"
    assert _render(s.async_database_url) == "postgresql+asyncpg://u:p@h:5432/d"


def test_other_database_url_is_rejected(make_settings) -> None:
    s = make_settings(DATABASE_URL="mysql://u:p@h:3306/d")
    with pytest.raises(ValueError, match="not a PostgreSQL URL"):
        _ = s.async_database_url


def test_no_tls_arguments_when_sslmode_unset(make_settings) -> None:
    s = make_settings()
    assert s.sync_connect_args == {}
    assert s.async_connect_args == {}


def test_verify_full_checks_the_chain_and_the_host_name(make_settings, root_cert) -> None:
    import ssl

    s = make_settings(POSTGRES_SSLMODE="verify-full", POSTGRES_SSLROOTCERT=root_cert)
    assert s.sync_connect_args == {"sslmode": "verify-full", "sslrootcert": root_cert}
    context = s.async_connect_args["ssl"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


def test_verify_ca_checks_the_chain_only(make_settings, root_cert) -> None:
    import ssl

    s = make_settings(POSTGRES_SSLMODE="verify-ca", POSTGRES_SSLROOTCERT=root_cert)
    context = s.async_connect_args["ssl"]
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is False


def test_require_encrypts_without_verifying(make_settings) -> None:
    import ssl

    s = make_settings(POSTGRES_SSLMODE="require")
    assert s.sync_connect_args == {"sslmode": "require"}
    context = s.async_connect_args["ssl"]
    assert context.verify_mode == ssl.CERT_NONE
    assert context.check_hostname is False


def test_disable_turns_tls_off(make_settings) -> None:
    s = make_settings(POSTGRES_SSLMODE="disable")
    assert s.sync_connect_args == {"sslmode": "disable"}
    assert s.async_connect_args == {"ssl": False}


@pytest.mark.parametrize("mode", ["verify-ca", "verify-full"])
def test_verification_needs_a_root_certificate(make_settings, mode: str) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="POSTGRES_SSLROOTCERT"):
        make_settings(POSTGRES_SSLMODE=mode)


def test_unknown_sslmode_is_rejected(make_settings) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="POSTGRES_SSLMODE"):
        make_settings(POSTGRES_SSLMODE="prefer")


def test_nasa_apod_url_default_is_kept_verbatim(make_settings) -> None:
    assert str(make_settings().NASA_APOD_URL) == (
        "https://science.nasa.gov/wp-json/wp/v2/apod-basic"
    )


@pytest.mark.parametrize(
    "given", ["science.nasa.gov/wp-json/wp/v2/apod-basic", "ftp://science.nasa.gov/x", ""]
)
def test_nasa_apod_url_must_be_an_http_url(make_settings, given: str) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="NASA_APOD_URL"):
        make_settings(NASA_APOD_URL=given)
