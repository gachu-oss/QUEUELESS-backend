import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Index, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class UserRole(str, enum.Enum):
    CUSTOMER = "CUSTOMER"  # joins queues
    STAFF = "STAFF"        # counter staff: calls and serves tickets
    ADMIN = "ADMIN"        # organisation admin: manages services, counters, staff


class Profile(Base):
    """Maps to the existing public.profiles table in Supabase (see sql/001_auth_profiles.sql)."""

    __tablename__ = "profiles"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_id: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, create_constraint=False, length=20),
        nullable=False,
        default=UserRole.CUSTOMER,
    )
    phone: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


# Emails are unique regardless of capitalisation (matches the index in Supabase)
Index("profiles_email_lower_key", func.lower(Profile.email), unique=True)
