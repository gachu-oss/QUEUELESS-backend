import uuid

import pytest

from app.models.service import Service

BODY = {"name": "General Consultation", "prefix": "GC", "avg_service_minutes": 10}


def url(org, service_id=None):
    base = f"/api/organisations/{org.id}/services"
    return f"{base}/{service_id}" if service_id else base


@pytest.fixture()
def setup(make_user, make_org):
    """An admin who owns an organisation, plus a customer."""
    admin, admin_headers = make_user("admin@example.com", "ADMIN")
    customer, customer_headers = make_user("customer@example.com", "CUSTOMER")
    org = make_org(admin)
    return {"admin": admin, "admin_h": admin_headers, "customer": customer, "customer_h": customer_headers, "org": org}


@pytest.fixture()
def service(client, setup):
    """A service created through the API by the organisation's admin."""
    res = client.post(url(setup["org"]), json=BODY, headers=setup["admin_h"])
    assert res.status_code == 201
    return res.json()


# ======================= Create =======================
def test_create_service_returns_frontend_shape(client, setup):
    res = client.post(url(setup["org"]), json={**BODY, "description": "Walk-in visits"}, headers=setup["admin_h"])
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "General Consultation"
    assert body["prefix"] == "GC"
    assert body["avg_service_minutes"] == 10
    assert body["description"] == "Walk-in visits"
    assert body["is_active"] is True
    assert body["waiting_count"] == 0
    assert body["organisation_id"] == str(setup["org"].id)
    assert {"id", "created_at", "updated_at"} <= body.keys()


def test_create_cleans_input_and_uses_defaults(client, setup):
    res = client.post(url(setup["org"]), json={"name": "  Pharmacy   Pickup ", "prefix": " ph "}, headers=setup["admin_h"])
    assert res.status_code == 201
    assert res.json()["name"] == "Pharmacy Pickup"
    assert res.json()["prefix"] == "PH"
    assert res.json()["avg_service_minutes"] == 10
    assert res.json()["description"] is None


def test_create_ignores_organisation_id_in_body(client, setup, make_org):
    other = make_org(setup["admin"], name="Other Org")
    res = client.post(url(setup["org"]), json={**BODY, "organisation_id": str(other.id)}, headers=setup["admin_h"])
    assert res.json()["organisation_id"] == str(setup["org"].id)


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": " a "},
        {"prefix": ""},
        {"prefix": "G1"},
        {"prefix": "TOOLONG"},
        {"avg_service_minutes": 0},
        {"avg_service_minutes": 481},
        {"description": "x" * 501},
    ],
)
def test_create_validation_errors(client, setup, overrides):
    assert client.post(url(setup["org"]), json={**BODY, **overrides}, headers=setup["admin_h"]).status_code == 422


def test_create_missing_prefix_is_422(client, setup):
    assert client.post(url(setup["org"]), json={"name": "No Prefix"}, headers=setup["admin_h"]).status_code == 422


