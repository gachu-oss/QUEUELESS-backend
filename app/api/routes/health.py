
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db, warm_up_pool

logger = logging.getLogger("queueless")
router = APIRouter(tags=["health"])
# Open database connections as the app starts, so the first requests do not wait for them
router.add_event_handler("startup", warm_up_pool)


@router.get("/health")
def health():
    """Is the API running? Used by hosting platforms and CI."""
    return {"status": "ok"}


@router.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    """Can the API reach the database (Supabase)?"""

    if not settings.DATABASE_URL:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "not configured"}
        )

    try:
        db.execute(text("SELECT 1"))

    except SQLAlchemyError as exc:
        logger.error("Database health check failed (%s): %s", type(exc).__name__, getattr(exc, "orig", None) or exc)
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unreachable"}
        )

    return {"status": "ok", "database": "connected"}
