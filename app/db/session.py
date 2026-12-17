from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

# The engine does not connect until it is first used,
# so the app can start even if DATABASE_URL is not set yet.
engine = create_engine(
    settings.database_url or "sqlite://",
    pool_pre_ping=True,  # check a connection is alive before using it (Supabase closes idle ones)
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Parent class for all database models (added in later issues)."""


def get_db():
    """FastAPI dependency: one database session per request, always closed afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
