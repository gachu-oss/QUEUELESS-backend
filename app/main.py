from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analytics, auth, counters, health, members, organisations, services, tickets
from app.core.config import settings
from app.core.error_handlers import register_error_handlers

app = FastAPI(title=settings.APP_NAME, version="0.1.0")

# Unexpected errors and database outages return {"detail": {"code", "message"}}; added before CORS so
# CORS wraps them and the browser can read the error
register_error_handlers(app)

# Allow the React frontend to call this API from the browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,  # e.g. Vercel preview deployments
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(organisations.router)
app.include_router(services.router)
app.include_router(counters.router)
app.include_router(members.router)
app.include_router(tickets.router)
app.include_router(analytics.router)


@app.get("/")
def root():
    return {"status": "ok", "docs": "/docs"}
