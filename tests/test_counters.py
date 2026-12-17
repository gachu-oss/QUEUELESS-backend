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


# ---------- Edit and turn off ----------
@pytest.fixture()
def counter(client, setup):
    body = {"name": "Counter 1", "counter_number": 1, "service_id": setup["service"]["id"]}
    return client.post(url(setup["org"]), json=body, headers=setup["admin_h"]).json()


def test_admin_edits_counter_name_and_number(client, setup, counter):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={"name": " Window   B ", "counter_number": 7},
                       headers=setup["admin_h"])
    assert res.status_code == 200
    assert res.json()["name"] == "Window B"
    assert res.json()["counter_number"] == 7
    assert res.json()["service_id"] == setup["service"]["id"]  # not sent, so unchanged


def test_admin_turns_counter_off_and_on(client, setup, counter):
    path = f"{url(setup['org'])}/{counter['id']}"
    assert client.patch(path, json={"is_active": False}, headers=setup["admin_h"]).json()["is_active"] is False
    listed = client.get(url(setup["org"]), headers=setup["admin_h"]).json()
    assert listed[0]["is_active"] is False  # still listed so the admin can turn it back on
    assert client.patch(path, json={"is_active": True}, headers=setup["admin_h"]).json()["is_active"] is True


def test_clear_number_and_service_with_null(client, setup, counter):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={"counter_number": None, "service_id": None},
                       headers=setup["admin_h"])
    assert res.json()["counter_number"] is None
    assert res.json()["service_id"] is None


def test_null_name_or_active_is_ignored(client, setup, counter):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={"name": None, "is_active": None},
                       headers=setup["admin_h"])
    assert res.status_code == 200
    assert res.json()["name"] == "Counter 1"
    assert res.json()["is_active"] is True


def test_empty_body_changes_nothing(client, setup, counter):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={}, headers=setup["admin_h"])
    assert res.status_code == 200
    assert res.json() == counter


def test_counter_can_keep_its_own_name(client, setup, counter):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={"name": "counter 1", "counter_number": 1},
                       headers=setup["admin_h"])
    assert res.status_code == 200


def test_edit_to_taken_name_or_number_is_409(client, setup, counter):
    client.post(url(setup["org"]), json={"name": "Counter 2", "counter_number": 2}, headers=setup["admin_h"])
    path = f"{url(setup['org'])}/{counter['id']}"
    res = client.patch(path, json={"name": "COUNTER 2"}, headers=setup["admin_h"])
    assert res.status_code == 409 and res.json()["detail"]["code"] == "COUNTER_NAME_TAKEN"
    res = client.patch(path, json={"counter_number": 2}, headers=setup["admin_h"])
    assert res.status_code == 409 and res.json()["detail"]["code"] == "COUNTER_NUMBER_TAKEN"


def test_edit_to_service_of_other_org_is_404(client, setup, counter, make_user, make_org):
    other_admin, other_h = make_user("other-admin@example.com", "ADMIN")
    other_org = make_org(other_admin, name="Other", slug="other")
    other_service = client.post(f"/api/organisations/{other_org.id}/services", json={"name": "Other", "prefix": "OT"},
                                headers=other_h).json()
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={"service_id": other_service["id"]},
                       headers=setup["admin_h"])
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "SERVICE_NOT_FOUND"


def test_edit_missing_counter_is_404(client, setup):
    res = client.patch(f"{url(setup['org'])}/{uuid.uuid4()}", json={"name": "X"}, headers=setup["admin_h"])
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "COUNTER_NOT_FOUND"


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "   "}, {"name": "x" * 61}, {"counter_number": 0},
                                  {"is_active": "maybe"}])
def test_edit_validation_errors(client, setup, counter, body):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json=body, headers=setup["admin_h"])
    assert res.status_code == 422


@pytest.mark.parametrize("who", ["staff_h", "outsider_h", "customer_h"])
def test_only_org_admin_can_edit(client, setup, counter, who):
    res = client.patch(f"{url(setup['org'])}/{counter['id']}", json={"is_active": False}, headers=setup[who])
    assert res.status_code == 403


def test_edit_requires_login(client, setup, counter):
    assert client.patch(f"{url(setup['org'])}/{counter['id']}", json={"is_active": False}).status_code == 401


def test_staff_cannot_be_assigned_to_turned_off_counter(client, setup, counter, make_user):
    make_user("new-staff@example.com", "STAFF")
    client.patch(f"{url(setup['org'])}/{counter['id']}", json={"is_active": False}, headers=setup["admin_h"])
    res = client.post(f"/api/organisations/{setup['org'].id}/members",
                      json={"email": "new-staff@example.com", "counter_id": counter["id"]}, headers=setup["admin_h"])
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "COUNTER_INACTIVE"


def test_database_clash_returns_409_and_saves_nothing(client, setup, counter, monkeypatch, db_session):
    from app.models.counter import Counter
    from app.services import counter_management

    # skip the friendly check, as when two admins save the same name at the same moment
    monkeypatch.setattr(counter_management, "_check_unique", lambda *args, **kwargs: None)
    res = client.post(url(setup["org"]), json={"name": "Counter 1"}, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "COUNTER_ALREADY_EXISTS"
    assert db_session.query(Counter).count() == 1
