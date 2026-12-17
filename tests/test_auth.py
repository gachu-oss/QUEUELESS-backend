import uuid

import pytest

from app.core.security import create_access_token, hash_password, verify_password
from app.models.profile import Profile


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- Register ----------
@pytest.mark.parametrize("role", ["CUSTOMER", "STAFF"])
def test_register_each_role(register, role):
    res = register(email=f"{role}@example.com", role=role)
    assert res.status_code == 201
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["role"] == role
    assert body["user"]["full_name"] == "Jane Doe"
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]


def test_register_without_role_or_confirm_defaults_to_customer(client):
    res = client.post(
        "/api/auth/register", json={"full_name": "No Role", "email": "n@example.com", "password": "secret123"}
    )
    assert res.status_code == 201
    assert res.json()["user"]["role"] == "CUSTOMER"


def test_register_duplicate_email_any_case(register):
    assert register().status_code == 201
    res = register(email="JANE@Example.COM")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "EMAIL_ALREADY_REGISTERED"


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"password": "12345", "confirm_password": "12345"},
        {"password": "x" * 73, "confirm_password": "x" * 73},
        {"confirm_password": "different"},
        {"full_name": "   "},
        {"role": "superuser"},
    ],
)
def test_register_validation_errors(register, overrides):
    assert register(**overrides).status_code == 422


def test_password_is_stored_hashed(register, db_session):
    register()
    user = db_session.query(Profile).one()
    assert user.password_hash != "secret123"
    assert verify_password("secret123", user.password_hash)
    assert user.email == "jane@example.com"


# ---------- Login ----------
def test_login_success_any_email_case(client, register):
    register(role="STAFF")
    res = client.post("/api/auth/login", json={"email": "Jane@Example.com", "password": "secret123"})
    assert res.status_code == 200
    assert res.json()["user"]["role"] == "STAFF"


@pytest.mark.parametrize("email,password", [("jane@example.com", "wrong-pass"), ("nobody@example.com", "secret123")])
def test_login_wrong_details(client, register, email, password):
    register()
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "INVALID_CREDENTIALS"


# ---------- /me and tokens ----------
def test_me_with_valid_token(client, make_user):
    _, headers = make_user("jane@example.com", "ADMIN")
    res = client.get("/api/auth/me", headers=headers)
    assert res.status_code == 200
    assert res.json()["email"] == "jane@example.com"
    assert res.json()["role"] == "ADMIN"


def test_me_without_token(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "NOT_AUTHENTICATED"


def test_me_with_garbage_token(client):
    res = client.get("/api/auth/me", headers=bearer("not-a-jwt"))
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "INVALID_TOKEN"


def test_me_with_expired_token(client, register):
    user_id = register().json()["user"]["id"]
    expired = create_access_token(user_id, "CUSTOMER", expires_minutes=-1)
    res = client.get("/api/auth/me", headers=bearer(expired))
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "TOKEN_EXPIRED"


def test_me_token_for_missing_user(client):
    token = create_access_token(str(uuid.uuid4()), "CUSTOMER")
    res = client.get("/api/auth/me", headers=bearer(token))
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "INVALID_TOKEN"


def test_verify_password_edge_cases():
    assert verify_password("x", None) is False
    assert verify_password("x", "not-a-bcrypt-hash") is False
    assert verify_password("x", hash_password("x")) is True



def test_register_refuses_admin_role(register, db_session):
    res = register(email="wannabe@example.com", role="ADMIN")
    assert res.status_code == 422
    assert "Admin accounts can't be created by signing up" in str(res.json()["detail"])
    assert db_session.query(Profile).count() == 0
