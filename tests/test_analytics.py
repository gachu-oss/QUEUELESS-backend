import uuid
from datetime import timedelta

import pytest

from app.core.clock import queue_today
from app.models.ticket import Ticket


@pytest.fixture()
def setup(client, make_user, make_org, add_member):
    admin, admin_h = make_user("admin@example.com", "ADMIN")
    staff, staff_h = make_user("staff@example.com", "STAFF")
    org = make_org(admin)
    add_member(org, staff, role="STAFF")
    service = client.post(
        f"/api/organisations/{org.id}/services", json={"name": "Teller", "prefix": "TL"}, headers=admin_h
    ).json()
    customers = [make_user(f"c{i}@example.com", "CUSTOMER")[1] for i in range(5)]
    return {"org": org, "admin_h": admin_h, "staff_h": staff_h, "service": service, "customers": customers}


def url(org):
    return f"/api/organisations/{org.id}/analytics"


def test_empty_day(client, setup):
    res = client.get(url(setup["org"]), headers=setup["admin_h"])
    assert res.status_code == 200
    data = res.json()
    assert data["total_tickets_today"] == 0
    assert data["avg_wait_minutes"] is None
    assert data["date"] == queue_today().isoformat()


def test_counts_by_status_and_average_wait(client, setup, db_session):
    ids = []
    for headers in setup["customers"]:
        ids.append(client.post("/api/tickets", json={"service_id": setup["service"]["id"]}, headers=headers).json()["id"])
    sid, staff_h = setup["service"]["id"], setup["staff_h"]

    client.post(f"/api/queues/{sid}/call-next", headers=staff_h)          # ticket 0 -> CALLED
    client.patch(f"/api/tickets/{ids[0]}/status", json={"status": "SERVING"}, headers=staff_h)
    client.patch(f"/api/tickets/{ids[0]}/status", json={"status": "COMPLETED"}, headers=staff_h)
    client.post(f"/api/queues/{sid}/call-next", headers=staff_h)          # ticket 1 -> CALLED
    client.patch(f"/api/tickets/{ids[2]}/status", json={"status": "SKIPPED"}, headers=staff_h)
    client.patch(f"/api/tickets/{ids[3]}/status", json={"status": "CANCELLED"}, headers=setup["customers"][3])

    # Make the waits known: ticket 0 waited 4 minutes, ticket 1 waited 8
    for index, minutes in ((0, 4), (1, 8)):
        ticket = db_session.get(Ticket, uuid.UUID(ids[index]))
        ticket.created_at = ticket.called_at - timedelta(minutes=minutes)
    # A ticket from yesterday is not counted
    old = db_session.get(Ticket, uuid.UUID(ids[4]))
    old.ticket_date = queue_today() - timedelta(days=1)
    db_session.commit()

    data = client.get(url(setup["org"]), headers=setup["admin_h"]).json()
    assert data["total_tickets_today"] == 4
    assert (data["waiting_count"], data["called_count"], data["serving_count"]) == (0, 1, 0)
    assert (data["completed_count"], data["skipped_count"], data["cancelled_count"]) == (1, 1, 1)
    assert data["avg_wait_minutes"] == 6


def test_admins_of_org_only(client, setup, make_user, make_org):
    assert client.get(url(setup["org"]), headers=setup["staff_h"]).status_code == 403
    other, other_h = make_user("other@example.com", "ADMIN")
    make_org(other, name="Other")
    assert client.get(url(setup["org"]), headers=other_h).status_code == 403
    assert client.get(url(setup["org"])).status_code == 401
