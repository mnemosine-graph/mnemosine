from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://mnemosine:mnemosine@localhost:5432/mnemosine"
    redis_url: str = "redis://localhost:6379/0"
    log_format: str = "console"
    master_key: str  # required — service will not start without MASTER_KEY

    model_config = {"env_file": ".env"}


settings = Settings()  # type: ignore[call-arg]  # master_key is provided via MASTER_KEY env var
