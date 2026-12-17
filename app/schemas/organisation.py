import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_optional(value: str | None) -> str | None:
    """Trim spaces; an empty string becomes None (the frontend sends "" for blank fields)."""
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


class OrganisationCreate(BaseModel):
    """Body of POST /api/organisations (the Admin Dashboard's Create Organisation form)."""

    name: str = Field(min_length=2, max_length=120, examples=["Huduma Express Clinic"])
    location: str | None = Field(default=None, max_length=120, examples=["Nairobi CBD"])
    description: str | None = Field(default=None, max_length=500, examples=["General consultations and pharmacy."])

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Organisation name must be at least 2 characters")
        return value

    _location = field_validator("location")(_clean_optional)
    _description = field_validator("description")(_clean_optional)


class OrganisationOut(BaseModel):
    """An organisation as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    location: str | None = None
    description: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
