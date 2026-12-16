from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import get_db
from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_db_connected(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite://")
    engine = create_engine("sqlite://")
    TestSession = sessionmaker(bind=engine)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_db_unreachable(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite://")
    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unreachable"}


def test_health_db_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    response = client.get("/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "not configured"}


def test_get_db_closes_session():
    generator = get_db()
    session = next(generator)
    assert session is not None
    generator.close()  # runs the finally block


def test_docs_available():
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
