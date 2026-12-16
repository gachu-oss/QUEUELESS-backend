"""Dates and times for queues. A queue day follows settings.QUEUE_TIMEZONE, not the server's clock."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def queue_today() -> date:
    """Today's date where the organisations are (e.g. Nairobi), used for ticket_date and daily numbering."""
    return datetime.now(ZoneInfo(settings.QUEUE_TIMEZONE)).date()
