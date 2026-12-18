"""Runtime settings shared by the API and the command line tools."""

from pathlib import Path

from pydantic import PositiveFloat, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",  # The root .env also contains frontend variables.
        hide_input_in_errors=True,
    )

    database_url: SecretStr | None = None
    admin_token: SecretStr | None = None
    probe_region: str = "github-us"
    cors_origins: list[str] = ["http://localhost:3000"]

    dns_timeout: PositiveFloat = 3.0
    tcp_timeout: PositiveFloat = 4.0
    tls_timeout: PositiveFloat = 4.0
    http_timeout: PositiveFloat = 8.0
    total_timeout: PositiveFloat = 10.0

    def require_database_url(self) -> str:
        url = self.database_url.get_secret_value().strip() if self.database_url else ""
        if not url:
            raise ValueError("Set DATABASE_URL in the repository root .env or environment.")
        if not url.startswith(("postgresql://", "postgres://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URL.")
        return url
