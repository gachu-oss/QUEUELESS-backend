import uuid
from datetime import timedelta

import pytest

from app.core.clock import queue_today
from app.models.ticket import Ticket, TicketEvent


@pytest.fixture()
def setup(client, make_user, make_org, add_member):
    """Org with admin, a staff member, an outsider, two customers, a service (10 min) and a counter."""
    admin, admin_h = make_user("admin@example.com", "ADMIN")
    staff, staff_h = make_user("staff@example.com", "STAFF")
    _, outsider_h = make_user("outsider@example.com", "STAFF")
    c1, c1_h = make_user("c1@example.com", "CUSTOMER")
    c2, c2_h = make_user("c2@example.com", "CUSTOMER")
    org = make_org(admin, name="Huduma Clinic")
    add_member(org, staff, role="STAFF")
    service = client.post(
        f"/api/organisations/{org.id}/services",
        json={"name": "General Consultation", "prefix": "GC", "avg_service_minutes": 10},
        headers=admin_h,
    ).json()
    counter = client.post(f"/api/organisations/{org.id}/counters", json={"name": "Counter 1"}, headers=admin_h).json()
    return {"org": org, "admin_h": admin_h, "staff": staff, "staff_h": staff_h, "outsider_h": outsider_h,
            "c1": c1, "c1_h": c1_h, "c2_h": c2_h, "service": service, "counter": counter}


def join(client, setup, who="c1_h"):
    return client.post("/api/tickets", json={"service_id": setup["service"]["id"]}, headers=setup[who])


def call_next(client, setup, body=None, who="staff_h"):
    return client.post(f"/api/queues/{setup['service']['id']}/call-next", json=body, headers=setup[who])


def set_status(client, ticket_id, status, headers):
    return client.patch(f"/api/tickets/{ticket_id}/status", json={"status": status}, headers=headers)


# ======================= Join =======================
def test_join_returns_ticket_with_names_position_and_wait(client, setup, db_session):
    res = join(client, setup)
    assert res.status_code == 201
    t = res.json()
    assert t["ticket_number"] == "GC-001"
    assert t["status"] == "WAITING"
    assert t["service_name"] == "General Consultation"
    assert t["organisation_name"] == "Huduma Clinic"
    assert t["position"] == 1
    assert t["estimated_wait_minutes"] == 0
    assert t["ticket_date"] == queue_today().isoformat()

    second = join(client, setup, "c2_h").json()
    assert second["ticket_number"] == "GC-002"
    assert second["position"] == 2
    assert second["estimated_wait_minutes"] == 10

    event = db_session.query(TicketEvent).filter_by(ticket_id=uuid.UUID(t["id"])).one()
    assert (event.previous_status, event.new_status) == (None, "WAITING")


def test_waiting_count_on_service_goes_up(client, setup):
    join(client, setup)
    services = client.get(f"/api/organisations/{setup['org'].id}/services").json()
    assert services[0]["waiting_count"] == 1


def test_one_active_ticket_per_service(client, setup):
    join(client, setup)
    res = join(client, setup)
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "TICKET_ALREADY_ACTIVE"


def test_can_join_again_after_cancelling(client, setup):
    first = join(client, setup).json()
    set_status(client, first["id"], "CANCELLED", setup["c1_h"])
    assert join(client, setup).json()["ticket_number"] == "GC-002"


def test_numbers_restart_each_day(client, setup, db_session):
    old = join(client, setup).json()
    ticket = db_session.get(Ticket, uuid.UUID(old["id"]))
    ticket.ticket_date = queue_today() - timedelta(days=1)
    ticket.status = "COMPLETED"
    db_session.commit()
    assert join(client, setup).json()["ticket_number"] == "GC-001"


def test_inactive_or_unknown_service_is_404(client, setup):
    client.patch(
        f"/api/organisations/{setup['org'].id}/services/{setup['service']['id']}",
        json={"is_active": False},
        headers=setup["admin_h"],
    )
    assert join(client, setup).status_code == 404
    res = client.post("/api/tickets", json={"service_id": str(uuid.uuid4())}, headers=setup["c1_h"])
    assert res.json()["detail"]["code"] == "SERVICE_NOT_FOUND"


def test_only_customers_join(client, setup):
    assert join(client, setup, "staff_h").status_code == 403
    assert client.post("/api/tickets", json={"service_id": setup["service"]["id"]}).status_code == 401


