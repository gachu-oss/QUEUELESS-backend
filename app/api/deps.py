import uuid

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.profile import Profile

bearer_scheme = HTTPBearer(auto_error=False)
_AUTH_HEADERS = {"WWW-Authenticate": "Bearer"}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Profile:
    """Reads 'Authorization: Bearer <token>' and returns the logged-in user, or 401."""
    if credentials is None:
        raise api_error(401, "NOT_AUTHENTICATED", "Please log in to continue.", _AUTH_HEADERS)
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError:  # must come before PyJWTError (it is a subclass)
        raise api_error(401, "TOKEN_EXPIRED", "Your session has expired. Please log in again.", _AUTH_HEADERS) from None
    except (jwt.PyJWTError, KeyError, ValueError):
        raise api_error(401, "INVALID_TOKEN", "Invalid authentication token.", _AUTH_HEADERS) from None

    user = db.get(Profile, user_id)
    if user is None:
        raise api_error(401, "INVALID_TOKEN", "Invalid authentication token.", _AUTH_HEADERS)
    return user



def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Profile | None:
    """
    For public endpoints that show extra data to logged-in users.
    Returns the user if a valid token is sent, otherwise None (never raises 401).
    """
    if credentials is None:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
        return db.get(Profile, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
