import pytest

from app.core import google
from app.core.config import settings
from app.core.google import GoogleTokenError, verify_google_id_token
from app.models.profile import Profile

CLAIMS = {
    "iss": "https://accounts.google.com",
    "sub": "google-123",
    "email": "Gina@Gmail.com",
    "email_verified": True,
    "name": "Gina Google",
}


def post_google(client, **body):
    return client.post("/api/auth/google", json={"id_token": "fake-google-id-token", **body})


def test_google_creates_new_customer(client, fake_google, db_session):
    fake_google(CLAIMS)
    res = post_google(client)
    assert res.status_code == 200
    user = res.json()["user"]
    assert user["email"] == "gina@gmail.com"
    assert user["full_name"] == "Gina Google"
    assert user["role"] == "CUSTOMER"
    saved = db_session.query(Profile).one()
    assert saved.google_id == "google-123"
    assert saved.password_hash is None


def test_google_new_user_can_choose_role(client, fake_google):
    fake_google(CLAIMS)
    assert post_google(client, role="STAFF").json()["user"]["role"] == "STAFF"


def test_google_returning_user_keeps_role(client, fake_google, db_session):
    fake_google(CLAIMS)
    first = post_google(client, role="STAFF").json()["user"]
    second = post_google(client, role="CUSTOMER").json()["user"]
    assert first["id"] == second["id"]
    assert second["role"] == "STAFF"
    assert db_session.query(Profile).count() == 1


def test_google_refuses_admin_sign_up(client, fake_google, db_session):
    fake_google(CLAIMS)
    res = post_google(client, role="ADMIN")
    assert res.status_code == 422
    assert db_session.query(Profile).count() == 0


def test_google_links_existing_password_account(client, fake_google, register, db_session):
    register(email="gina@gmail.com", role="STAFF")
    fake_google(CLAIMS)
    res = post_google(client)
    assert res.status_code == 200
    assert res.json()["user"]["role"] == "STAFF"
    user = db_session.query(Profile).one()
    assert user.google_id == "google-123"
    # password login still works after linking
    login = client.post("/api/auth/login", json={"email": "gina@gmail.com", "password": "secret123"})
    assert login.status_code == 200


def test_google_user_cannot_password_login(client, fake_google):
    fake_google(CLAIMS)
    post_google(client)
    res = client.post("/api/auth/login", json={"email": "gina@gmail.com", "password": "anything"})
    assert res.status_code == 401


def test_google_name_falls_back_to_email(client, fake_google):
    fake_google({**CLAIMS, "name": None})
    assert post_google(client).json()["user"]["full_name"] == "Gina"


def test_google_unverified_email_rejected(client, fake_google):
    fake_google({**CLAIMS, "email_verified": False})
    res = post_google(client)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "GOOGLE_EMAIL_NOT_VERIFIED"


def test_google_invalid_token_rejected(client, fake_google):
    fake_google(error="Invalid Google token.")
    res = post_google(client)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "INVALID_GOOGLE_TOKEN"


# ---------- verify_google_id_token itself ----------
def test_verify_passes_our_client_id(monkeypatch):
    seen = {}

    def fake(token, request, audience):
        seen["audience"] = audience
        return CLAIMS

    monkeypatch.setattr(google.id_token, "verify_oauth2_token", fake)
    assert verify_google_id_token("t")["sub"] == "google-123"
    assert seen["audience"] == settings.GOOGLE_CLIENT_ID


def test_verify_rejects_bad_token(monkeypatch):
    def fake(token, request, audience):
        raise ValueError("Token expired")

    monkeypatch.setattr(google.id_token, "verify_oauth2_token", fake)
    with pytest.raises(GoogleTokenError):
        verify_google_id_token("t")


def test_verify_rejects_wrong_issuer(monkeypatch):
    monkeypatch.setattr(google.id_token, "verify_oauth2_token", lambda *a: {**CLAIMS, "iss": "evil.com"})
    with pytest.raises(GoogleTokenError):
        verify_google_id_token("t")


def test_verify_requires_client_id(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    with pytest.raises(GoogleTokenError):
        verify_google_id_token("t")
