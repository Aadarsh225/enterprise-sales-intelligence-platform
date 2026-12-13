
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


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

    # Logging. LOG_LEVEL empty means DEBUG when DEBUG is on, else INFO.
    # LOG_FORMAT: "text" for a terminal, "json" for log collectors.
    LOG_LEVEL: str = ""
    LOG_FORMAT: Literal["text", "json"] = "text"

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
