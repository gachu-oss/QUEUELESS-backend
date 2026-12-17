"""
Demo accounts and data for presentations.

    python -m app.seed_demo

Creates (only what is missing, so it is safe to run again):
- an admin, two staff and five customer accounts, all with the same demo password
- three real Nairobi CBD organisations (KCB, I&M Bank, Huduma Centre GPO) with services and counters,
  the staff assigned to counters; organisations from earlier versions of this script are removed
- today's queue: some tickets completed, one being served and some waiting, so every dashboard has data

Run it on the morning of a demo: queues restart every day, so it adds a fresh queue for today
if today has none yet. It writes to the database in DATABASE_URL (normally Supabase).
"""

import os
import sys
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.clock import queue_today
from app.core.security import hash_password
from app.models.counter import Counter
from app.models.organisation import MemberRole, Organisation, OrganisationMember
from app.models.profile import Profile, UserRole
from app.models.service import Service
from app.models.ticket import Ticket, TicketEvent, TicketStatus
from app.services import ticket_service

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "QueueLess2026")

ADMIN = ("Amina Wanjiru", "admin@queueless.demo")
STAFF = [("Brian Otieno", "staff1@queueless.demo"), ("Cynthia Mutua", "staff2@queueless.demo")]
CUSTOMERS = [
    ("David Kamau", "customer1@queueless.demo"),
    ("Esther Njeri", "customer2@queueless.demo"),
    ("Faith Achieng", "customer3@queueless.demo"),
    ("George Kiprop", "customer4@queueless.demo"),
    ("Halima Hassan", "customer5@queueless.demo"),
]

# (name, slug, location, description, [(service name, prefix, minutes, description)], [counter names])
# Real places in and around Nairobi CBD, so the demo looks like the city it is built for.
ORGANISATIONS = [
    (
        "KCB Bank - Moi Avenue",
        "kcb-moi-avenue",
        "Kencom House, Moi Avenue, Nairobi CBD",
        "Deposits, withdrawals, account opening, cards and loans.",
        [
            ("Cash Deposits & Withdrawals", "CS", 5, "Deposit or withdraw cash at the teller."),
            ("Account Opening & Cards", "AC", 12, "Open an account, replace a card or get a statement."),
            ("Loans & Mortgages", "LN", 15, "Speak to a relationship officer about a loan."),
        ],
        ["Teller 1", "Customer Service Desk", "Loans Desk"],
    ),
    (
        "I&M Bank - Kenyatta Avenue",
        "im-bank-kenyatta-avenue",
        "I&M Bank Tower, Kenyatta Avenue, Nairobi CBD",
        "Cash services, accounts, forex and money transfers.",
        [
            ("Cash Services", "CS", 4, "Deposits and withdrawals."),
            ("Customer Service", "CU", 10, "Accounts, cards and statements."),
            ("Forex & Remittances", "FX", 8, "Buy or sell foreign currency and send money abroad."),
        ],
        ["Teller 1", "Desk 1", "Forex Desk"],
    ),
    (
        "Huduma Centre - GPO",
        "huduma-centre-gpo",
        "Teleposta Towers, Kenyatta Avenue, Nairobi CBD",
        "Government services: national IDs, birth certificates, driving licences and business registration.",
        [
            ("National ID & Birth Certificates", "ID", 15, "Apply for or replace an ID or birth certificate."),
            ("Driving Licence Renewal", "DL", 10, "Renew a driving licence."),
            ("Business Registration", "BR", 12, "Register a business name or company."),
        ],
        ["Counter 1", "Counter 2", "Counter 3"],
    ),
]

# Organisations from earlier versions of this script. Seeding removes them, with their tickets,
# so the organisation list only shows the organisations above.
OLD_DEMO_SLUGS = ["queueless-demo-clinic", "queueless-demo-bank"]

# Today's demo queue for KCB's Cash Deposits & Withdrawals: minutes ago each customer joined.
# The first two are completed, the third is being served and the rest are waiting.
QUEUE_MINUTES_AGO = [55, 42, 30, 18, 6]


def _remove_old_demo_orgs(db: Session) -> None:
    """Delete organisations made by earlier versions of this script, with their tickets."""
    old_ids = list(db.scalars(select(Organisation.id).where(Organisation.slug.in_(OLD_DEMO_SLUGS))))
    if not old_ids:
        return
    # Children first: tickets do not cascade in Supabase, and SQLite (tests) skips cascades
    old_tickets = select(Ticket.id).where(Ticket.organisation_id.in_(old_ids))
    db.execute(delete(TicketEvent).where(TicketEvent.ticket_id.in_(old_tickets)))
    db.execute(delete(Ticket).where(Ticket.organisation_id.in_(old_ids)))
    for model in (OrganisationMember, Counter, Service):
        db.execute(delete(model).where(model.organisation_id.in_(old_ids)))
    db.execute(delete(Organisation).where(Organisation.id.in_(old_ids)))
    db.commit()


def _get_or_create_user(db: Session, full_name: str, email: str, role: UserRole) -> Profile:
    user = db.scalar(select(Profile).where(func.lower(Profile.email) == email))
    if user is None:
        user = Profile(full_name=full_name, email=email, password_hash=hash_password(DEMO_PASSWORD), role=role)
        db.add(user)
        db.flush()
    return user


