import uuid

import pytest


def url(org, member_id=None):
    base = f"/api/organisations/{org.id}/members"
    return f"{base}/{member_id}" if member_id else base


@pytest.fixture()
def setup(client, make_user, make_org, add_member):
    """An org whose creator is also its ORG_ADMIN member, plus some registered accounts."""
    admin, admin_h = make_user("admin@example.com", "ADMIN")
    make_user("staff@example.com", "STAFF")
    make_user("admin2@example.com", "ADMIN")
    _, customer_h = make_user("customer@example.com", "CUSTOMER")
    org = make_org(admin)
    owner_membership = add_member(org, admin, role="ORG_ADMIN")
    counter = client.post(f"/api/organisations/{org.id}/counters", json={"name": "Counter 1"}, headers=admin_h).json()
    return {"org": org, "admin": admin, "admin_h": admin_h, "customer_h": customer_h,
            "counter": counter, "owner_membership": owner_membership}


def test_add_staff_by_email_returns_account_details(client, setup):
    body = {"full_name": "ignored", "email": " STAFF@example.com ", "role": "STAFF", "counter_id": setup["counter"]["id"]}
    res = client.post(url(setup["org"]), json=body, headers=setup["admin_h"])
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == "staff@example.com"
    assert data["full_name"] == "Jane Doe"  # from the account, not the form
    assert data["role"] == "STAFF"
    assert data["counter_id"] == setup["counter"]["id"]
    assert data["is_active"] is True


def test_new_staff_member_sees_organisation_on_login(client, setup):
    client.post(url(setup["org"]), json={"email": "staff@example.com"}, headers=setup["admin_h"])
    res = client.post("/api/auth/login", json={"email": "staff@example.com", "password": "secret123"})
    assert res.json()["user"]["organisation_id"] == str(setup["org"].id)


def test_admin_alias_becomes_org_admin(client, setup):
    res = client.post(url(setup["org"]), json={"email": "admin2@example.com", "role": "ADMIN"}, headers=setup["admin_h"])
    assert res.status_code == 201
    assert res.json()["role"] == "ORG_ADMIN"


@pytest.mark.parametrize(
    "body, status, code",
    [
        ({"email": "nobody@example.com"}, 404, "USER_NOT_FOUND"),
        ({"email": "customer@example.com"}, 400, "USER_NOT_STAFF"),
        ({"email": "staff@example.com", "role": "ORG_ADMIN"}, 400, "USER_NOT_ADMIN"),
        ({"email": "staff@example.com", "counter_id": str(uuid.uuid4())}, 404, "COUNTER_NOT_FOUND"),
    ],
)
def test_add_member_errors(client, setup, body, status, code):
    res = client.post(url(setup["org"]), json=body, headers=setup["admin_h"])
    assert res.status_code == status
    assert res.json()["detail"]["code"] == code


def test_adding_twice_is_409(client, setup):
    client.post(url(setup["org"]), json={"email": "staff@example.com"}, headers=setup["admin_h"])
    res = client.post(url(setup["org"]), json={"email": "staff@example.com"}, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "ALREADY_MEMBER"


def test_list_shows_active_members_admins_first(client, setup):
    client.post(url(setup["org"]), json={"email": "staff@example.com"}, headers=setup["admin_h"])
    res = client.get(url(setup["org"]), headers=setup["admin_h"])
    assert res.status_code == 200
    assert [(m["email"], m["role"]) for m in res.json()] == [("admin@example.com", "ORG_ADMIN"), ("staff@example.com", "STAFF")]


def test_remove_then_re_add(client, setup):
    member = client.post(url(setup["org"]), json={"email": "staff@example.com"}, headers=setup["admin_h"]).json()
    assert client.delete(url(setup["org"], member["id"]), headers=setup["admin_h"]).status_code == 204
    assert [m["email"] for m in client.get(url(setup["org"]), headers=setup["admin_h"]).json()] == ["admin@example.com"]
    assert client.delete(url(setup["org"], member["id"]), headers=setup["admin_h"]).status_code == 404

    res = client.post(url(setup["org"]), json={"email": "staff@example.com", "role": "STAFF"}, headers=setup["admin_h"])
    assert res.status_code == 201
    assert res.json()["id"] == member["id"]  # same membership re-activated


def test_cannot_remove_owner(client, setup):
    res = client.delete(url(setup["org"], setup["owner_membership"].id), headers=setup["admin_h"])
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "CANNOT_REMOVE_OWNER"


def test_only_org_admins_manage_members(client, setup, make_user, make_org):
    other_admin, other_h = make_user("other@example.com", "ADMIN")
    make_org(other_admin, name="Other Org")
    for headers in (setup["customer_h"], other_h):
        assert client.get(url(setup["org"]), headers=headers).status_code == 403
        assert client.post(url(setup["org"]), json={"email": "staff@example.com"}, headers=headers).status_code == 403
    assert client.get(url(setup["org"])).status_code == 401
