from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables or the .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "QueueLess API"
    DATABASE_URL: str = ""
    DB_PRE_PING: bool = True  # see app/db/session.py; false speeds up local development
    CORS_ORIGINS: str = "http://localhost:5173"
    # Optional pattern for extra frontend URLs, e.g. Vercel previews: https://.*\.vercel\.app
    CORS_ORIGIN_REGEX: str = ""

    # JWT (tokens issued by this API)
    JWT_SECRET: str  # required: the app will not start without it
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    BCRYPT_ROUNDS: int = 12  # password hashing cost; tests lower it to run fast

    # Login brute-force protection: this many wrong passwords per email + IP blocks it for N minutes
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # Google sign-in: OAuth 2.0 Web client ID from Google Cloud Console
    GOOGLE_CLIENT_ID: str = ""

    # Queues restart every day at midnight in this time zone (ticket numbers go back to 001)
    QUEUE_TIMEZONE: str = "Africa/Nairobi"

    @property
    def database_url(self) -> str:
        """
        DATABASE_URL for SQLAlchemy. Supabase and Render show it as postgres:// or postgresql://;
        both are changed to postgresql+psycopg2:// so it can be pasted as-is.
        """
        url = self.DATABASE_URL.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg2://" + url[len(prefix):]
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        return [clean for origin in self.CORS_ORIGINS.split(",") if (clean := origin.strip().rstrip("/"))]


settings = Settings()
