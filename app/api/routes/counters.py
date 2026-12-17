from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.organisation_access import require_organisation_admin, require_organisation_staff
from app.db.session import get_db
from app.models.organisation import Organisation
from app.schemas.counter import CounterCreate, CounterOut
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
    responses={403: _error("NOT_ORGANISATION_ADMIN"), 404: _error("SERVICE_NOT_FOUND"), 409: _error("COUNTER_NAME_TAKEN")},
)
def create_counter(
    data: CounterCreate,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """Create a counter, optionally linked to the service it usually serves. **Admins of this organisation only.**"""
    return counter_management.create_counter(db, organisation, data)