# ======================= Read =======================
def test_my_tickets_newest_first_and_only_mine(client, setup, make_org):
    first = join(client, setup).json()
    set_status(client, first["id"], "CANCELLED", setup["c1_h"])
    second = join(client, setup).json()
    join(client, setup, "c2_h")
    res = client.get("/api/tickets/me", headers=setup["c1_h"])
    assert [t["id"] for t in res.json()] == [second["id"], first["id"]]


def test_ticket_visible_to_owner_and_org_staff_only(client, setup):
    t = join(client, setup).json()
    for who in ("c1_h", "staff_h", "admin_h"):
        assert client.get(f"/api/tickets/{t['id']}", headers=setup[who]).status_code == 200
    for who in ("c2_h", "outsider_h"):
        res = client.get(f"/api/tickets/{t['id']}", headers=setup[who])
        assert res.status_code == 404
        assert res.json()["detail"]["code"] == "TICKET_NOT_FOUND"
    assert client.get(f"/api/tickets/{t['id']}").status_code == 401


def test_position_updates_when_someone_ahead_leaves(client, setup):
    first = join(client, setup).json()
    second = join(client, setup, "c2_h").json()
    set_status(client, first["id"], "CANCELLED", setup["c1_h"])
    t = client.get(f"/api/tickets/{second['id']}", headers=setup["c2_h"]).json()
    assert (t["position"], t["estimated_wait_minutes"]) == (1, 0)


# ======================= Staff queue =======================
def test_service_queue_lists_todays_tickets_for_staff(client, setup):
    join(client, setup)
    join(client, setup, "c2_h")
    res = client.get(f"/api/services/{setup['service']['id']}/queue", headers=setup["staff_h"])
    assert res.status_code == 200
    assert [t["ticket_number"] for t in res.json()] == ["GC-001", "GC-002"]
    assert res.json()[0]["customer_name"] == "Jane Doe"


def test_service_queue_is_staff_of_org_only(client, setup):
    url = f"/api/services/{setup['service']['id']}/queue"
    assert client.get(url, headers=setup["outsider_h"]).status_code == 403
    assert client.get(url, headers=setup["c1_h"]).status_code == 403
    assert client.get(f"/api/services/{uuid.uuid4()}/queue", headers=setup["staff_h"]).status_code == 404


def test_call_next_takes_oldest_and_sets_counter(client, setup):
    first = join(client, setup).json()
    join(client, setup, "c2_h")
    res = call_next(client, setup, {"counter_id": setup["counter"]["id"]})
    assert res.status_code == 200
    called = res.json()
    assert called["id"] == first["id"]
    assert called["status"] == "CALLED"
    assert called["counter_id"] == setup["counter"]["id"]
    assert called["counter_name"] == "Counter 1"
    assert called["assigned_staff_id"] == str(setup["staff"].id)
    assert called["called_at"] is not None
    assert called["position"] is None


def test_call_next_without_counter_or_body(client, setup):
    join(client, setup)
    res = client.post(f"/api/queues/{setup['service']['id']}/call-next", headers=setup["staff_h"])
    assert res.status_code == 200
    assert res.json()["counter_id"] is None


def test_call_next_empty_queue_returns_null(client, setup):
    res = call_next(client, setup)
    assert res.status_code == 200
    assert res.json() is None


def test_call_next_rejects_counter_from_other_org(client, setup):
    join(client, setup)
    res = call_next(client, setup, {"counter_id": str(uuid.uuid4())})
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "COUNTER_NOT_FOUND"


def test_call_next_rejects_turned_off_counter(client, setup):
    join(client, setup)
    org_id = setup["service"]["organisation_id"]
    client.patch(f"/api/organisations/{org_id}/counters/{setup['counter']['id']}", json={"is_active": False},
                 headers=setup["admin_h"])
    res = call_next(client, setup, {"counter_id": setup["counter"]["id"]})
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "COUNTER_INACTIVE"
    assert call_next(client, setup).json()["status"] == "CALLED"  # the ticket was still waiting


def test_call_next_is_staff_of_org_only(client, setup):
    join(client, setup)
    assert call_next(client, setup, who="outsider_h").status_code == 403
    assert call_next(client, setup, who="c1_h").status_code == 403


# ======================= Status changes =======================
def test_full_staff_flow_records_events(client, setup, db_session):
    t = join(client, setup).json()
    call_next(client, setup)
    serving = set_status(client, t["id"], "SERVING", setup["staff_h"]).json()
    assert serving["status"] == "SERVING" and serving["serving_at"]
    done = set_status(client, t["id"], "COMPLETED", setup["staff_h"]).json()
    assert done["status"] == "COMPLETED" and done["completed_at"]

    events = db_session.query(TicketEvent).filter_by(ticket_id=uuid.UUID(t["id"])).order_by(TicketEvent.created_at).all()
    assert [e.new_status for e in events] == ["WAITING", "CALLED", "SERVING", "COMPLETED"]


