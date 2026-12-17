from app.models.organisation import Organisation, OrganisationMember
from app.models.profile import Profile
from app.models.ticket import Ticket
from app.seed_demo import ADMIN, CUSTOMERS, DEMO_PASSWORD, STAFF, seed


def login(client, email):
    res = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert res.status_code == 200, res.text
    return res.json(), {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_seed_creates_accounts_orgs_and_todays_queue(db_session):
    summary = seed(db_session)
    assert summary["accounts"] == 8
    assert summary["organisations"] == ["KCB Bank - Moi Avenue", "I&M Bank - Kenyatta Avenue", "Huduma Centre - GPO"]
    assert summary["tickets_created_today"] == 5
    assert db_session.query(Profile).count() == 8
    assert db_session.query(Organisation).count() == 3


def test_seed_is_safe_to_run_twice(db_session):
    seed(db_session)
    again = seed(db_session)
    assert again["tickets_created_today"] == 0
    assert db_session.query(Profile).count() == 8
    assert db_session.query(Organisation).count() == 3
    assert db_session.query(Ticket).count() == 5
    assert db_session.query(OrganisationMember).count() == 9  # admin + 2 staff, in each organisation


def test_admin_sees_dashboard_data(client, db_session):
    seed(db_session)
    body, headers = login(client, ADMIN[1])
    assert body["user"]["role"] == "ADMIN"
    org_id = body["user"]["organisation_id"]
    assert org_id is not None  # the Admin Dashboard opens straight on KCB

    services = client.get(f"/api/organisations/{org_id}/services", headers=headers).json()
    assert {s["prefix"] for s in services} == {"CS", "AC", "LN"}
    assert sum(s["waiting_count"] for s in services) == 2

    counters = client.get(f"/api/organisations/{org_id}/counters", headers=headers).json()
    assert [c["name"] for c in counters] == ["Teller 1", "Customer Service Desk", "Loans Desk"]

    members = client.get(f"/api/organisations/{org_id}/members", headers=headers).json()
    assert {m["email"] for m in members} == {ADMIN[1], STAFF[0][1], STAFF[1][1]}

    stats = client.get(f"/api/organisations/{org_id}/analytics", headers=headers).json()
    assert stats["total_tickets_today"] == 5
    assert stats["completed_count"] == 2
    assert stats["serving_count"] == 1
    assert stats["waiting_count"] == 2
    assert stats["avg_wait_minutes"] is not None and stats["avg_wait_minutes"] > 0


def test_staff_sees_queue_and_can_call_next(client, db_session):
    seed(db_session)
    body, headers = login(client, STAFF[0][1])
    org_id = body["user"]["organisation_id"]
    service = next(
        s for s in client.get(f"/api/organisations/{org_id}/services").json() if s["prefix"] == "CS"
    )
    queue = client.get(f"/api/services/{service['id']}/queue", headers=headers).json()
    assert [t["status"] for t in queue] == ["COMPLETED", "COMPLETED", "SERVING", "WAITING", "WAITING"]
    assert [t["ticket_number"] for t in queue] == ["CS-001", "CS-002", "CS-003", "CS-004", "CS-005"]
    called = client.post(f"/api/queues/{service['id']}/call-next", headers=headers).json()
    assert called["ticket_number"] == "CS-004"


def test_customer_sees_ticket_with_position_and_wait(client, db_session):
    seed(db_session)
    _, headers = login(client, CUSTOMERS[4][1])
    tickets = client.get("/api/tickets/me", headers=headers).json()
    assert len(tickets) == 1
    assert tickets[0]["status"] == "WAITING"
    assert tickets[0]["position"] == 2
    assert tickets[0]["estimated_wait_minutes"] == 5  # one person ahead x 5 minutes


def test_every_demo_account_can_log_in(client, db_session):
    seed(db_session)
    for _, email in [ADMIN, *STAFF, *CUSTOMERS]:
        login(client, email)


def test_seed_removes_organisations_from_older_versions(db_session):
    """The old QueueLess Demo Clinic and Bank, and their tickets, are replaced by the real organisations."""
    from app.models.service import Service
    from app.seed_demo import _get_or_create_org, _get_or_create_service, _get_or_create_user
    from app.models.profile import UserRole
    from app.services import ticket_service

    admin = _get_or_create_user(db_session, *ADMIN, UserRole.ADMIN)
    customer = _get_or_create_user(db_session, *CUSTOMERS[0], UserRole.CUSTOMER)
    old = _get_or_create_org(db_session, admin, "QueueLess Demo Clinic", "queueless-demo-clinic", "Nairobi CBD", None)
    old_service = _get_or_create_service(db_session, old, "General Consultation", "GC", 10, None)
    db_session.commit()
    ticket_service.join_queue(db_session, customer, old_service.id)

    summary = seed(db_session)

    names = {org.name for org in db_session.query(Organisation).all()}
    assert names == set(summary["organisations"])
    assert db_session.query(Service).filter(Service.prefix == "GC").count() == 0
    assert db_session.query(Ticket).count() == 5  # only today's KCB queue is left
