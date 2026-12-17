import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    "given,expected",
    [
        ("postgres://u:p@host:5432/db", "postgresql+psycopg2://u:p@host:5432/db"),
        ("postgresql://u:p@host:5432/db", "postgresql+psycopg2://u:p@host:5432/db"),
        ("postgresql+psycopg2://u:p@host:5432/db", "postgresql+psycopg2://u:p@host:5432/db"),
        ("  postgresql://u:p@host/db  ", "postgresql+psycopg2://u:p@host/db"),
        ("", ""),
    ],
)
def test_database_url_can_be_pasted_as_supabase_shows_it(given, expected):
    assert Settings(JWT_SECRET="x", DATABASE_URL=given).database_url == expected


def test_cors_origins_list_splits_and_trims():
    settings = Settings(JWT_SECRET="x", CORS_ORIGINS=" https://queueless.vercel.app/ , http://localhost:5173/ ,, / ")
    assert settings.cors_origins_list == ["https://queueless.vercel.app", "http://localhost:5173"]


def test_frontend_dev_server_is_allowed_by_cors(client):
    res = client.options(
        "/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unknown_site_is_not_allowed_by_cors(client):
    res = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in res.headers
