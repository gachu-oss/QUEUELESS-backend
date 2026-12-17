import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user
from app.api.organisation_access import get_organisation_or_404, is_organisation_admin, require_organisation_admin
from app.core.errors import api_error
from app.db.session import get_db
from app.models.organisation import Organisation
from app.models.profile import Profile
from app.schemas.service import ServiceCreate, ServiceOut, ServiceUpdate
from app.services import service_management

router = APIRouter(prefix="/api/organisations/{organisation_id}/services", tags=["services"])


def _error(code: str) -> dict:
    return {"content": {"application/json": {"example": {"detail": {"code": code, "message": "..."}}}}}


@router.get("", response_model=list[ServiceOut], responses={404: _error("ORGANISATION_NOT_FOUND")})
def list_services(
    organisation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: Profile | None = Depends(get_optional_user),
):
    """
    All services of an organisation, each with its current `waiting_count`.

    - Everyone (even without logging in) sees **active** services.
    - An admin of this organisation also sees **inactive** ones, so they can re-activate them.
    """
    organisation = get_organisation_or_404(db, organisation_id)
    include_inactive = is_organisation_admin(db, user, organisation)
    return service_management.list_services(db, organisation, include_inactive)


@router.get("/{service_id}", response_model=ServiceOut, responses={404: _error("SERVICE_NOT_FOUND")})
def get_service(
    organisation_id: uuid.UUID,
    service_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: Profile | None = Depends(get_optional_user),
):
    """One service with its `waiting_count`. Inactive services are only visible to this organisation's admins."""
    organisation = get_organisation_or_404(db, organisation_id)
    service = service_management.get_service_in_organisation(db, organisation.id, service_id)
    if not service.is_active and not is_organisation_admin(db, user, organisation):
        raise api_error(404, "SERVICE_NOT_FOUND", "Service not found in this organisation.")
    return service_management.service_with_count(db, service)


@router.post(
    "",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
    responses={403: _error("NOT_ORGANISATION_ADMIN"), 409: _error("SERVICE_NAME_TAKEN")},
)
def create_service(
    data: ServiceCreate,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """Create a service in this organisation. **Admins of this organisation only.**"""
    return service_management.create_service(db, organisation, data)


@router.patch(
    "/{service_id}",
    response_model=ServiceOut,
    responses={
        403: _error("NOT_ORGANISATION_ADMIN"),
        404: _error("SERVICE_NOT_FOUND"),
        409: _error("SERVICE_PREFIX_TAKEN"),
    },
)
def update_service(
    service_id: uuid.UUID,
    data: ServiceUpdate,
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """
    Update a service. Send only what changes. **Admins of this organisation only.**

    - Deactivate: `{"is_active": false}`, which hides it from customers. Existing tickets are kept.
    - Activate: `{"is_active": true}`
    """
    service = service_management.get_service_in_organisation(db, organisation.id, service_id)
    return service_management.update_service(db, service, data)
