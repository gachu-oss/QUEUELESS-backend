"""Business logic for an organisation's counters (desks/windows). Routes stay thin and call these functions."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models.counter import Counter
from app.models.organisation import Organisation
from app.models.service import Service
from app.schemas.counter import CounterCreate, CounterUpdate


def list_counters(db: Session, organisation: Organisation) -> list[Counter]:
    query = select(Counter).where(Counter.organisation_id == organisation.id)
    # numbered counters first (1, 2, 3...), then unnumbered ones by name
    query = query.order_by(Counter.counter_number.is_(None), Counter.counter_number, Counter.name)
    return list(db.scalars(query).all())


def get_counter_in_organisation(db: Session, organisation_id: uuid.UUID, counter_id: uuid.UUID) -> Counter:
    """A counter is only found through ITS OWN organisation; another org's id gives 404."""
    counter = db.scalar(select(Counter).where(Counter.id == counter_id, Counter.organisation_id == organisation_id))
    if counter is None:
        raise api_error(404, "COUNTER_NOT_FOUND", "Counter not found in this organisation.")
    return counter


def get_active_counter_in_organisation(db: Session, organisation_id: uuid.UUID, counter_id: uuid.UUID) -> Counter:
    """Like get_counter_in_organisation, but a counter that was turned off gives 400 COUNTER_INACTIVE."""
    counter = get_counter_in_organisation(db, organisation_id, counter_id)
    if not counter.is_active:
        raise api_error(400, "COUNTER_INACTIVE", f'"{counter.name}" is turned off. Turn it on first.')
    return counter


def _check_service(db: Session, organisation_id: uuid.UUID, service_id: uuid.UUID | None) -> None:
    if service_id is None:
        return
    found = db.scalar(select(Service.id).where(Service.id == service_id, Service.organisation_id == organisation_id))
    if found is None:
        raise api_error(404, "SERVICE_NOT_FOUND", "Service not found in this organisation.")


def _check_unique(
    db: Session, organisation_id: uuid.UUID, name: str | None, number: int | None, exclude_id: uuid.UUID | None = None
) -> None:
    taken = select(Counter.id).where(Counter.organisation_id == organisation_id)
    if exclude_id is not None:
        taken = taken.where(Counter.id != exclude_id)  # a counter may keep its own name/number
    if name is not None and db.scalar(taken.where(func.lower(Counter.name) == name.lower())):
        raise api_error(409, "COUNTER_NAME_TAKEN", f'This organisation already has a counter called "{name}".')
    if number is not None and db.scalar(taken.where(Counter.counter_number == number)):
        raise api_error(409, "COUNTER_NUMBER_TAKEN", f"Counter number {number} is already used.")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:  # two admins saving the same name/number at the same moment
        db.rollback()
        raise api_error(409, "COUNTER_ALREADY_EXISTS", "A counter with this name or number already exists.") from None


def create_counter(db: Session, organisation: Organisation, data: CounterCreate) -> Counter:
    _check_service(db, organisation.id, data.service_id)
    _check_unique(db, organisation.id, data.name, data.counter_number)
    counter = Counter(
        organisation_id=organisation.id,  # always taken from the URL, never from the body
        name=data.name,
        counter_number=data.counter_number,
        service_id=data.service_id,
        is_active=True,
    )
    db.add(counter)
    _commit(db)
    db.refresh(counter)
    return counter


def update_counter(db: Session, counter: Counter, data: CounterUpdate) -> Counter:
    """Change only the fields the client sent. Turning a counter off keeps its history and tickets."""
    changes = data.model_dump(exclude_unset=True)
    # name and is_active can't be NULL; counter_number and service_id can be cleared with null
    changes = {k: v for k, v in changes.items() if v is not None or k in ("counter_number", "service_id")}
    if "service_id" in changes:
        _check_service(db, counter.organisation_id, changes["service_id"])
    _check_unique(
        db, counter.organisation_id, changes.get("name"), changes.get("counter_number"), exclude_id=counter.id
    )
    for field, value in changes.items():
        setattr(counter, field, value)
    if changes:
        _commit(db)
        db.refresh(counter)
    return counter
