"""Business logic for the staff and admins of an organisation. Routes stay thin and call these functions."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models.organisation import MemberRole, Organisation, OrganisationMember
from app.models.profile import Profile, UserRole
from app.schemas.member import MemberCreate, MemberOut
from app.services.counter_management import get_active_counter_in_organisation


def to_member_out(member: OrganisationMember, user: Profile) -> MemberOut:
    return MemberOut(
        id=member.id,
        user_id=user.id,
        organisation_id=member.organisation_id,
        full_name=user.full_name,
        email=user.email,
        role=member.role,
        counter_id=member.counter_id,
        is_active=member.is_active,
        created_at=member.created_at,
    )


def list_members(db: Session, organisation: Organisation) -> list[MemberOut]:
    """Active members, admins first, then by name."""
    rows = db.execute(
        select(OrganisationMember, Profile)
        .join(Profile, Profile.id == OrganisationMember.user_id)
        .where(OrganisationMember.organisation_id == organisation.id, OrganisationMember.is_active.is_(True))
        .order_by(OrganisationMember.role, Profile.full_name)  # "ORG_ADMIN" sorts before "STAFF"
    ).all()
    return [to_member_out(member, user) for member, user in rows]


def add_member(db: Session, organisation: Organisation, data: MemberCreate) -> MemberOut:
    user = db.scalar(select(Profile).where(func.lower(Profile.email) == data.email.strip().lower()))
    if user is None:
        raise api_error(
            404, "USER_NOT_FOUND", "No QueueLess account uses this email. Ask them to register first, then add them."
        )
    if data.role == MemberRole.ORG_ADMIN and user.role != UserRole.ADMIN:
        raise api_error(400, "USER_NOT_ADMIN", "Only accounts registered as Admin can be organisation admins.")
    if data.role == MemberRole.STAFF and user.role not in (UserRole.STAFF, UserRole.ADMIN):
        raise api_error(400, "USER_NOT_STAFF", "Only accounts registered as Staff or Admin can be added as staff.")
    if data.counter_id is not None:
        get_active_counter_in_organisation(db, organisation.id, data.counter_id)  # 404 other org, 400 turned off

    member = db.scalar(
        select(OrganisationMember).where(
            OrganisationMember.organisation_id == organisation.id, OrganisationMember.user_id == user.id
        )
    )
    if member is not None and member.is_active:
        raise api_error(409, "ALREADY_MEMBER", f"{user.full_name} is already a member of this organisation.")

    if member is None:  # first time in this organisation
        member = OrganisationMember(organisation_id=organisation.id, user_id=user.id)
        db.add(member)
    member.role = data.role.value  # removed before: re-activate with the new role and counter
    member.counter_id = data.counter_id
    member.is_active = True
    try:
        db.commit()
    except IntegrityError:  # the same person added twice at the same moment
        db.rollback()
        raise api_error(409, "ALREADY_MEMBER", f"{user.full_name} is already a member of this organisation.") from None
    db.refresh(member)
    return to_member_out(member, user)


def remove_member(db: Session, organisation: Organisation, member_id: uuid.UUID) -> None:
    """Deactivate a membership (kept for ticket history). The organisation's creator cannot be removed."""
    member = db.scalar(
        select(OrganisationMember).where(
            OrganisationMember.id == member_id,
            OrganisationMember.organisation_id == organisation.id,
            OrganisationMember.is_active.is_(True),
        )
    )
    if member is None:
        raise api_error(404, "MEMBER_NOT_FOUND", "Member not found in this organisation.")
    if member.user_id == organisation.created_by:
        raise api_error(400, "CANNOT_REMOVE_OWNER", "The organisation's creator cannot be removed.")
    member.is_active = False
    db.commit()