def test_staff_can_skip_waiting_or_called(client, setup):
    t = join(client, setup).json()
    res = set_status(client, t["id"], "SKIPPED", setup["staff_h"])
    assert res.json()["status"] == "SKIPPED" and res.json()["skipped_at"]


@pytest.mark.parametrize("path, target", [([], "COMPLETED"), ([], "SERVING"), (["CANCELLED"], "SERVING")])
def test_invalid_staff_transitions_are_409(client, setup, path, target):
    t = join(client, setup).json()
    for status in path:
        set_status(client, t["id"], status, setup["staff_h"])
    res = set_status(client, t["id"], target, setup["staff_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "INVALID_STATUS_CHANGE"


def test_customer_can_cancel_own_waiting_or_called_ticket(client, setup):
    t = join(client, setup).json()
    call_next(client, setup)
    res = set_status(client, t["id"], "CANCELLED", setup["c1_h"])
    assert res.status_code == 200
    assert res.json()["status"] == "CANCELLED" and res.json()["cancelled_at"]
    assert set_status(client, t["id"], "CANCELLED", setup["c1_h"]).status_code == 409


def test_customer_cannot_do_staff_actions_or_touch_others(client, setup):
    t = join(client, setup).json()
    res = set_status(client, t["id"], "COMPLETED", setup["c1_h"])
    assert res.status_code == 403
    assert set_status(client, t["id"], "CANCELLED", setup["c2_h"]).status_code == 404
    assert set_status(client, t["id"], "CANCELLED", setup["outsider_h"]).status_code == 404


def test_unknown_status_is_422(client, setup):
    t = join(client, setup).json()
    assert set_status(client, t["id"], "DONE", setup["staff_h"]).status_code == 422


# ======================= Stale tickets from an earlier day =======================
def _make_yesterday(db_session, ticket_id, status="WAITING"):
    ticket = db_session.get(Ticket, uuid.UUID(ticket_id))
    ticket.ticket_date = queue_today() - timedelta(days=1)
    ticket.status = status
    db_session.commit()
    return ticket


@pytest.mark.parametrize("status", ["WAITING", "CALLED", "SERVING"])
def test_unfinished_ticket_from_yesterday_does_not_block_joining(client, setup, db_session, status):
    old = join(client, setup).json()
    _make_yesterday(db_session, old["id"], status)

    res = join(client, setup)
    assert res.status_code == 201
    assert res.json()["ticket_number"] == "GC-001"  # today's numbering

    closed = client.get(f"/api/tickets/{old['id']}", headers=setup["c1_h"]).json()
    assert closed["status"] == "CANCELLED"
    assert closed["cancelled_at"] is not None
    event = (
        db_session.query(TicketEvent)
        .filter_by(ticket_id=uuid.UUID(old["id"]), new_status="CANCELLED")
        .one()
    )
    assert (event.previous_status, event.changed_by) == (status, None)
    assert "queue day ended" in event.note


def test_my_tickets_shows_yesterdays_open_ticket_as_cancelled(client, setup, db_session):
    old = join(client, setup).json()
    _make_yesterday(db_session, old["id"])
    tickets = client.get("/api/tickets/me", headers=setup["c1_h"]).json()
    assert [(t["id"], t["status"]) for t in tickets] == [(old["id"], "CANCELLED")]


def test_staff_cannot_act_on_a_stale_ticket(client, setup, db_session):
    old = join(client, setup).json()
    _make_yesterday(db_session, old["id"], "CALLED")
    res = set_status(client, old["id"], "SERVING", setup["staff_h"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "INVALID_STATUS_CHANGE"


def test_todays_and_finished_tickets_are_left_alone(client, setup, db_session):
    today = join(client, setup, "c2_h").json()
    done = join(client, setup).json()
    _make_yesterday(db_session, done["id"], "COMPLETED")
    client.post("/api/tickets", json={"service_id": setup["service"]["id"]}, headers=setup["c1_h"])
    assert client.get(f"/api/tickets/{today['id']}", headers=setup["c2_h"]).json()["status"] == "WAITING"
    assert client.get(f"/api/tickets/{done['id']}", headers=setup["c1_h"]).json()["status"] == "COMPLETED"
