"""Business logic for organisations. Routes stay thin and call these functions."""

import re
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models.organisation import MemberRole, Organisation, OrganisationMember
from app.models.profile import Profile
from app.schemas.organisation import OrganisationCreate


# ---------- Slug (required, unique short name used in URLs) ----------
def slugify(name: str) -> str:
    """'Huduma Express Clinic!' -> 'huduma-express-clinic'"""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:60].strip("-") or "organisation"


def unique_slug(db: Session, name: str) -> str:
    """Add -2, -3, ... if the slug is taken: 'huduma-clinic', 'huduma-clinic-2', ..."""
    base = slugify(name)
    candidate, number = base, 2
    while db.scalar(select(Organisation.id).where(Organisation.slug == candidate)):
        candidate = f"{base}-{number}"
        number += 1
    return candidate


# ---------- Read ----------
def list_organisations(db: Session) -> list[Organisation]:
    return list(db.scalars(select(Organisation).order_by(Organisation.name, Organisation.created_at)).all())


def get_organisation(db: Session, organisation_id: uuid.UUID) -> Organisation:
    organisation = db.get(Organisation, organisation_id)
    if organisation is None:
        raise api_error(404, "ORGANISATION_NOT_FOUND", "Organisation not found.")
    return organisation


def get_user_organisation_id(db: Session, user: Profile) -> uuid.UUID | None:
    """
    The organisation a staff member or admin works in (the frontend reads it as user.organisation_id):
    their first active membership, otherwise the first organisation they created. Customers get None.
    """
    membership_org = db.scalar(
        select(OrganisationMember.organisation_id)
        .where(OrganisationMember.user_id == user.id, OrganisationMember.is_active.is_(True))
        .order_by(OrganisationMember.created_at)
        .limit(1)
    )
    if membership_org is not None:
        return membership_org
    return db.scalar(
        select(Organisation.id).where(Organisation.created_by == user.id).order_by(Organisation.created_at).limit(1)
    )


# ---------- Write ----------
def create_organisation(db: Session, data: OrganisationCreate, creator: Profile) -> Organisation:
    """Create the organisation AND make the creator its ORG_ADMIN, in one transaction (both or neither)."""
    organisation = Organisation(
        name=data.name,
        slug=unique_slug(db, data.name),
        location=data.location,
        description=data.description,
        created_by=creator.id,
    )
    db.add(organisation)
    try:
        db.flush()  # sends the INSERT so organisation.id exists, without committing yet
        db.add(
            OrganisationMember(
                organisation_id=organisation.id,
                user_id=creator.id,
                role=MemberRole.ORG_ADMIN.value,
                is_active=True,
            )
        )
        db.commit()
    except IntegrityError:  # e.g. two organisations with the same name saved at the same instant
        db.rollback()
        raise api_error(
            409, "ORGANISATION_ALREADY_EXISTS", "Could not create the organisation. Please try again."
        ) from None
    db.refresh(organisation)
    return organisation
