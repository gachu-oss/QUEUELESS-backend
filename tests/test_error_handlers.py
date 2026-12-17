import pytest
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.db.session import get_db
from app.main import app

ORIGIN = {"Origin": "http://localhost:5173"}


class BrokenSession:
    """A database session that fails on first use, like Supabase dropping the connection."""

    def __init__(self, error):
        self.error = error

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise self.error

        return fail


@pytest.fixture()
def broken_db(client):
    def use(error):
        app.dependency_overrides[get_db] = lambda: BrokenSession(error)

    return use


@pytest.mark.parametrize(
    "error",
    [OperationalError("SELECT 1", {}, Exception("server closed the connection")), PoolTimeoutError("pool full")],
)
def test_database_outage_returns_503_with_cors(client, broken_db, error):
    broken_db(error)
    res = client.get("/api/organisations", headers=ORIGIN)
    assert res.status_code == 503
    assert res.json() == {
        "detail": {
            "code": "DATABASE_UNAVAILABLE",
            "message": "The service is temporarily unavailable. Please try again shortly.",
        }
    }
    assert res.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unexpected_error_returns_500_with_cors(client, broken_db):
    broken_db(IntegrityError("INSERT", {}, Exception("bug")))  # not an outage: a real bug
    res = client.get("/api/organisations", headers=ORIGIN)
    assert res.status_code == 500
    assert res.json()["detail"]["code"] == "INTERNAL_ERROR"
    assert res.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_normal_errors_are_unchanged(client):
    res = client.get("/api/auth/me", headers=ORIGIN)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "NOT_AUTHENTICATED"
