"""
The queue engine: joining a queue, calling the next customer and moving tickets through their statuses.

Status flow:
    WAITING -> CALLED -> SERVING -> COMPLETED
    WAITING / CALLED -> SKIPPED     (staff: customer did not show up)
    WAITING / CALLED -> CANCELLED   (customer gives up, or staff cancels)

A queue is one service on one day (settings.QUEUE_TIMEZONE); ticket numbers restart daily: GC-001, GC-002, ...
Tickets still active when their day has ended are closed as CANCELLED (see close_stale_tickets).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.organisation_access import is_organisation_staff
from app.core.clock import queue_today, utc_now
from app.core.errors import api_error
from app.models.counter import Counter
from app.models.organisation import Organisation
from app.models.profile import Profile, UserRole
from app.models.service import Service
from app.models.ticket import ACTIVE_STATUSES, Ticket, TicketEvent, TicketStatus
from app.schemas.ticket import TicketOut

S = TicketStatus

# Which status a ticket may move to from its current status, and who may do it
STAFF_TRANSITIONS: dict[str, set[str]] = {
    S.WAITING.value: {S.CALLED.value, S.SKIPPED.value, S.CANCELLED.value},
    S.CALLED.value: {S.SERVING.value, S.SKIPPED.value, S.CANCELLED.value},
    S.SERVING.value: {S.COMPLETED.value},
}
CUSTOMER_TRANSITIONS: dict[str, set[str]] = {
    S.WAITING.value: {S.CANCELLED.value},
    S.CALLED.value: {S.CANCELLED.value},
}
TIMESTAMP_FIELD = {
    S.CALLED.value: "called_at",
    S.SERVING.value: "serving_at",
    S.COMPLETED.value: "completed_at",
    S.CANCELLED.value: "cancelled_at",
    S.SKIPPED.value: "skipped_at",
}
NUMBER_RETRIES = 3


# ---------- Building the response ----------
def _waiting_order(service_id: uuid.UUID):
    """Today's WAITING tickets of a service, first come first served."""
    return (
        select(Ticket)
        .where(
            Ticket.service_id == service_id,
            Ticket.ticket_date == queue_today(),
            Ticket.status == S.WAITING.value,
        )
        .order_by(Ticket.created_at, Ticket.ticket_number)
    )


def to_ticket_outs(db: Session, tickets: list[Ticket]) -> list[TicketOut]:
    """Add service/organisation/customer/counter names and live positions, using a few batched queries."""
    if not tickets:
        return []

    def by_id(model, ids):
        ids = {i for i in ids if i is not None}
        return {row.id: row for row in db.scalars(select(model).where(model.id.in_(ids)))} if ids else {}

    services = by_id(Service, (t.service_id for t in tickets))
    organisations = by_id(Organisation, (t.organisation_id for t in tickets))
    customers = by_id(Profile, (t.customer_id for t in tickets))
    counters = by_id(Counter, (t.counter_id for t in tickets))

    # Positions: rank today's WAITING tickets per service (only for services that have a waiting ticket here)
    positions: dict[uuid.UUID, int] = {}
    for service_id in {t.service_id for t in tickets if t.status == S.WAITING.value}:
        for index, waiting in enumerate(db.scalars(_waiting_order(service_id)), start=1):
            positions[waiting.id] = index

    outs = []
    for ticket in tickets:
        out = TicketOut.model_validate(ticket)
        service = services.get(ticket.service_id)
        out.service_name = service.name if service else None
        out.organisation_name = getattr(organisations.get(ticket.organisation_id), "name", None)
        out.customer_name = getattr(customers.get(ticket.customer_id), "full_name", None)
        out.counter_name = getattr(counters.get(ticket.counter_id), "name", None)
        if ticket.id in positions:
            out.position = positions[ticket.id]
            out.estimated_wait_minutes = (out.position - 1) * (service.avg_service_minutes if service else 0)
        outs.append(out)
    return outs


