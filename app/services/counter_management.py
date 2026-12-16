"""Business logic for an organisation's counters (desks/windows). Routes stay thin and call these functions."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models.counter import Counter
from app.models.organisation import Organisation
from app.models.service import Service
from app.schemas.counter import CounterCreate


def list_counters(db: Session, organisation: Organisation) -> list[Counter]:
    query = select(Counter).where(Counter.organisation_id == organisation.id)
    return list(db.scalars(query.order_by(Counter.counter_number.is_(None), Counter.counter_number, Counter.name)).all())


def get_counter_in_organisation(db: Session, organisation_id: uuid.UUID, counter_id: uuid.UUID) -> Counter:
    """A counter is only found through ITS OWN organisation; another org's id gives 404."""
    counter = db.scalar(select(Counter).where(Counter.id == counter_id, Counter.organisation_id == organisation_id))
    if counter is None:
        raise api_error(404, "COUNTER_NOT_FOUND", "Counter not found in this organisation.")
    return counter


def create_counter(db: Session, organisation: Organisation, data: CounterCreate) -> Counter:
    if data.service_id is not None:
        service = db.scalar(
            select(Service.id).where(Service.id == data.service_id, Service.organisation_id == organisation.id)
        )
        if service is None:
            raise api_error(404, "SERVICE_NOT_FOUND", "Service not found in this organisation.")

    taken = select(Counter.id).where(Counter.organisation_id == organisation.id)
    if db.scalar(taken.where(func.lower(Counter.name) == data.name.lower())):
        raise api_error(409, "COUNTER_NAME_TAKEN", f'This organisation already has a counter called "{data.name}".')
    if data.counter_number is not None and db.scalar(taken.where(Counter.counter_number == data.counter_number)):
        raise api_error(409, "COUNTER_NUMBER_TAKEN", f"Counter number {data.counter_number} is already used.")

    counter = Counter(
        organisation_id=organisation.id,  # always taken from the URL, never from the body
        name=data.name,
        counter_number=data.counter_number,
        service_id=data.service_id,
        is_active=True,
    )
    db.add(counter)
    try:
        db.commit()
    except IntegrityError:  # two admins saving the same name/number at the same moment
        db.rollback()
        raise api_error(409, "COUNTER_ALREADY_EXISTS", "A counter with this name or number already exists.")
    db.refresh(counter)
    return counter
