"""
Create an admin account, or turn an existing account into an admin.

Signing up can only make Customer or Staff accounts, so admins are created here:

    python -m app.create_admin --email admin@example.com --name "Jane Doe"
    python -m app.create_admin --email admin@example.com --name "Jane Doe" --all-organisations

The password is read from ADMIN_PASSWORD, or asked for if that is not set, so it never
appears in the shell history or in the code. --all-organisations also makes the admin an
ORG_ADMIN of every organisation, so their Admin Dashboard opens on one straight away.
It writes to the database in DATABASE_URL (normally Supabase) and is safe to run again.
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.organisation import MemberRole, Organisation, OrganisationMember
from app.models.profile import Profile, UserRole


def create_admin(db: Session, email: str, full_name: str, password: str, all_organisations: bool = False) -> Profile:
    """Create the admin, or update the account with this email to be an admin. Returns the profile."""
    email = email.strip().lower()
    full_name = " ".join(full_name.split())
    if len(full_name) < 2:
        raise ValueError("Full name must be at least 2 characters")
    if not 6 <= len(password.encode("utf-8")) <= 72:
        raise ValueError("Password must be 6 to 72 characters")

    user = db.scalar(select(Profile).where(func.lower(Profile.email) == email))
    if user is None:
        user = Profile(email=email, full_name=full_name, role=UserRole.ADMIN, password_hash="")
        db.add(user)
    user.full_name = full_name
    user.role = UserRole.ADMIN
    user.password_hash = hash_password(password)
    db.flush()

    if all_organisations:
        for org in db.scalars(select(Organisation)):
            member = db.scalar(
                select(OrganisationMember).where(
                    OrganisationMember.organisation_id == org.id, OrganisationMember.user_id == user.id
                )
            )
            if member is None:
                member = OrganisationMember(organisation_id=org.id, user_id=user.id, role=MemberRole.ORG_ADMIN.value)
                db.add(member)
            member.role = MemberRole.ORG_ADMIN.value
            member.is_active = True

    db.commit()
    db.refresh(user)
    return user


def main(argv: list[str] | None = None) -> None:  # pragma: no cover - runs against the real database
    from app.core.config import settings
    from app.db.session import SessionLocal

    parser = argparse.ArgumentParser(description="Create an admin account or make an existing account an admin.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True, help="Full name")
    parser.add_argument(
        "--all-organisations", action="store_true", help="Also make them ORG_ADMIN of every organisation"
    )
    args = parser.parse_args(argv)

    if not settings.DATABASE_URL:
        sys.exit("DATABASE_URL is not set. Add it to .env first.")
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password for the admin: ")
    with SessionLocal() as db:
        try:
            user = create_admin(db, args.email, args.name, password, args.all_organisations)
        except ValueError as exc:
            sys.exit(str(exc))
    print(f"Admin ready: {user.full_name} <{user.email}>")


if __name__ == "__main__":  # pragma: no cover
    main()
