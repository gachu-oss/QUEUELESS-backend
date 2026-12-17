"""Business logic for an organisation's services. Routes stay thin and call these functions."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import queue_today
from app.core.errors import api_error
from app.models.organisation import Organisation
from app.models.service import Service
from app.models.ticket import Ticket, TicketStatus
from app.schemas.service import ServiceCreate, ServiceOut, ServiceUpdate


# ---------- Waiting tickets ----------
def count_waiting_tickets(db: Session, service_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """
    Number of WAITING tickets per service in today's queue, in ONE query:
        SELECT service_id, COUNT(*) FROM tickets
        WHERE status = 'WAITING' AND ticket_date = <today> AND service_id IN (...) GROUP BY service_id
    Services with no waiting tickets are missing from the result (treat as 0).
    """
    if not service_ids:
        return {}
    rows = db.execute(
        select(Ticket.service_id, func.count(Ticket.id))
        .where(
            Ticket.status == TicketStatus.WAITING.value,
            Ticket.ticket_date == queue_today(),
            Ticket.service_id.in_(service_ids),
        )
        .group_by(Ticket.service_id)
    ).all()
    return {service_id: count for service_id, count in rows}


def to_service_out(service: Service, waiting_count: int) -> ServiceOut:
    out = ServiceOut.model_validate(service)
    out.waiting_count = waiting_count
    return out


def service_with_count(db: Session, service: Service) -> ServiceOut:
    return to_service_out(service, count_waiting_tickets(db, [service.id]).get(service.id, 0))


# ---------- Read ----------
def list_services(db: Session, organisation: Organisation, include_inactive: bool) -> list[ServiceOut]:
    query = select(Service).where(Service.organisation_id == organisation.id)
    if not include_inactive:
        query = query.where(Service.is_active.is_(True))
    services = db.scalars(query.order_by(Service.created_at, Service.name)).all()

    counts = count_waiting_tickets(db, [s.id for s in services])
    return [to_service_out(s, counts.get(s.id, 0)) for s in services]


def get_service_in_organisation(db: Session, organisation_id: uuid.UUID, service_id: uuid.UUID) -> Service:
    """A service is only found through ITS OWN organisation; another org's id gives 404."""
    service = db.scalar(
        select(Service).where(Service.id == service_id, Service.organisation_id == organisation_id)
    )
    if service is None:
        raise api_error(404, "SERVICE_NOT_FOUND", "Service not found in this organisation.")
    return service


# ---------- Duplicate checks ----------
def _check_unique(
    db: Session, organisation_id: uuid.UUID, name: str | None, prefix: str | None, exclude_id: uuid.UUID | None = None
) -> None:
    base = select(Service.id).where(Service.organisation_id == organisation_id)
    if exclude_id is not None:
        base = base.where(Service.id != exclude_id)

    if name is not None and db.scalar(base.where(func.lower(Service.name) == name.lower())):
        raise api_error(409, "SERVICE_NAME_TAKEN", f'This organisation already has a service called "{name}".')
    if prefix is not None and db.scalar(base.where(Service.prefix == prefix)):
        raise api_error(409, "SERVICE_PREFIX_TAKEN", f'Prefix "{prefix}" is already used by another service.')


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:  # two admins saving the same name/prefix at the same moment
        db.rollback()
        raise api_error(409, "SERVICE_ALREADY_EXISTS", "A service with this name or prefix already exists.") from None


# ---------- Write ----------
def create_service(db: Session, organisation: Organisation, data: ServiceCreate) -> ServiceOut:
    _check_unique(db, organisation.id, data.name, data.prefix)
    service = Service(
        organisation_id=organisation.id,  # always taken from the URL, never from the body
        name=data.name,
        prefix=data.prefix,
        description=data.description,
        avg_service_minutes=data.avg_service_minutes,
        is_active=True,
    )
    db.add(service)
    _commit(db)
    db.refresh(service)
    return to_service_out(service, 0)  # a new service has no tickets yet


def update_service(db: Session, service: Service, data: ServiceUpdate) -> ServiceOut:
    changes = data.model_dump(exclude_unset=True)  # only fields the client actually sent
    # name, prefix, avg_service_minutes and is_active can't be NULL in the database
    changes = {k: v for k, v in changes.items() if v is not None or k == "description"}

    _check_unique(db, service.organisation_id, changes.get("name"), changes.get("prefix"), exclude_id=service.id)

    for field, value in changes.items():
        setattr(service, field, value)
    if changes:
        _commit(db)
        db.refresh(service)
    return service_with_count(db, service)
