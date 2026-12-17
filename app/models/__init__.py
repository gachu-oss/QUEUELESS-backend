# Importing the models registers their tables on Base.metadata
from app.models.counter import Counter  # noqa: F401
from app.models.organisation import MemberRole, Organisation, OrganisationMember  # noqa: F401
from app.models.profile import Profile, UserRole  # noqa: F401
from app.models.service import Service  # noqa: F401
from app.models.ticket import Ticket, TicketEvent, TicketStatus  # noqa: F401
