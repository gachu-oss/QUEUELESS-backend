import os

# Test settings must be set before the app is imported.
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough-for-hs256"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests only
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


# ---------- Helpers for organisation / service / ticket tests ----------
@pytest.fixture()
def make_user(register, db_session):
    """Register a user and return (profile, auth headers)."""
    from app.models.profile import Profile

    def _make(email, role="CUSTOMER"):
        # Admins can't sign up, so they sign up as customers and are promoted, like `app.create_admin` does
        token = register(email=email, role="CUSTOMER" if role == "ADMIN" else role).json()["access_token"]
        user = db_session.query(Profile).filter_by(email=email).one()
        if role == "ADMIN":
            from app.models.profile import UserRole

            user.role = UserRole.ADMIN
            db_session.commit()
        return user, {"Authorization": f"Bearer {token}"}

    return _make


@pytest.fixture()
def make_org(db_session):
    from app.models.organisation import Organisation

    def _make(owner, name="Huduma Clinic", slug=None):
        org = Organisation(name=name, slug=slug or name.lower().replace(" ", "-"), created_by=owner.id)
        db_session.add(org)
        db_session.commit()
        return org

    return _make


@pytest.fixture()
def add_member(db_session):
    from app.models.organisation import OrganisationMember

    def _add(org, user, role="ORG_ADMIN", is_active=True):
        member = OrganisationMember(organisation_id=org.id, user_id=user.id, role=role, is_active=is_active)
        db_session.add(member)
        db_session.commit()
        return member

    return _add


@pytest.fixture()
def make_ticket(db_session):
    from app.models.ticket import Ticket

    counter = {"n": 0}

    def _make(service, customer, status="WAITING"):
        counter["n"] += 1
        ticket = Ticket(
            organisation_id=service.organisation_id,
            service_id=service.id,
            customer_id=customer.id,
            ticket_number=f"{service.prefix}-{counter['n']:03d}",
            status=status,
        )
        db_session.add(ticket)
        db_session.commit()
        return ticket

    return _make


@pytest.fixture(autouse=True)
def reset_login_attempts():
    """Every test starts with no failed logins recorded."""
    from app.core.rate_limit import login_attempts

    login_attempts.clear()
    yield
    login_attempts.clear()
