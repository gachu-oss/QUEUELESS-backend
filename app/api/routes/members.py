import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.organisation_access import require_organisation_admin
from app.db.session import get_db
from app.models.organisation import Organisation
from app.schemas.member import MemberCreate, MemberOut
from app.services import member_management

router = APIRouter(prefix="/api/organisations/{organisation_id}/members", tags=["members"])


def _error(code: str) -> dict:
    return {"content": {"application/json": {"example": {"detail": {"code": code, "message": "..."}}}}}


@router.get("", response_model=list[MemberOut], responses={403: _error("NOT_ORGANISATION_ADMIN")})
def list_members(
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """Active staff and admins of the organisation. **Admins of this organisation only.**"""
    return member_management.list_members(db, organisation)


@router.post(
    "",
    response_model=MemberOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: _error("USER_NOT_STAFF"),
        403: _error("NOT_ORGANISATION_ADMIN"),
        404: _error("USER_NOT_FOUND"),
        409: _error("ALREADY_MEMBER"),
    },
)
def add_member(
    data: MemberCreate,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """
    Add an existing account to the organisation by email. **Admins of this organisation only.**

    - `role`: `STAFF` (needs a Staff or Admin account) or `ORG_ADMIN` (needs an Admin account)
    - `counter_id`: optional counter they usually work at
    """
    return member_management.add_member(db, organisation, data)


@router.delete(
    "/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={400: _error("CANNOT_REMOVE_OWNER"), 404: _error("MEMBER_NOT_FOUND")},
)
def remove_member(
    member_id: uuid.UUID,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """Remove someone from the organisation (their account stays). **Admins of this organisation only.**"""
    member_management.remove_member(db, organisation, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
