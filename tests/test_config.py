"""Tests for settings loading.

Each test pins one behaviour we rely on, so this file doubles as executable
documentation of the failure modes.

Isolation: the autouse fixture chdir's into an empty temp directory, so the
relative `.env` path resolves to nothing and the developer's real `.env` can't
leak in and make results differ per machine.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from sti.config import Settings, get_settings

REQUIRED = {
    "POSTGRES_USER": "sti",
    "POSTGRES_PASSWORD": "hunter2",
    "POSTGRES_DB": "sti",
}


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for key, value in REQUIRED.items():
        monkeypatch.setenv(key, value)


def _build() -> Settings:
    """Construct Settings from the environment.

    The ignore is explained in config.py: pydantic's @dataclass_transform makes
    mypy synthesize an __init__ demanding every field as an argument, which is
    wrong for BaseSettings. Kept in one helper rather than at nine call sites.
    """
    return Settings()  # type: ignore[call-arg]


def test_loads_required_values_from_environment() -> None:
    settings = _build()
    assert settings.postgres_user == "sti"
    assert settings.postgres_db == "sti"


def test_port_is_coerced_from_string_to_int(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment variables are always strings; the annotation drives parsing."""
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    settings = _build()
    assert settings.postgres_port == 5433
    assert isinstance(settings.postgres_port, int)


def test_non_numeric_port_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PORT", "not-a-port")
    with pytest.raises(ValidationError, match="postgres_port"):
        _build()


def test_missing_required_field_fails_loudly_and_names_the_field(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The point of no-defaults: a clear error instead of a bad connection."""
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    with pytest.raises(ValidationError, match="postgres_password"):
        _build()


def test_password_is_masked_in_repr() -> None:
    """SecretStr keeps the value out of logs and tracebacks by default."""
    settings = _build()
    assert "hunter2" not in repr(settings)
    assert settings.postgres_password.get_secret_value() == "hunter2"


def test_dsn_is_derived_from_the_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "db.example.com")
    monkeypatch.setenv("POSTGRES_PORT", "6000")
    settings = _build()
    assert settings.postgres_dsn == "postgresql://sti:hunter2@db.example.com:6000/sti"


def test_dsn_percent_encodes_special_characters(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unescaped @ or / in a password silently breaks URL parsing."""
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss/word")
    settings = _build()
    assert "p%40ss%2Fword" in settings.postgres_dsn
    assert "p@ss/word" not in settings.postgres_dsn


def test_safe_dsn_hides_the_password() -> None:
    settings = _build()
    assert "hunter2" not in settings.safe_dsn
    assert settings.safe_dsn.startswith("postgresql://sti:***@")


def test_get_settings_is_cached() -> None:
    """Same object every call — the environment is parsed once."""
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()
