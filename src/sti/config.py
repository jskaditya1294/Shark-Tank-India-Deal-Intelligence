"""Application settings, read once from the environment and validated.

Locally the values come from `.env`. In CI there is no `.env` — GitHub Actions
injects real environment variables — and pydantic-settings reads both, with
actual environment variables taking precedence. So the same code works in both
places with no branching.
"""

from functools import lru_cache
from urllib.parse import quote

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Everything the application needs from its environment.

    This class is the inventory: if it isn't here, we don't read it. `.env.example`
    should always mirror these fields.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # The process environment holds hundreds of unrelated variables (PATH,
        # TEMP, ...). Without this, pydantic would reject every one of them.
        # The cost is that a typo'd optional var is silently ignored — which is
        # partly why required fields below have no defaults.
        extra="ignore",
        case_sensitive=False,
    )

    # --- Required. No defaults, on purpose. -------------------------------
    #
    # A default here would turn "variable is missing" into "connected to the
    # wrong thing", and the resulting auth error would send you debugging
    # Postgres instead of your environment.
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str

    # --- Optional, with defaults that are genuinely correct fallbacks. -----
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    @property
    def postgres_dsn(self) -> str:
        """Connection string, derived so host and port can never disagree with it.

        Credentials are percent-encoded: a password containing `@`, `/`, or `:`
        would otherwise break URL parsing and produce a baffling connection error.
        """
        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password.get_secret_value(), safe="")
        return (
            f"postgresql://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def safe_dsn(self) -> str:
        """The DSN with the password masked. Use this anywhere it might be logged."""
        user = quote(self.postgres_user, safe="")
        return (
            f"postgresql://{user}:***"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the singleton settings object.

    A factory rather than a module-level `settings = Settings()` because
    instantiating at import time would make *importing* this module require a
    valid environment — breaking any test or tool that doesn't need one.

    Cached, so the environment is parsed once. Tests that change environment
    variables must call `get_settings.cache_clear()`.
    """
    # Pydantic v2 marks its metaclass with @dataclass_transform (PEP 681), so
    # mypy synthesizes __init__(*, postgres_user=..., postgres_password=...)
    # from the fields. That is right for BaseModel and wrong for BaseSettings,
    # whose whole job is to fill those fields from the environment instead.
    # One narrowly-scoped ignore here beats weakening strict mode globally or
    # adding defaults that would break the fail-loudly rule above.
    return Settings()  # type: ignore[call-arg]
