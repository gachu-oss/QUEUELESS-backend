import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.organisation_access import require_organisation_admin, require_organisation_staff
from app.db.session import get_db
from app.models.organisation import Organisation
from app.schemas.counter import CounterCreate, CounterOut, CounterUpdate
from app.services import counter_management

router = APIRouter(prefix="/api/organisations/{organisation_id}/counters", tags=["counters"])


def _error(code: str) -> dict:
    return {"content": {"application/json": {"example": {"detail": {"code": code, "message": "..."}}}}}


@router.get("", response_model=list[CounterOut], responses={403: _error("NOT_ORGANISATION_STAFF")})
def list_counters(
    organisation: Organisation = Depends(require_organisation_staff),
    db: Session = Depends(get_db),
):
    """All counters of an organisation. **Staff and admins of this organisation only.**"""
    return counter_management.list_counters(db, organisation)


@router.post(
    "",
    response_model=CounterOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: _error("NOT_ORGANISATION_ADMIN"),
        404: _error("SERVICE_NOT_FOUND"),
        409: _error("COUNTER_NAME_TAKEN"),
    },
)
def create_counter(
    data: CounterCreate,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """Create a counter, optionally linked to the service it usually serves. **Admins of this organisation only.**"""
    return counter_management.create_counter(db, organisation, data)


@router.patch(
    "/{counter_id}",
    response_model=CounterOut,
    responses={
        403: _error("NOT_ORGANISATION_ADMIN"),
        404: _error("COUNTER_NOT_FOUND"),
        409: _error("COUNTER_NAME_TAKEN"),
    },
)
def update_counter(
    counter_id: uuid.UUID,
    data: CounterUpdate,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """
    Edit a counter. Send only what changes. **Admins of this organisation only.**

    - Turn off: `{"is_active": false}`. Staff can no longer be assigned to it. Past tickets are kept.
    - Turn on: `{"is_active": true}`
    - Clear the number or service: `{"counter_number": null}`, `{"service_id": null}`
    """
    counter = counter_management.get_counter_in_organisation(db, organisation.id, counter_id)
    return counter_management.update_counter(db, counter, data)
