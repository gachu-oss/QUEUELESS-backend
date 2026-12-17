import uuid
from datetime import date

from pydantic import BaseModel, Field


class OrganisationAnalytics(BaseModel):
    """Today's queue numbers for one organisation (the Admin Dashboard's Overview and Analytics tabs)."""

    organisation_id: uuid.UUID
    date: date
    total_tickets_today: int
    waiting_count: int
    called_count: int
    serving_count: int
    completed_count: int
    skipped_count: int
    cancelled_count: int
    avg_wait_minutes: int | None = Field(
        description="Average minutes from joining to being called; null if nobody was called yet"
    )
