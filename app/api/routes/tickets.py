import uuid

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.permissions import require_customer, require_staff
from app.db.session import get_db
from app.models.profile import Profile
from app.schemas.ticket import CallNextRequest, TicketCreate, TicketOut, TicketStatusUpdate
from app.services import ticket_service

router = APIRouter(tags=["tickets"])


def _error(code: str) -> dict:
    return {"content": {"application/json": {"example": {"detail": {"code": code, "message": "..."}}}}}


# ---------- Customers ----------
@router.post(
    "/api/tickets",
    response_model=TicketOut,
    status_code=status.HTTP_201_CREATED,
    responses={404: _error("SERVICE_NOT_FOUND"), 409: _error("TICKET_ALREADY_ACTIVE")},
)
def join_queue(data: TicketCreate, user: Profile = Depends(require_customer), db: Session = Depends(get_db)):
    """Join a service's queue and get a ticket like GC-004. **Customers only**, one active ticket per service."""
    return ticket_service.join_queue(db, user, data.service_id)


@router.get("/api/tickets/me", response_model=list[TicketOut])
def my_tickets(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    """The logged-in customer's tickets, newest first (latest 50)."""
    return ticket_service.my_tickets(db, user)


@router.get("/api/tickets/{ticket_id}", response_model=TicketOut, responses={404: _error("TICKET_NOT_FOUND")})
def get_ticket(ticket_id: uuid.UUID, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    """One ticket with its live position and estimated wait. Its customer, or staff of its organisation."""
    return ticket_service.to_ticket_out(db, ticket_service.get_ticket_for_user(db, user, ticket_id))


@router.patch(
    "/api/tickets/{ticket_id}/status",
    response_model=TicketOut,
    responses={403: _error("FORBIDDEN"), 404: _error("TICKET_NOT_FOUND"), 409: _error("INVALID_STATUS_CHANGE")},
)
def change_status(
    ticket_id: uuid.UUID,
    data: TicketStatusUpdate,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Move a ticket to a new status.

    - **Customer** (own ticket): `CANCELLED` while WAITING or CALLED
    - **Staff of the organisation**: CALLED -> `SERVING` -> `COMPLETED`; WAITING/CALLED -> `SKIPPED` or `CANCELLED`
    """
    return ticket_service.change_status(db, user, ticket_id, data.status)


# ---------- Staff ----------
@router.get(
    "/api/services/{service_id}/queue",
    response_model=list[TicketOut],
    responses={403: _error("NOT_ORGANISATION_STAFF"), 404: _error("SERVICE_NOT_FOUND")},
)
def service_queue(service_id: uuid.UUID, user: Profile = Depends(require_staff), db: Session = Depends(get_db)):
    """Today's tickets for a service, all statuses, oldest first. **Staff of the organisation only.**"""
    return ticket_service.service_queue(db, user, service_id)


@router.post(
    "/api/queues/{service_id}/call-next",
    response_model=TicketOut | None,
    responses={403: _error("NOT_ORGANISATION_STAFF"), 404: _error("COUNTER_NOT_FOUND")},
)
def call_next(
    service_id: uuid.UUID,
    data: CallNextRequest | None = Body(default=None),
    user: Profile = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """
    Call the longest-waiting ticket (status becomes CALLED), optionally to a counter.
    Returns `null` when nobody is waiting. **Staff of the organisation only.**
    """
    return ticket_service.call_next(db, user, service_id, data.counter_id if data else None)
