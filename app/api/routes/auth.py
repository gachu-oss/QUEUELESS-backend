from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.profile import Profile
from app.schemas.auth import GoogleAuthRequest, LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _error(example_code: str) -> dict:
    return {"content": {"application/json": {"example": {"detail": {"code": example_code, "message": "..."}}}}}


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: _error("EMAIL_ALREADY_REGISTERED")},
)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    """Create an account with full name, email, role (CUSTOMER | STAFF | ADMIN) and password."""
    return auth_service.register_user(db, data)


@router.post("/login", response_model=TokenResponse, responses={401: _error("INVALID_CREDENTIALS")})
def login(data: LoginRequest, db: Session = Depends(get_db)):
    """Sign in with email and password."""
    return auth_service.login_user(db, data)


@router.post("/google", response_model=TokenResponse, responses={401: _error("INVALID_GOOGLE_TOKEN")})
def google(data: GoogleAuthRequest, db: Session = Depends(get_db)):
    """Sign in or sign up with a Google ID token from the frontend's Google button."""
    return auth_service.google_sign_in(db, data)


@router.get("/me", response_model=UserOut, responses={401: _error("NOT_AUTHENTICATED")})
def me(current_user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the logged-in user. Send 'Authorization: Bearer <access_token>'."""
    return auth_service.user_out(db, current_user)
