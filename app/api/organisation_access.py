"""
Organisation-scoped access checks.

The global role (Profile.role) says WHAT kind of user someone is.
These checks say WHICH organisation they may manage:
an ADMIN may only manage organisations they created or are an active ORG_ADMIN member of.
"""

import uuid

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.permissions import require_admin, require_staff
from app.core.errors import api_error
from app.db.session import get_db
from app.models.organisation import MemberRole, Organisation, OrganisationMember
from app.models.profile import Profile, UserRole


def get_organisation_or_404(db: Session, organisation_id: uuid.UUID) -> Organisation:
    organisation = db.get(Organisation, organisation_id)
    if organisation is None:
        raise api_error(404, "ORGANISATION_NOT_FOUND", "Organisation not found.")
    return organisation


def is_organisation_admin(db: Session, user: Profile | None, organisation: Organisation) -> bool:
    """True if the user is an ADMIN who created this organisation or is an active ORG_ADMIN member of it."""
    if user is None or user.role != UserRole.ADMIN:
        return False
    if organisation.created_by == user.id:
        return True
    membership = db.scalar(
        select(OrganisationMember.id).where(
            OrganisationMember.organisation_id == organisation.id,
            OrganisationMember.user_id == user.id,
            OrganisationMember.role == MemberRole.ORG_ADMIN.value,
            OrganisationMember.is_active.is_(True),
        )
    )
    return membership is not None


def require_organisation_admin(
    organisation_id: uuid.UUID,
    user: Profile = Depends(require_admin),  # 401 if not logged in, 403 if not an ADMIN
    db: Session = Depends(get_db),
) -> Organisation:
    """Route dependency: returns the organisation if the logged-in admin manages it, else 404/403."""
    organisation = get_organisation_or_404(db, organisation_id)
    if not is_organisation_admin(db, user, organisation):
        raise api_error(403, "NOT_ORGANISATION_ADMIN", "You are not an admin of this organisation.")
    return organisation


def is_organisation_staff(db: Session, user: Profile | None, organisation: Organisation) -> bool:
    """True if the user works in this organisation: one of its admins, or an active member (STAFF or ORG_ADMIN)."""
    if user is None:
        return False
    if is_organisation_admin(db, user, organisation):
        return True
    if user.role not in (UserRole.STAFF, UserRole.ADMIN):
        return False
    membership = db.scalar(
        select(OrganisationMember.id).where(
            OrganisationMember.organisation_id == organisation.id,
            OrganisationMember.user_id == user.id,
            OrganisationMember.is_active.is_(True),
        )
    )
    return membership is not None


def require_organisation_staff(
    organisation_id: uuid.UUID,
    user: Profile = Depends(require_staff),  # 401 if not logged in, 403 if a customer
    db: Session = Depends(get_db),
) -> Organisation:
    """Route dependency: returns the organisation if the logged-in user works there, else 404/403."""
    organisation = get_organisation_or_404(db, organisation_id)
    if not is_organisation_staff(db, user, organisation):
        raise api_error(403, "NOT_ORGANISATION_STAFF", "You do not work in this organisation.")
    return organisation
