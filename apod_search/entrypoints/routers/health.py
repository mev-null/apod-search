from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from apod_search.adapters.database import engine

router = APIRouter(tags=["ops"])


@router.get("/health")
async def health():
    """Liveness and database reachability: 503 when ``SELECT 1`` fails."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "db": "unavailable"},
        )
    return {"status": "ok", "db": "ok"}
