import pytest

from app.core.security import verify_password
from app.create_admin import create_admin
from app.models.organisation import OrganisationMember
from app.models.profile import Profile


def test_creates_admin_who_can_log_in(client, db_session):
    user = create_admin(db_session, "  Boss@Example.com ", "  Big   Boss ", "secret123")
    assert (user.email, user.full_name, user.role) == ("boss@example.com", "Big Boss", "ADMIN")
    res = client.post("/api/auth/login", json={"email": "boss@example.com", "password": "secret123"})
    assert res.status_code == 200
    assert res.json()["user"]["role"] == "ADMIN"


def test_promotes_existing_account_and_resets_password(register, db_session):
    register(email="jane@example.com", role="STAFF")
    user = create_admin(db_session, "jane@example.com", "Jane Admin", "newpass99")
    assert db_session.query(Profile).count() == 1
    assert user.role == "ADMIN" and user.full_name == "Jane Admin"
    assert verify_password("newpass99", user.password_hash)


def test_all_organisations_makes_them_org_admin_everywhere(db_session, make_user, make_org):
    owner, _ = make_user("owner@example.com", "ADMIN")
    first, second = make_org(owner, name="First"), make_org(owner, name="Second")
    user = create_admin(db_session, "boss@example.com", "Big Boss", "secret123", all_organisations=True)
    memberships = db_session.query(OrganisationMember).filter_by(user_id=user.id).all()
    assert {m.organisation_id for m in memberships} == {first.id, second.id}
    assert {m.role for m in memberships} == {"ORG_ADMIN"}
    # Safe to run again: no duplicate memberships
    create_admin(db_session, "boss@example.com", "Big Boss", "secret123", all_organisations=True)
    assert db_session.query(OrganisationMember).filter_by(user_id=user.id).count() == 2


@pytest.mark.parametrize(("name", "password"), [("B", "secret123"), ("Big Boss", "123")])
def test_rejects_bad_name_or_password(db_session, name, password):
    with pytest.raises(ValueError):
        create_admin(db_session, "boss@example.com", name, password)
