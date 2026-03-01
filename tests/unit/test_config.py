from __future__ import annotations

import pytest
from pydantic import ValidationError


def test_settings_reads_master_key_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MASTER_KEY", "test-secret")
    from mnemosine.config import Settings

    s = Settings()
    assert s.master_key == "test-secret"


def test_settings_requires_master_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings must raise ValidationError if MASTER_KEY is not set."""
    monkeypatch.delenv("MASTER_KEY", raising=False)
    from mnemosine.config import Settings

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
