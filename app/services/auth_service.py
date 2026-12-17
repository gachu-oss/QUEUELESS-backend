from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.core.google import GoogleTokenError, verify_google_id_token
from app.core.security import create_access_token, hash_password, verify_password
from app.models.profile import Profile
from app.schemas.auth import GoogleAuthRequest, LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services.organisation_management import get_user_organisation_id


def _normalise_email(email: str) -> str:
    return email.strip().lower()


def _find_by_email(db: Session, email: str) -> Profile | None:
    return db.scalar(select(Profile).where(func.lower(Profile.email) == _normalise_email(email)))


def _token_response(db: Session, user: Profile) -> TokenResponse:
    token = create_access_token(user_id=str(user.id), role=user.role.value)
    return TokenResponse(access_token=token, user=user_out(db, user))


def user_out(db: Session, user: Profile) -> UserOut:
    """The user as the API returns it, including the organisation they work in."""
    out = UserOut.model_validate(user)
    out.organisation_id = get_user_organisation_id(db, user)
    return out


def _save_new_user(db: Session, user: Profile) -> Profile:
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two sign-ups with the same email at the same moment
        db.rollback()
        raise api_error(409, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists.") from None
    db.refresh(user)
    return user


def register_user(db: Session, data: RegisterRequest) -> TokenResponse:
    if _find_by_email(db, data.email):
        raise api_error(409, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists.")
    user = Profile(
        full_name=data.full_name,
        email=_normalise_email(data.email),
        password_hash=hash_password(data.password),
        role=data.role,
    )
    return _token_response(db, _save_new_user(db, user))


def login_user(db: Session, data: LoginRequest) -> TokenResponse:
    user = _find_by_email(db, data.email)
    # Same message for "no such email" and "wrong password" so emails can't be discovered.
    if not user or not verify_password(data.password, user.password_hash):
        raise api_error(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
    return _token_response(db, user)


def google_sign_in(db: Session, data: GoogleAuthRequest) -> TokenResponse:
    try:
        claims = verify_google_id_token(data.id_token)
    except GoogleTokenError as exc:
        raise api_error(401, "INVALID_GOOGLE_TOKEN", str(exc)) from None

    if not claims.get("email") or not claims.get("email_verified"):
        raise api_error(401, "GOOGLE_EMAIL_NOT_VERIFIED", "Your Google email address is not verified.")

    google_id = claims["sub"]

    # 1. Returning Google user
    user = db.scalar(select(Profile).where(Profile.google_id == google_id))
    if user:
        return _token_response(db, user)

    # 2. Existing email/password account -> link Google to it (Google verified the email)
    user = _find_by_email(db, claims["email"])
    if user:
        user.google_id = google_id
        db.commit()
        db.refresh(user)
        return _token_response(db, user)

    # 3. New account
    user = Profile(
        full_name=(claims.get("name") or claims["email"].split("@")[0]).strip(),
        email=_normalise_email(claims["email"]),
        google_id=google_id,
        password_hash=None,
        role=data.role,
    )
    return _token_response(db, _save_new_user(db, user))