def to_ticket_out(db: Session, ticket: Ticket) -> TicketOut:
    return to_ticket_outs(db, [ticket])[0]


# ---------- Helpers ----------
STALE_NOTE = "Closed automatically: the queue day ended before this ticket was served."


def _record(
    db: Session, ticket: Ticket, previous: str | None, changed_by: Profile | None, note: str | None = None
) -> None:
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            previous_status=previous,
            new_status=ticket.status,
            changed_by=changed_by.id if changed_by else None,
            note=note,
        )
    )


def close_stale_tickets(db: Session, *conditions) -> int:
    """
    Cancel tickets that are still WAITING, CALLED or SERVING from an earlier queue day.

    Queues restart every day, so such a ticket can never be served. Left open, it would also break the
    one-active-ticket-per-service rule (and the database index behind it), which does not look at the date:
    the customer could never join that service again. `conditions` narrow which tickets to check,
    e.g. Ticket.customer_id == customer.id. Returns how many were closed.
    """
    stale = db.scalars(
        select(Ticket).where(Ticket.status.in_(ACTIVE_STATUSES), Ticket.ticket_date < queue_today(), *conditions)
    ).all()
    for ticket in stale:
        previous = ticket.status
        ticket.status = S.CANCELLED.value
        ticket.cancelled_at = utc_now()
        _record(db, ticket, previous, None, STALE_NOTE)  # changed_by None: done by the system, not a person
    if stale:
        db.commit()
    return len(stale)


def _set_status(db: Session, ticket: Ticket, new_status: str, user: Profile) -> None:
    previous = ticket.status
    ticket.status = new_status
    setattr(ticket, TIMESTAMP_FIELD[new_status], utc_now())
    _record(db, ticket, previous, user)


def _service_or_404(db: Session, service_id: uuid.UUID) -> Service:
    service = db.get(Service, service_id)
    if service is None:
        raise api_error(404, "SERVICE_NOT_FOUND", "Service not found.")
    return service


def _require_service_staff(db: Session, user: Profile, service: Service) -> None:
    organisation = db.get(Organisation, service.organisation_id)
    if not is_organisation_staff(db, user, organisation):
        raise api_error(403, "NOT_ORGANISATION_STAFF", "You do not work in this service's organisation.")


def _active_ticket(db: Session, customer_id: uuid.UUID, service_id: uuid.UUID) -> Ticket | None:
    return db.scalar(
        select(Ticket).where(
            Ticket.customer_id == customer_id, Ticket.service_id == service_id, Ticket.status.in_(ACTIVE_STATUSES)
        )
    )


def _already_active_error():
    return api_error(409, "TICKET_ALREADY_ACTIVE", "You already have an active ticket for this service.")


# ---------- Customer ----------
def join_queue(db: Session, customer: Profile, service_id: uuid.UUID) -> TicketOut:
    service = db.get(Service, service_id)
    if service is None or not service.is_active:
        raise api_error(404, "SERVICE_NOT_FOUND", "This service is not available.")
    close_stale_tickets(db, Ticket.customer_id == customer.id)
    if _active_ticket(db, customer.id, service.id):
        raise _already_active_error()

    today = queue_today()
    for _ in range(NUMBER_RETRIES):
        issued_today = db.scalar(
            select(func.count(Ticket.id)).where(Ticket.service_id == service.id, Ticket.ticket_date == today)
        )
        ticket = Ticket(
            organisation_id=service.organisation_id,
            service_id=service.id,
            customer_id=customer.id,
            ticket_number=f"{service.prefix}-{issued_today + 1:03d}",
            ticket_date=today,
            status=S.WAITING.value,
        )
        db.add(ticket)
        try:
            db.flush()  # INSERT now so a clash on the number or active-ticket rule shows up here
            _record(db, ticket, None, customer)
            db.commit()
            db.refresh(ticket)
            return to_ticket_out(db, ticket)
        except IntegrityError:  # someone took the same number at the same moment, or a double click
            db.rollback()
            if _active_ticket(db, customer.id, service.id):
                raise _already_active_error()
    raise api_error(409, "QUEUE_BUSY", "The queue is busy right now. Please try again.")


