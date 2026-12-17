import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CounterCreate(BaseModel):
    """Body of POST /api/organisations/{organisation_id}/counters"""

    name: str = Field(min_length=1, max_length=60, examples=["Counter 1"])
    counter_number: int | None = Field(default=None, ge=1, le=9999, description="Optional number shown to customers")
    service_id: uuid.UUID | None = Field(default=None, description="Service this counter usually serves (optional)")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Counter name is required")
        return value


class CounterUpdate(BaseModel):
    """
    Body of PATCH /api/organisations/{organisation_id}/counters/{counter_id}.
    Send only the fields to change, e.g. {"is_active": false} to turn a counter off.
    Send "counter_number": null or "service_id": null to clear them.
    """

    model_config = ConfigDict(extra="ignore")  # ignore read-only fields like id or created_at

    name: str | None = Field(default=None, min_length=1, max_length=60)
    counter_number: int | None = Field(default=None, ge=1, le=9999)
    service_id: uuid.UUID | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        return None if value is None else CounterCreate.clean_name(value)


class CounterOut(BaseModel):
    """A counter as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    name: str
    counter_number: int | None = None
    service_id: uuid.UUID | None = None
    is_active: bool
    created_at: datetime
