import pytest
from fastapi import APIRouter, Depends

from app.api.permissions import require_admin, require_customer, require_roles, require_staff
from app.main import app
from app.models.profile import Profile, UserRole

# Small test-only routes, one per permission check
router = APIRouter(prefix="/_test")


@router.get("/customer")
def customer_only(user: Profile = Depends(require_customer)):
    return {"id": str(user.id), "role": user.role.value}


@router.get("/staff")
def staff_only(user: Profile = Depends(require_staff)):
    return {"role": user.role.value}


@router.get("/admin")
def admin_only(user: Profile = Depends(require_admin)):
    return {"role": user.role.value}


@pytest.fixture(autouse=True)
def test_routes():
    app.include_router(router)
    yield
    app.router.routes = [r for r in app.router.routes if not getattr(r, "path", "").startswith("/_test")]


@pytest.fixture()
def token_for(make_user):
    def _token(role):
        _, headers = make_user(f"{role.lower()}@example.com", role)
        return headers["Authorization"].removeprefix("Bearer ")

    return _token


def get(client, path, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.get(path, headers=headers)


# (route, role, expected status)
CASES = [
    ("/_test/customer", "CUSTOMER", 200),
    ("/_test/customer", "STAFF", 403),
    ("/_test/customer", "ADMIN", 403),
    ("/_test/staff", "CUSTOMER", 403),
    ("/_test/staff", "STAFF", 200),
    ("/_test/staff", "ADMIN", 200),
    ("/_test/admin", "CUSTOMER", 403),
    ("/_test/admin", "STAFF", 403),
    ("/_test/admin", "ADMIN", 200),
]


@pytest.mark.parametrize("path,role,expected", CASES)
def test_role_matrix(client, token_for, path, role, expected):
    res = get(client, path, token_for(role))
    assert res.status_code == expected
    if expected == 403:
        assert res.json()["detail"]["code"] == "FORBIDDEN"
    else:
        assert res.json()["role"] == role


@pytest.mark.parametrize("path", ["/_test/customer", "/_test/staff", "/_test/admin"])
def test_no_token_is_401_not_403(client, path):
    res = get(client, path)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "NOT_AUTHENTICATED"


def test_route_receives_the_logged_in_user(client, register):
    body = register(email="me@example.com", role="CUSTOMER").json()
    res = get(client, "/_test/customer", body["access_token"])
    assert res.json()["id"] == body["user"]["id"]


def test_role_change_takes_effect_immediately(client, token_for, db_session):
    """Role is read from the database on every request, not trusted from the token."""
    token = token_for("CUSTOMER")
    assert get(client, "/_test/admin", token).status_code == 403
    user = db_session.query(Profile).filter_by(email="customer@example.com").one()
    user.role = UserRole.ADMIN
    db_session.commit()
    assert get(client, "/_test/admin", token).status_code == 200


def test_require_roles_needs_a_role():
    with pytest.raises(ValueError):
        require_roles()
