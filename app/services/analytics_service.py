"""Today's queue numbers for an organisation, computed from the tickets table."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.clock import queue_today
from app.models.organisation import Organisation
from app.models.ticket import Ticket, TicketStatus
from app.schemas.analytics import OrganisationAnalytics


def organisation_analytics(db: Session, organisation: Organisation) -> OrganisationAnalytics:
    today = queue_today()
    todays = (Ticket.organisation_id == organisation.id, Ticket.ticket_date == today)

    # One query: SELECT status, COUNT(*) ... GROUP BY status
    counts = dict(db.execute(select(Ticket.status, func.count(Ticket.id)).where(*todays).group_by(Ticket.status)).all())

    # Waiting time = joined -> called, for today's tickets that were called (works on Postgres and SQLite)
    called = db.execute(select(Ticket.created_at, Ticket.called_at).where(*todays, Ticket.called_at.is_not(None))).all()
    waits = [(called_at - created_at).total_seconds() / 60 for created_at, called_at in called]
    avg_wait = round(sum(waits) / len(waits)) if waits else None

    return OrganisationAnalytics(
        organisation_id=organisation.id,
        date=today,
        total_tickets_today=sum(counts.values()),
        waiting_count=counts.get(TicketStatus.WAITING.value, 0),
        called_count=counts.get(TicketStatus.CALLED.value, 0),
        serving_count=counts.get(TicketStatus.SERVING.value, 0),
        completed_count=counts.get(TicketStatus.COMPLETED.value, 0),
        skipped_count=counts.get(TicketStatus.SKIPPED.value, 0),
        cancelled_count=counts.get(TicketStatus.CANCELLED.value, 0),
        avg_wait_minutes=avg_wait,
    )
