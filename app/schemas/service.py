import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

PREFIX_PATTERN = re.compile(r"^[A-Z]{1,5}$")


def _clean_name(value: str) -> str:
    value = " ".join(value.split())  # trim and collapse inner spaces
    if len(value) < 2:
        raise ValueError("Service name must be at least 2 characters")
    return value


def _clean_prefix(value: str) -> str:
    value = value.strip().upper()
    if not PREFIX_PATTERN.match(value):
        raise ValueError("Prefix must be 1-5 letters, e.g. GC")
    return value


def _clean_description(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None  # empty string -> no description


class ServiceCreate(BaseModel):
    """Body of POST /api/organisations/{organisation_id}/services"""

    name: str = Field(min_length=2, max_length=100, examples=["General Consultation"])
    prefix: str = Field(min_length=1, max_length=5, examples=["GC"], description="1-5 letters, used in ticket numbers")
    description: str | None = Field(default=None, max_length=500)
    avg_service_minutes: int = Field(default=10, ge=1, le=480, description="Average minutes to serve one customer")

    _name = field_validator("name")(_clean_name)
    _prefix = field_validator("prefix")(_clean_prefix)
    _description = field_validator("description")(_clean_description)


class ServiceUpdate(BaseModel):
    """
    Body of PATCH /api/organisations/{organisation_id}/services/{service_id}.
    Send only the fields to change, e.g. {"is_active": false} to deactivate.
    """

    model_config = ConfigDict(extra="ignore")  # ignore read-only fields like id or waiting_count

    name: str | None = Field(default=None, min_length=2, max_length=100)
    prefix: str | None = Field(default=None, min_length=1, max_length=5)
    description: str | None = Field(default=None, max_length=500)
    avg_service_minutes: int | None = Field(default=None, ge=1, le=480)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        return None if value is None else _clean_name(value)

    @field_validator("prefix")
    @classmethod
    def clean_prefix(cls, value):
        return None if value is None else _clean_prefix(value)

    _description = field_validator("description")(_clean_description)


class ServiceOut(BaseModel):
    """A service as returned by the API (same shape the frontend uses)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    name: str
    prefix: str
    description: str | None = None
    avg_service_minutes: int
    is_active: bool
    waiting_count: int = 0
    created_at: datetime
    updated_at: datetime