def _get_or_create_org(db: Session, admin: Profile, name, slug, location, description) -> Organisation:
    org = db.scalar(select(Organisation).where(Organisation.slug == slug))
    if org is None:
        org = Organisation(name=name, slug=slug, location=location, description=description, created_by=admin.id)
        db.add(org)
        db.flush()
    _ensure_member(db, org, admin, MemberRole.ORG_ADMIN, None)
    return org


def _ensure_member(db: Session, org: Organisation, user: Profile, role: MemberRole, counter: Counter | None):
    member = db.scalar(
        select(OrganisationMember).where(
            OrganisationMember.organisation_id == org.id, OrganisationMember.user_id == user.id
        )
    )
    if member is None:
        member = OrganisationMember(organisation_id=org.id, user_id=user.id, role=role.value)
        db.add(member)
    member.is_active = True
    if counter is not None:
        member.counter_id = counter.id


def _get_or_create_service(db: Session, org: Organisation, name, prefix, minutes, description) -> Service:
    service = db.scalar(select(Service).where(Service.organisation_id == org.id, Service.prefix == prefix))
    if service is None:
        service = Service(
            organisation_id=org.id,
            name=name,
            prefix=prefix,
            avg_service_minutes=minutes,
            description=description,
            is_active=True,
        )
        db.add(service)
        db.flush()
    return service


def _get_or_create_counter(db: Session, org: Organisation, name: str, number: int, service: Service | None) -> Counter:
    counter = db.scalar(select(Counter).where(Counter.organisation_id == org.id, Counter.name == name))
    if counter is None:
        counter = Counter(
            organisation_id=org.id,
            name=name,
            counter_number=number,
            service_id=service.id if service else None,
            is_active=True,
        )
        db.add(counter)
        db.flush()
    return counter


def _seed_todays_queue(db: Session, service: Service, counter: Counter, staff: Profile, customers: list[Profile]) -> int:
    """Fill today's queue for one service, unless it already has tickets today. Returns tickets created."""
    has_tickets = db.scalar(
        select(func.count(Ticket.id)).where(Ticket.service_id == service.id, Ticket.ticket_date == queue_today())
    )
    if has_tickets:
        return 0

    for customer, minutes_ago in zip(customers, QUEUE_MINUTES_AGO):
        joined = ticket_service.join_queue(db, customer, service.id)
        ticket = db.get(Ticket, joined.id)
        ticket.created_at = ticket.created_at - timedelta(minutes=minutes_ago)  # as if they joined earlier
        db.commit()

    # Staff serve the first two, and start serving the third (the real queue logic sets the times)
    for _ in range(2):
        called = ticket_service.call_next(db, staff, service.id, counter.id)
        ticket_service.change_status(db, staff, called.id, TicketStatus.SERVING)
        ticket_service.change_status(db, staff, called.id, TicketStatus.COMPLETED)
    called = ticket_service.call_next(db, staff, service.id, counter.id)
    ticket_service.change_status(db, staff, called.id, TicketStatus.SERVING)
    return min(len(customers), len(QUEUE_MINUTES_AGO))


def seed(db: Session) -> dict:
    """Create whatever demo data is missing. Returns a summary of what is there."""
    _remove_old_demo_orgs(db)
    admin = _get_or_create_user(db, *ADMIN, UserRole.ADMIN)
    staff = [_get_or_create_user(db, name, email, UserRole.STAFF) for name, email in STAFF]
    customers = [_get_or_create_user(db, name, email, UserRole.CUSTOMER) for name, email in CUSTOMERS]

    orgs = []
    for name, slug, location, description, services, counters in ORGANISATIONS:
        org = _get_or_create_org(db, admin, name, slug, location, description)
        made_services = [_get_or_create_service(db, org, *service) for service in services]
        made_counters = [
            _get_or_create_counter(db, org, counter_name, number, service)  # counter N serves service N
            for number, (counter_name, service) in enumerate(zip(counters, made_services), start=1)
        ]
        # Each staff member works at one counter in each organisation
        for person, counter in zip(staff, made_counters):
            _ensure_member(db, org, person, MemberRole.STAFF, counter)
        orgs.append((org, made_services, made_counters))
        db.commit()

    _, kcb_services, kcb_counters = orgs[0]  # today's queue: KCB's Cash Deposits & Withdrawals
    tickets_created = _seed_todays_queue(db, kcb_services[0], kcb_counters[0], staff[0], customers)
    return {
        "accounts": 1 + len(staff) + len(customers),
        "organisations": [org.name for org, _, _ in orgs],
        "tickets_created_today": tickets_created,
    }


def main() -> None:  # pragma: no cover - runs against the real database
    from app.core.config import settings
    from app.db.session import SessionLocal

    if not settings.DATABASE_URL:
        sys.exit("DATABASE_URL is not set. Add it to .env first.")
    with SessionLocal() as db:
        summary = seed(db)
    print(f"Demo data ready: {summary['accounts']} accounts, organisations: {', '.join(summary['organisations'])}")
    print(f"Tickets added to today's queue: {summary['tickets_created_today']}")
    print(f"Log in with any demo account, password: {DEMO_PASSWORD}")


if __name__ == "__main__":  # pragma: no cover
    main()
