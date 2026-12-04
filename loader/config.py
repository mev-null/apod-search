from pydantic_settings import BaseSettings, SettingsConfigDict


class LoaderSettings(BaseSettings):
    """Settings of the loader CLI; read from the same ``.env`` as the API, but independent of it."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # APOD Basic JSON API; it needs no API key. Documented in "APOD Feed And API User Guide",
    # https://api.nasa.gov/assets/files/apod/APOD-APIs-and-RSS-info.pdf
    NASA_APOD_URL: str = "https://science.nasa.gov/wp-json/wp/v2/apod-basic"

    # Where the loader sends POST /pictures. The default suits running it on the same host or
    # inside the app container (docker compose exec app ...).
    LOADER_API_URL: str = "http://127.0.0.1:8000"

    # Sent as ``X-API-Key`` when set; must match the API's API_KEY.
    API_KEY: str | None = None


settings = LoaderSettings()
