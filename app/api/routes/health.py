
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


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

    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unreachable"}
        )

    return {"status": "ok", "database": "connected"}
