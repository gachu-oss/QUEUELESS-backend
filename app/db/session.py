import os
import threading

from sqlalchemy import NullPool, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

_url = settings.database_url or "sqlite://"
_is_postgres = _url.startswith("postgresql")
_is_serverless = bool(os.environ.get("VERCEL"))


def _engine_options(is_postgres: bool, is_serverless: bool = False, url: str = "") -> dict:
    if not is_postgres:
        return {}
    connect_args: dict[str, object] = {"connect_timeout": 10}
    if is_serverless:
        # Vercel freezes/scales short-lived functions: close each connection after the request so we
        # don't hold idle slots against Supabase's pooler, and require SSL unless overridden in the URL.
        if "sslmode=" not in url:
            connect_args["sslmode"] = "require"
        return {"poolclass": NullPool, "connect_args": connect_args}
    connect_args.update(
        {
            # TCP keepalives stop routers and Supabase's pooler from silently dropping idle connections,
            # so the pool rarely has to open a new one (a new Supabase connection takes seconds)
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 10,
            "keepalives_count": 3,
        }
    )
    return {
        "pool_size": 5,
        "max_overflow": 2,  # stay under Supabase free-tier's ~15-connection limit during rolling deploys
        "connect_args": connect_args,
    }


# The engine does not connect until it is first used,
# so the app can start even if DATABASE_URL is not set yet.
engine = create_engine(
    _url,
    # Check a connection is alive before each use. Costs one extra round trip per request, which is
    # ~1 ms on Render next to Supabase but ~0.2 s from a laptop in Nairobi: set DB_PRE_PING=false locally.
    # Skipped on serverless because NullPool opens a fresh connection per request.
    pool_pre_ping=False if _is_serverless else settings.DB_PRE_PING,
    pool_recycle=1800,  # replace connections every 30 minutes so none goes stale
    **_engine_options(_is_postgres, _is_serverless, _url),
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


def warm_up_pool(connections: int = 5) -> None:
    """
    Open a few database connections in the background when the app starts.

    Opening a Supabase connection takes seconds (TLS and pooler login), so without this the first
    page after every start or reload waits for several of them. Runs in a background thread so
    startup is not delayed, and failures are ignored: requests just open connections as usual.
    """
    if not _is_postgres or _is_serverless:
        return

    def _warm():
        opened = []
        threads = [threading.Thread(target=lambda: _open(opened)) for _ in range(connections)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        for connection in opened:
            connection.close()  # back into the pool, ready for the first requests

    threading.Thread(target=_warm, daemon=True).start()


def _open(opened: list) -> None:
    try:
        opened.append(engine.connect())
    except Exception:  # pragma: no cover - the database may be down at startup; requests report it
        pass
