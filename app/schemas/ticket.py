import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.ticket import TicketStatus


class TicketCreate(BaseModel):
    """Body of POST /api/tickets (a customer joins a service's queue)."""

    service_id: uuid.UUID


class CallNextRequest(BaseModel):
    """Body of POST /api/queues/{service_id}/call-next (optional)."""

    counter_id: uuid.UUID | None = Field(default=None, description="Counter the customer should go to")


class TicketStatusUpdate(BaseModel):
    """Body of PATCH /api/tickets/{ticket_id}/status"""

    status: TicketStatus


class TicketOut(BaseModel):
    """A ticket as the frontend shows it: the ticket itself plus names and live queue position."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_number: str
    ticket_date: date
    status: TicketStatus
    organisation_id: uuid.UUID
    organisation_name: str | None = None
    service_id: uuid.UUID
    service_name: str | None = None
    customer_id: uuid.UUID
    customer_name: str | None = None
    counter_id: uuid.UUID | None = None
    counter_name: str | None = None
    assigned_staff_id: uuid.UUID | None = None
    # Only while WAITING: 1 = next in line; minutes = people ahead x the service's average minutes
    position: int | None = None
    estimated_wait_minutes: int | None = None
    created_at: datetime
    called_at: datetime | None = None
    serving_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    skipped_at: datetime | None = None