def my_tickets(db: Session, customer: Profile, limit: int = 50) -> list[TicketOut]:
    close_stale_tickets(db, Ticket.customer_id == customer.id)  # yesterday's open tickets show as cancelled
    tickets = db.scalars(
        select(Ticket).where(Ticket.customer_id == customer.id).order_by(Ticket.created_at.desc()).limit(limit)
    ).all()
    return to_ticket_outs(db, list(tickets))


def get_ticket_for_user(db: Session, user: Profile, ticket_id: uuid.UUID) -> Ticket:
    """The ticket's customer, or staff of its organisation, may see it. Anyone else gets 404 (no hint it exists)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is not None:
        close_stale_tickets(db, Ticket.id == ticket.id)  # an old open ticket is closed before anyone acts on it
        if ticket.customer_id == user.id:
            return ticket
        organisation = db.get(Organisation, ticket.organisation_id)
        if is_organisation_staff(db, user, organisation):
            return ticket
    raise api_error(404, "TICKET_NOT_FOUND", "Ticket not found.")


# ---------- Status changes ----------
def change_status(db: Session, user: Profile, ticket_id: uuid.UUID, new_status: TicketStatus) -> TicketOut:
    ticket = get_ticket_for_user(db, user, ticket_id)
    organisation = db.get(Organisation, ticket.organisation_id)
    is_staff = is_organisation_staff(db, user, organisation)

    allowed = (STAFF_TRANSITIONS if is_staff else CUSTOMER_TRANSITIONS).get(ticket.status, set())
    if new_status.value not in allowed:
        if not is_staff and user.role == UserRole.CUSTOMER and new_status != S.CANCELLED:
            raise api_error(403, "FORBIDDEN", "Customers can only cancel their own ticket.")
        raise api_error(
            409, "INVALID_STATUS_CHANGE", f"A {ticket.status} ticket cannot be changed to {new_status.value}."
        )

    _set_status(db, ticket, new_status.value, user)
    if is_staff and new_status != S.CANCELLED:
        ticket.assigned_staff_id = user.id
    db.commit()
    db.refresh(ticket)
    return to_ticket_out(db, ticket)


# ---------- Staff ----------
def service_queue(db: Session, user: Profile, service_id: uuid.UUID) -> list[TicketOut]:
    """Today's tickets of one service (all statuses), oldest first. The Staff Dashboard groups them by status."""
    service = _service_or_404(db, service_id)
    _require_service_staff(db, user, service)
    tickets = db.scalars(
        select(Ticket)
        .where(Ticket.service_id == service.id, Ticket.ticket_date == queue_today())
        .order_by(Ticket.created_at, Ticket.ticket_number)
    ).all()
    return to_ticket_outs(db, list(tickets))


def call_next(db: Session, user: Profile, service_id: uuid.UUID, counter_id: uuid.UUID | None) -> TicketOut | None:
    """Call the longest-waiting customer. Returns None when nobody is waiting."""
    service = _service_or_404(db, service_id)
    _require_service_staff(db, user, service)
    if counter_id is not None:
        counter = db.scalar(
            select(Counter).where(Counter.id == counter_id, Counter.organisation_id == service.organisation_id)
        )
        if counter is None:
            raise api_error(404, "COUNTER_NOT_FOUND", "Counter not found in this organisation.")

    # FOR UPDATE SKIP LOCKED: two counters pressing "Call next" together never get the same customer (Postgres)
    ticket = db.scalar(_waiting_order(service.id).limit(1).with_for_update(skip_locked=True))
    if ticket is None:
        return None

    _set_status(db, ticket, S.CALLED.value, user)
    ticket.counter_id = counter_id
    ticket.assigned_staff_id = user.id
    db.commit()
    db.refresh(ticket)
    return to_ticket_out(db, ticket)
