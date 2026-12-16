from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables or the .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "QueueLess API"
    DATABASE_URL: str = ""
    CORS_ORIGINS: str = "http://localhost:5173"

    # JWT (tokens issued by this API)
    JWT_SECRET: str  # required: the app will not start without it
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Google sign-in: OAuth 2.0 Web client ID from Google Cloud Console
    GOOGLE_CLIENT_ID: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
