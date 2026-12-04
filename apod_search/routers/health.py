from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from apod_search.database import DbSession

router = APIRouter(tags=["ops"])


@router.get("/health")
async def health(db: DbSession):
    """Liveness and database reachability: 503 when ``SELECT 1`` fails."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "db": "unavailable"},
        )
    return {"status": "ok", "db": "ok"}
