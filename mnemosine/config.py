from __future__ import annotations

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://mnemosine:mnemosine@localhost:5432/mnemosine"
    redis_url: str = "redis://localhost:6379/0"
    log_format: str = "console"
    master_key: str  # required — service will not start without MASTER_KEY

    # OAuth providers (leave empty to disable)
    google_client_id: str = ""
    google_client_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""

    # JWT — always required (generate with: openssl rand -hex 32)
    jwt_secret: str = "changeme-set-JWT_SECRET-env-var"
    jwt_expiry_seconds: int = 604800  # 7 days

    # OTP TTL (seconds) for post-OAuth token exchange
    otp_ttl_seconds: int = 30

    # Frontend base URL — leave empty in production (same-origin redirect).
    # In development set to the Vite dev server URL, e.g. http://localhost:3000
    frontend_base_url: str = ""

    # Free tier limits
    free_tier_max_graphs: int = 3
    free_tier_max_api_keys: int = 5
    free_tier_max_ingestion_jobs_per_month: int = 50

    model_config = {"env_file": ".env"}

    @property
    def sqlalchemy_url(self) -> str:
        """SQLAlchemy async URL derived from database_url."""
        return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    @model_validator(mode="after")
    def validate_oauth_secrets(self) -> Settings:
        """If a client_id is set, its secret must be set too."""
        if self.google_client_id and not self.google_client_secret:
            raise ValueError("GOOGLE_CLIENT_SECRET must be set when GOOGLE_CLIENT_ID is set")
        if self.github_client_id and not self.github_client_secret:
            raise ValueError("GITHUB_CLIENT_SECRET must be set when GITHUB_CLIENT_ID is set")
        return self


settings = Settings()  # type: ignore[call-arg]
