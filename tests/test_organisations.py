import uuid

import pytest

from app.models.organisation import Organisation, OrganisationMember
from app.services.organisation_management import slugify

URL = "/api/organisations"
BODY = {"name": "Huduma Express Clinic", "location": "Nairobi CBD", "description": "Consultations and pharmacy."}


@pytest.fixture()
def admin(make_user):
    return make_user("admin@example.com", "ADMIN")


@pytest.fixture()
def created(client, admin):
    res = client.post(URL, json=BODY, headers=admin[1])
    assert res.status_code == 201
    return res.json()


# ======================= Create =======================
def test_create_returns_organisation(client, admin):
    res = client.post(URL, json=BODY, headers=admin[1])
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Huduma Express Clinic"
    assert body["location"] == "Nairobi CBD"
    assert body["description"] == "Consultations and pharmacy."
    assert body["slug"] == "huduma-express-clinic"
    assert body["created_by"] == str(admin[0].id)
    assert {"id", "created_at", "updated_at"} <= body.keys()


def test_create_is_saved_with_creator_as_org_admin(client, admin, created, db_session):
    org = db_session.get(Organisation, uuid.UUID(created["id"]))
    assert org is not None
    member = db_session.query(OrganisationMember).filter_by(organisation_id=org.id).one()
    assert member.user_id == admin[0].id
    assert member.role == "ORG_ADMIN"
    assert member.is_active is True


def test_creator_can_add_services_right_away(client, admin, created):
    res = client.post(f"{URL}/{created['id']}/services", json={"name": "General", "prefix": "GC"}, headers=admin[1])
    assert res.status_code == 201


def test_create_cleans_input_and_blank_fields_become_null(client, admin):
    res = client.post(URL, json={"name": "  Westlands   Centre ", "location": "  ", "description": ""}, headers=admin[1])
    assert res.status_code == 201
    assert res.json()["name"] == "Westlands Centre"
    assert res.json()["location"] is None
    assert res.json()["description"] is None


def test_create_with_name_only(client, admin):
    res = client.post(URL, json={"name": "Equity Bank"}, headers=admin[1])
    assert res.status_code == 201
    assert res.json()["location"] is None


def test_same_name_gets_a_different_slug(client, admin, created):
    second = client.post(URL, json=BODY, headers=admin[1]).json()
    third = client.post(URL, json=BODY, headers=admin[1]).json()
    assert second["slug"] == "huduma-express-clinic-2"
    assert third["slug"] == "huduma-express-clinic-3"


def test_body_cannot_set_owner_or_id(client, admin, make_user):
    other, _ = make_user("other@example.com", "ADMIN")
    fake_id = str(uuid.uuid4())
    res = client.post(URL, json={**BODY, "created_by": str(other.id), "id": fake_id}, headers=admin[1])
    assert res.json()["created_by"] == str(admin[0].id)
    assert res.json()["id"] != fake_id


@pytest.mark.parametrize(
    "body",
    [{}, {"name": ""}, {"name": " a "}, {"name": "x" * 121}, {**BODY, "location": "x" * 121}, {**BODY, "description": "x" * 501}],
)
def test_create_validation_errors(client, admin, body):
    assert client.post(URL, json=body, headers=admin[1]).status_code == 422


def test_create_requires_login(client):
    res = client.post(URL, json=BODY)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "NOT_AUTHENTICATED"


@pytest.mark.parametrize("role", ["CUSTOMER", "STAFF"])
def test_create_forbidden_for_non_admins(client, make_user, role):
    _, headers = make_user(f"{role.lower()}@example.com", role)
    res = client.post(URL, json=BODY, headers=headers)
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "FORBIDDEN"


def test_create_database_error_returns_409_and_saves_nothing(client, admin, db_session, monkeypatch):
    from app.services import organisation_management

    client.post(URL, json=BODY, headers=admin[1])
    # force a slug clash at the database level, like two saves at the same instant
    monkeypatch.setattr(organisation_management, "unique_slug", lambda db, name: "huduma-express-clinic")
    res = client.post(URL, json=BODY, headers=admin[1])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "ORGANISATION_ALREADY_EXISTS"
    assert db_session.query(Organisation).count() == 1
    assert db_session.query(OrganisationMember).count() == 1


# ======================= List =======================
def test_list_is_public_and_sorted_by_name(client, admin):
    for name in ["Zeta Bank", "Alpha Clinic", "Mid Centre"]:
        client.post(URL, json={"name": name}, headers=admin[1])
    res = client.get(URL)
    assert res.status_code == 200
    assert [o["name"] for o in res.json()] == ["Alpha Clinic", "Mid Centre", "Zeta Bank"]


def test_list_empty(client):
    assert client.get(URL).json() == []


def test_list_returns_fields_the_frontend_uses(client, created):
    org = client.get(URL).json()[0]
    assert {"id", "name", "location", "description"} <= org.keys()


# ======================= Get by ID =======================
def test_get_by_id(client, created):
    res = client.get(f"{URL}/{created['id']}")
    assert res.status_code == 200
    assert res.json() == created


def test_get_missing_is_404(client):
    res = client.get(f"{URL}/{uuid.uuid4()}")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "ORGANISATION_NOT_FOUND"


def test_get_invalid_id_is_422(client):
    assert client.get(f"{URL}/not-a-uuid").status_code == 422


# ======================= user.organisation_id (Admin Dashboard) =======================
def test_me_has_organisation_id_after_creating(client, admin, created):
    assert client.get("/api/auth/me", headers=admin[1]).json()["organisation_id"] == created["id"]


def test_login_returns_organisation_id(client, admin, created):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "secret123"})
    assert res.json()["user"]["organisation_id"] == created["id"]


def test_organisation_id_is_null_for_customers_and_new_admins(client, make_user, register):
    _, customer = make_user("c@example.com", "CUSTOMER")
    assert client.get("/api/auth/me", headers=customer).json()["organisation_id"] is None
    _, new_admin = make_user("new-admin@example.com", "ADMIN")
    assert client.get("/api/auth/me", headers=new_admin).json()["organisation_id"] is None


def test_staff_member_gets_their_organisation_id(client, admin, created, make_user, add_member, db_session):
    staff, staff_headers = make_user("staff@example.com", "STAFF")
    add_member(db_session.get(Organisation, uuid.UUID(created["id"])), staff, role="STAFF")
    assert client.get("/api/auth/me", headers=staff_headers).json()["organisation_id"] == created["id"]


def test_inactive_membership_is_ignored(client, admin, created, make_user, add_member, db_session):
    staff, staff_headers = make_user("staff@example.com", "STAFF")
    add_member(db_session.get(Organisation, uuid.UUID(created["id"])), staff, role="STAFF", is_active=False)
    assert client.get("/api/auth/me", headers=staff_headers).json()["organisation_id"] is None


def test_creator_without_membership_row_still_gets_organisation_id(client, make_user, make_org):
    owner, headers = make_user("owner@example.com", "ADMIN")
    org = make_org(owner)  # created directly, no organisation_members row
    assert client.get("/api/auth/me", headers=headers).json()["organisation_id"] == str(org.id)


# ======================= slugify =======================
@pytest.mark.parametrize(
    "name,slug",
    [("Huduma Express Clinic!", "huduma-express-clinic"), ("  KCB -- Bank  ", "kcb-bank"), ("!!!", "organisation"), ("A" * 80, "a" * 60)],
)
def test_slugify(name, slug):
    assert slugify(name) == slug