def test_duplicate_name_any_case(client, setup, service):
    res = client.post(url(setup["org"]), json={**BODY, "name": "general consultation", "prefix": "XX"}, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "SERVICE_NAME_TAKEN"


def test_duplicate_prefix(client, setup, service):
    res = client.post(url(setup["org"]), json={"name": "Something Else", "prefix": "gc"}, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "SERVICE_PREFIX_TAKEN"


def test_same_name_and_prefix_allowed_in_another_org(client, setup, make_user, make_org, service):
    admin2, headers2 = make_user("admin2@example.com", "ADMIN")
    org2 = make_org(admin2, name="Second Org")
    assert client.post(url(org2), json=BODY, headers=headers2).status_code == 201


# ======================= Who can create =======================
def test_create_requires_login(client, setup):
    res = client.post(url(setup["org"]), json=BODY)
    assert res.status_code == 401


@pytest.mark.parametrize("role", ["CUSTOMER", "STAFF"])
def test_create_forbidden_for_non_admins(client, setup, make_user, role):
    _, headers = make_user(f"{role.lower()}2@example.com", role)
    res = client.post(url(setup["org"]), json=BODY, headers=headers)
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "FORBIDDEN"


def test_admin_of_another_org_is_forbidden(client, setup, make_user):
    _, outsider_headers = make_user("outsider@example.com", "ADMIN")
    res = client.post(url(setup["org"]), json=BODY, headers=outsider_headers)
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "NOT_ORGANISATION_ADMIN"


def test_org_admin_member_can_create(client, setup, make_user, add_member):
    member, headers = make_user("member@example.com", "ADMIN")
    add_member(setup["org"], member, role="ORG_ADMIN")
    assert client.post(url(setup["org"]), json=BODY, headers=headers).status_code == 201


@pytest.mark.parametrize("role,is_active", [("STAFF", True), ("ORG_ADMIN", False)])
def test_staff_member_or_inactive_admin_member_cannot_create(client, setup, make_user, add_member, role, is_active):
    member, headers = make_user("member@example.com", "ADMIN")
    add_member(setup["org"], member, role=role, is_active=is_active)
    assert client.post(url(setup["org"]), json=BODY, headers=headers).status_code == 403


def test_create_in_missing_org_is_404(client, setup):
    res = client.post(f"/api/organisations/{uuid.uuid4()}/services", json=BODY, headers=setup["admin_h"])
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "ORGANISATION_NOT_FOUND"


# ======================= List =======================
def test_list_is_public_and_hides_inactive(client, setup, service):
    closed_id = client.post(url(setup["org"]), json={"name": "Closed Desk", "prefix": "CD"}, headers=setup["admin_h"]).json()["id"]
    client.patch(url(setup["org"], closed_id), json={"is_active": False}, headers=setup["admin_h"])

    anonymous = client.get(url(setup["org"]))
    as_customer = client.get(url(setup["org"]), headers=setup["customer_h"])
    as_admin = client.get(url(setup["org"]), headers=setup["admin_h"])

    assert anonymous.status_code == 200
    assert [s["name"] for s in anonymous.json()] == ["General Consultation"]
    assert [s["name"] for s in as_customer.json()] == ["General Consultation"]
    assert {s["name"] for s in as_admin.json()} == {"General Consultation", "Closed Desk"}


def test_list_with_bad_token_is_treated_as_anonymous(client, setup, service):
    res = client.get(url(setup["org"]), headers={"Authorization": "Bearer expired-or-garbage"})
    assert res.status_code == 200
    assert len(res.json()) == 1


def test_list_only_returns_this_orgs_services(client, setup, make_user, make_org, service):
    admin2, headers2 = make_user("admin2@example.com", "ADMIN")
    org2 = make_org(admin2, name="Second Org")
    client.post(url(org2), json={"name": "Account Opening", "prefix": "AO"}, headers=headers2)
    assert [s["name"] for s in client.get(url(setup["org"])).json()] == ["General Consultation"]
    assert [s["name"] for s in client.get(url(org2)).json()] == ["Account Opening"]


def test_list_empty_org(client, setup):
    assert client.get(url(setup["org"])).json() == []


def test_list_missing_org_is_404(client):
    res = client.get(f"/api/organisations/{uuid.uuid4()}/services")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "ORGANISATION_NOT_FOUND"


def test_list_invalid_org_id_is_422(client):
    assert client.get("/api/organisations/not-a-uuid/services").status_code == 422


# ======================= Waiting count =======================
def test_waiting_count_counts_only_waiting_tickets(client, setup, service, db_session, make_ticket):
    svc = db_session.get(Service, uuid.UUID(service["id"]))
    for status in ["WAITING", "WAITING", "WAITING", "CALLED", "SERVING", "COMPLETED", "CANCELLED", "SKIPPED"]:
        make_ticket(svc, setup["customer"], status)

    listed = client.get(url(setup["org"])).json()
    assert listed[0]["waiting_count"] == 3
    assert client.get(url(setup["org"], service["id"])).json()["waiting_count"] == 3


def test_waiting_count_is_per_service(client, setup, service, db_session, make_ticket):
    other = client.post(url(setup["org"]), json={"name": "Pharmacy", "prefix": "PH"}, headers=setup["admin_h"]).json()
    gc = db_session.get(Service, uuid.UUID(service["id"]))
    ph = db_session.get(Service, uuid.UUID(other["id"]))
    make_ticket(gc, setup["customer"])
    make_ticket(ph, setup["customer"])
    make_ticket(ph, setup["customer"])

    counts = {s["prefix"]: s["waiting_count"] for s in client.get(url(setup["org"])).json()}
    assert counts == {"GC": 1, "PH": 2}


def test_waiting_count_after_update(client, setup, service, db_session, make_ticket):
    make_ticket(db_session.get(Service, uuid.UUID(service["id"])), setup["customer"])
    res = client.patch(url(setup["org"], service["id"]), json={"avg_service_minutes": 15}, headers=setup["admin_h"])
    assert res.json()["waiting_count"] == 1


# ======================= Get one =======================
def test_get_one_service(client, setup, service):
    res = client.get(url(setup["org"], service["id"]))
    assert res.status_code == 200
    assert res.json()["id"] == service["id"]


def test_get_inactive_service_only_for_admin(client, setup, service):
    client.patch(url(setup["org"], service["id"]), json={"is_active": False}, headers=setup["admin_h"])
    assert client.get(url(setup["org"], service["id"])).status_code == 404
    assert client.get(url(setup["org"], service["id"]), headers=setup["customer_h"]).status_code == 404
    assert client.get(url(setup["org"], service["id"]), headers=setup["admin_h"]).status_code == 200


def test_get_service_through_wrong_org_is_404(client, setup, make_user, make_org, service):
    admin2, _ = make_user("admin2@example.com", "ADMIN")
    org2 = make_org(admin2, name="Second Org")
    res = client.get(url(org2, service["id"]))
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "SERVICE_NOT_FOUND"


# ======================= Update / activate / deactivate =======================
def test_deactivate_and_activate(client, setup, service):
    off = client.patch(url(setup["org"], service["id"]), json={"is_active": False}, headers=setup["admin_h"])
    assert off.status_code == 200
    assert off.json()["is_active"] is False
    on = client.patch(url(setup["org"], service["id"]), json={"is_active": True}, headers=setup["admin_h"])
    assert on.json()["is_active"] is True


def test_update_details(client, setup, service):
    res = client.patch(
        url(setup["org"], service["id"]),
        json={"name": "Consultation", "prefix": "co", "avg_service_minutes": 20, "description": "Doctor visit"},
        headers=setup["admin_h"],
    )
    assert res.status_code == 200
    body = res.json()
    assert (body["name"], body["prefix"], body["avg_service_minutes"], body["description"]) == (
        "Consultation", "CO", 20, "Doctor visit",
    )


def test_update_only_changes_sent_fields(client, setup, service):
    res = client.patch(url(setup["org"], service["id"]), json={"avg_service_minutes": 7}, headers=setup["admin_h"])
    assert res.json()["name"] == "General Consultation"
    assert res.json()["prefix"] == "GC"
    assert res.json()["avg_service_minutes"] == 7


def test_update_can_clear_description(client, setup, service):
    client.patch(url(setup["org"], service["id"]), json={"description": "Temp"}, headers=setup["admin_h"])
    res = client.patch(url(setup["org"], service["id"]), json={"description": ""}, headers=setup["admin_h"])
    assert res.json()["description"] is None


def test_update_ignores_read_only_and_null_fields(client, setup, service):
    res = client.patch(
        url(setup["org"], service["id"]),
        json={"id": str(uuid.uuid4()), "waiting_count": 99, "name": None, "is_active": None},
        headers=setup["admin_h"],
    )
    assert res.status_code == 200
    assert res.json()["id"] == service["id"]
    assert res.json()["name"] == "General Consultation"
    assert res.json()["is_active"] is True


def test_empty_update_returns_service_unchanged(client, setup, service):
    res = client.patch(url(setup["org"], service["id"]), json={}, headers=setup["admin_h"])
    assert res.status_code == 200
    assert res.json()["name"] == service["name"]


def test_update_keeping_own_name_and_prefix_is_fine(client, setup, service):
    res = client.patch(url(setup["org"], service["id"]), json={"name": "General Consultation", "prefix": "GC"}, headers=setup["admin_h"])
    assert res.status_code == 200


def test_update_to_another_services_prefix_is_409(client, setup, service):
    other = client.post(url(setup["org"]), json={"name": "Pharmacy", "prefix": "PH"}, headers=setup["admin_h"]).json()
    res = client.patch(url(setup["org"], other["id"]), json={"prefix": "GC"}, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "SERVICE_PREFIX_TAKEN"


@pytest.mark.parametrize("body", [{"prefix": "1"}, {"avg_service_minutes": -5}, {"name": "x"}, {"is_active": "maybe"}])
def test_update_validation_errors(client, setup, service, body):
    assert client.patch(url(setup["org"], service["id"]), json=body, headers=setup["admin_h"]).status_code == 422


def test_update_forbidden_for_customer_and_other_admin(client, setup, make_user, service):
    _, outsider = make_user("outsider@example.com", "ADMIN")
    assert client.patch(url(setup["org"], service["id"]), json={"is_active": False}, headers=setup["customer_h"]).status_code == 403
    assert client.patch(url(setup["org"], service["id"]), json={"is_active": False}, headers=outsider).status_code == 403
    assert client.patch(url(setup["org"], service["id"]), json={"is_active": False}).status_code == 401


def test_update_service_of_another_org_is_404(client, setup, make_user, make_org, service):
    admin2, headers2 = make_user("admin2@example.com", "ADMIN")
    org2 = make_org(admin2, name="Second Org")
    # admin2 manages org2, but the service belongs to org1
    res = client.patch(url(org2, service["id"]), json={"is_active": False}, headers=headers2)
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "SERVICE_NOT_FOUND"


def test_update_missing_service_is_404(client, setup):
    res = client.patch(url(setup["org"], uuid.uuid4()), json={"is_active": False}, headers=setup["admin_h"])
    assert res.status_code == 404


# ======================= Race-condition safety net =======================
def test_database_unique_rule_still_returns_409(client, setup, service, monkeypatch):
    """If two saves slip past the duplicate check at the same moment, the database rule catches it."""
    from app.services import service_management

    monkeypatch.setattr(service_management, "_check_unique", lambda *a, **k: None)
    res = client.post(url(setup["org"]), json=BODY, headers=setup["admin_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "SERVICE_ALREADY_EXISTS"
