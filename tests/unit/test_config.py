from __future__ import annotations

import importlib
import os

import pytest
from pydantic import ValidationError


def test_settings_reads_master_key_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MASTER_KEY", "test-secret")
    import mnemosine.config as config_module

    importlib.reload(config_module)
    from mnemosine.config import Settings

    s = Settings()
    assert s.master_key == "test-secret"


def test_settings_requires_master_key() -> None:
    """Settings must raise ValidationError if MASTER_KEY is not set."""
    env_backup = os.environ.pop("MASTER_KEY", None)
    try:
        import mnemosine.config as config_module

        with pytest.raises(ValidationError):
            importlib.reload(config_module)
    finally:
        if env_backup is not None:
            os.environ["MASTER_KEY"] = env_backup
