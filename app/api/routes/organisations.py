import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.permissions import require_admin
from app.db.session import get_db
from app.models.profile import Profile
from app.schemas.organisation import OrganisationCreate, OrganisationOut
from app.services import organisation_management

router = APIRouter(prefix="/api/organisations", tags=["organisations"])


def _error(code: str) -> dict:
    return {"content": {"application/json": {"example": {"detail": {"code": code, "message": "..."}}}}}


@router.get("", response_model=list[OrganisationOut])
def list_organisations(db: Session = Depends(get_db)):
    """All organisations, sorted by name. Public: customers browse this before joining a queue."""
    return organisation_management.list_organisations(db)


@router.get("/{organisation_id}", response_model=OrganisationOut, responses={404: _error("ORGANISATION_NOT_FOUND")})
def get_organisation(organisation_id: uuid.UUID, db: Session = Depends(get_db)):
    """One organisation by ID. Public."""
    return organisation_management.get_organisation(db, organisation_id)


@router.post(
    "",
    response_model=OrganisationOut,
    status_code=status.HTTP_201_CREATED,
    responses={403: _error("FORBIDDEN"), 409: _error("ORGANISATION_ALREADY_EXISTS")},
)
def create_organisation(
    data: OrganisationCreate,
    user: Profile = Depends(require_admin),  # 401 if not logged in, 403 if not an ADMIN
    db: Session = Depends(get_db),
):
    """
    Create an organisation. **ADMIN only.**
    The creator automatically becomes its ORG_ADMIN, so they can add services, counters and staff.
    """
    return organisation_management.create_organisation(db, data, user)
