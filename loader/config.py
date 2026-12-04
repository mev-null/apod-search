from pydantic_settings import BaseSettings, SettingsConfigDict


class LoaderSettings(BaseSettings):
    """Settings of the loader CLI; read from the same ``.env`` as the API, but independent of it."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    NASA_API_KEY: str = "DEMO_KEY"
    """DEMO_KEY is limited to 30 requests/hour and 50 requests/day per IP (https://api.nasa.gov)."""
    NASA_APOD_URL: str = "https://api.nasa.gov/planetary/apod"

    # Where the loader sends POST /pictures. The default suits running it on the same host or
    # inside the app container (docker compose exec app ...).
    LOADER_API_URL: str = "http://127.0.0.1:8000"

    # Sent as ``X-API-Key`` when set; must match the API's API_KEY.
    API_KEY: str | None = None


settings = LoaderSettings()
