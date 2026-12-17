import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.organisation import MemberRole


class MemberCreate(BaseModel):
    """
    Body of POST /api/organisations/{organisation_id}/members.
    The person must already have a QueueLess account with this email.
    """

    model_config = ConfigDict(extra="ignore")  # the form also sends full_name/name, which come from the account

    email: EmailStr
    role: MemberRole = Field(
        default=MemberRole.STAFF, description="STAFF or ORG_ADMIN (ADMIN is accepted as ORG_ADMIN)"
    )
    counter_id: uuid.UUID | None = None

    @field_validator("role", mode="before")
    @classmethod
    def accept_admin_alias(cls, value):
        if isinstance(value, str) and value.strip().upper() == "ADMIN":
            return MemberRole.ORG_ADMIN.value
        return value.strip().upper() if isinstance(value, str) else value


class MemberOut(BaseModel):
    """A member of an organisation, with the details of their account."""

    id: uuid.UUID  # membership id (used to remove them)
    user_id: uuid.UUID
    organisation_id: uuid.UUID
    full_name: str
    email: str
    role: str
    counter_id: uuid.UUID | None = None
    is_active: bool
    created_at: datetime
