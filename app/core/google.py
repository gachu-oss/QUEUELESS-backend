from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from app.core.config import settings


class GoogleTokenError(Exception):
    pass


def verify_google_id_token(token: str) -> dict:
    """
    Verify a Google ID token sent by the frontend.
    Checks signature, issuer, audience (our client ID) and expiry.
    Returns the token claims: sub, email, email_verified, name, ...
    """
    if not settings.GOOGLE_CLIENT_ID:
        raise GoogleTokenError("Google sign-in is not configured on the server.")
    try:
        claims = id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    except ValueError as exc:  # bad signature, wrong audience, expired, malformed
        raise GoogleTokenError("Invalid Google token.") from exc
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise GoogleTokenError("Invalid Google token issuer.")
    return claims
