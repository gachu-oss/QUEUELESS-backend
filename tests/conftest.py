import os

# Test settings must be set before the app is imported.
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough-for-hs256"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id.apps.googleusercontent.com"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401  (registers tables)
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_session():
    """A fresh in-memory database for every test (never touches Supabase)."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def register(client):
    def _register(**overrides):
        body = {
            "full_name": "Jane Doe",
            "email": "jane@example.com",
            "role": "CUSTOMER",
            "password": "secret123",
            "confirm_password": "secret123",
        }
        body.update(overrides)
        return client.post("/api/auth/register", json=body)

    return _register


@pytest.fixture()
def fake_google(monkeypatch):
    """Replace Google verification with a fake that returns the given claims."""

    def _set(claims=None, error=None):
        from app.core.google import GoogleTokenError
        from app.services import auth_service

        def fake_verify(token):
            if error:
                raise GoogleTokenError(error)
            return claims

        monkeypatch.setattr(auth_service, "verify_google_id_token", fake_verify)

    return _set
