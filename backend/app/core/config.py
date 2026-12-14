
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    APP_NAME: str = "NexaSales API"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    # Never default to True: debug mode returns full tracebacks to API clients.
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    # A sign-in session lasts this long; refreshing never extends it.
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    # A replaced refresh token presented again within this many seconds (two
    # browser requests refreshing at once) gets a new access token only.
    # Later, it is treated as theft and the whole session is revoked.
    REFRESH_TOKEN_REUSE_GRACE_SECONDS: int = 30

    # Logging. LOG_LEVEL empty means DEBUG when DEBUG is on, else INFO.
    # LOG_FORMAT: "text" for a terminal, "json" for log collectors.
    LOG_LEVEL: str = ""
    LOG_FORMAT: Literal["text", "json"] = "text"

    # Sign-in brute-force protection: this many failures for one email within
    # the window lock that email for the rest of the window. 0 disables it.
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # PostgreSQL connection. Either set the individual DB_* values, or set
    # DATABASE_URL, which takes precedence when present.
    DATABASE_URL: SecretStr | None = None
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "nexasales_db"
    DB_USER: str = "postgres"
    DB_PASSWORD: SecretStr = SecretStr("")

    # Connection pool tuning.
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_CONNECT_TIMEOUT: int = 5
    DB_ECHO: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def _check_production_safety(self):
        """Refuse to start in production with settings that are unsafe there."""
        if self.APP_ENV.lower() != "production":
            return self
        secret = self.JWT_SECRET_KEY
        if len(secret) < MIN_JWT_SECRET_LENGTH or secret.startswith("replace_with"):
            raise ValueError(
                f"JWT_SECRET_KEY must be a random value of at least {MIN_JWT_SECRET_LENGTH} characters in production"
            )
        if self.DEBUG:
            raise ValueError("DEBUG must be False in production: it returns tracebacks to API clients")
        return self

    @property
    def database_url(self) -> URL:
        """SQLAlchemy URL for the configured database.

        URL.create() escapes special characters in the password, so values
        containing @, :, / or % work without manual URL encoding.
        """
        if self.DATABASE_URL is not None:
            return make_url(self.DATABASE_URL.get_secret_value())

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value() or None,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    @property
    def database_url_safe(self) -> str:
        """The database URL with the password masked, safe for logs."""
        return self.database_url.render_as_string(hide_password=True)


settings = Settings()
