"""
Errors the routes don't handle themselves, returned in the agreed shape
{"detail": {"code": "...", "message": "..."}} instead of a bare crash.

Both handlers sit inside the CORS middleware, so the browser still gets CORS headers and the
frontend shows the real message, not "Cannot reach the server".
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

logger = logging.getLogger("queueless")

# Connection lost, Supabase pooler restarting, or no free connection in time
DATABASE_DOWN_ERRORS = (OperationalError, InterfaceError, PoolTimeoutError)


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": {"code": code, "message": message}})


async def database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Database unavailable on %s %s: %s", request.method, request.url.path, exc.__class__.__name__)
    return _error(503, "DATABASE_UNAVAILABLE", "The service is temporarily unavailable. Please try again shortly.")


async def catch_unexpected_errors(request: Request, call_next):
    """Middleware: any other crash becomes a logged 500 with the agreed error shape."""
    try:
        return await call_next(request)
    except Exception:
        logger.exception("Unexpected error on %s %s", request.method, request.url.path)
        return _error(500, "INTERNAL_ERROR", "Something went wrong on our side. Please try again.")


def register_error_handlers(app: FastAPI) -> None:
    """Call BEFORE adding the CORS middleware, so CORS wraps these responses too."""
    for error in DATABASE_DOWN_ERRORS:
        app.add_exception_handler(error, database_unavailable)
    app.middleware("http")(catch_unexpected_errors)
