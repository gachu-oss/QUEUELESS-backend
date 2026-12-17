import uuid

import pytest


def url(org):
    return f"/api/organisations/{org.id}/counters"


@pytest.fixture()
def setup(client, make_user, make_org, add_member):
    """An org with its admin, a staff member, an outsider staff user, a customer and one service."""
    admin, admin_h = make_user("admin@example.com", "ADMIN")
    staff, staff_h = make_user("staff@example.com", "STAFF")
    _, outsider_h = make_user("outsider@example.com", "STAFF")
    _, customer_h = make_user("customer@example.com", "CUSTOMER")
    org = make_org(admin)
    add_member(org, staff, role="STAFF")
    service = client.post(
        f"/api/organisations/{org.id}/services", json={"name": "General Consultation", "prefix": "GC"}, headers=admin_h
    ).json()
    return {"org": org, "admin_h": admin_h, "staff_h": staff_h, "outsider_h": outsider_h,
            "customer_h": customer_h, "service": service}


# ---------- Create ----------
def test_admin_creates_counter_linked_to_service(client, setup):
    body = {"name": "  Counter   1 ", "counter_number": 1, "service_id": setup["service"]["id"]}
    res = client.post(url(setup["org"]), json=body, headers=setup["admin_h"])
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "Counter 1"
    assert data["counter_number"] == 1
    assert data["service_id"] == setup["service"]["id"]
    assert data["organisation_id"] == str(setup["org"].id)
    assert data["is_active"] is True


def test_counter_without_service_or_number(client, setup):
    res = client.post(url(setup["org"]), json={"name": "Window A"}, headers=setup["admin_h"])
    assert res.status_code == 201
    assert res.json()["service_id"] is None
    assert res.json()["counter_number"] is None


def test_duplicate_name_or_number_is_409(client, setup):
    client.post(url(setup["org"]), json={"name": "Counter 1", "counter_number": 1}, headers=setup["admin_h"])
    res = client.post(url(setup["org"]), json={"name": "counter 1"}, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "COUNTER_NAME_TAKEN"
    res = client.post(url(setup["org"]), json={"name": "Counter 2", "counter_number": 1}, headers=setup["admin_h"])
    assert res.json()["detail"]["code"] == "COUNTER_NUMBER_TAKEN"


def test_service_from_another_org_is_404(client, setup, make_user, make_org):
    other_admin, other_h = make_user("other-admin@example.com", "ADMIN")
    other_org = make_org(other_admin, name="Other Org")
    other_service = client.post(
        f"/api/organisations/{other_org.id}/services", json={"name": "Teller", "prefix": "TL"}, headers=other_h
    ).json()
    res = client.post(url(setup["org"]), json={"name": "C1", "service_id": other_service["id"]}, headers=setup["admin_h"])
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "SERVICE_NOT_FOUND"


def test_blank_name_is_422(client, setup):
    assert client.post(url(setup["org"]), json={"name": "   "}, headers=setup["admin_h"]).status_code == 422


@pytest.mark.parametrize("who, code", [("staff_h", 403), ("customer_h", 403)])
def test_only_org_admin_creates(client, setup, who, code):
    assert client.post(url(setup["org"]), json={"name": "C1"}, headers=setup[who]).status_code == code


def test_create_needs_login(client, setup):
    assert client.post(url(setup["org"]), json={"name": "C1"}).status_code == 401


# ---------- List ----------
def test_org_staff_and_admin_can_list_sorted(client, setup):
    for body in ({"name": "Window B"}, {"name": "Counter 2", "counter_number": 2}, {"name": "Counter 1", "counter_number": 1}):
        client.post(url(setup["org"]), json=body, headers=setup["admin_h"])
    for who in ("admin_h", "staff_h"):
        res = client.get(url(setup["org"]), headers=setup[who])
        assert res.status_code == 200
        assert [c["name"] for c in res.json()] == ["Counter 1", "Counter 2", "Window B"]


def test_outsiders_and_customers_cannot_list(client, setup):
    res = client.get(url(setup["org"]), headers=setup["outsider_h"])
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "NOT_ORGANISATION_STAFF"
    assert client.get(url(setup["org"]), headers=setup["customer_h"]).status_code == 403
    assert client.get(url(setup["org"])).status_code == 401


def test_inactive_member_cannot_list(client, make_user, make_org, add_member):
    admin, admin_h = make_user("a@example.com", "ADMIN")
    staff, staff_h = make_user("s@example.com", "STAFF")
    org = make_org(admin)
    add_member(org, staff, role="STAFF", is_active=False)
    assert client.get(url(org), headers=staff_h).status_code == 403


def test_unknown_organisation_is_404(client, setup):
    res = client.get(f"/api/organisations/{uuid.uuid4()}/counters", headers=setup["admin_h"])
    assert res.status_code == 404
