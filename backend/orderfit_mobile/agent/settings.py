"""AI agent configuration, read from backend environment variables only.

Nothing here is sent to the app. The API key is a ``SecretStr`` and is never logged or
returned. Production chooses the mode; ``mock`` is not a valid environment value (mock
providers are injected by tests and the developer CLI only).
"""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORDERFIT_MOBILE_AI_", extra="ignore")

    # template: deterministic grammar only, no network (default, safe everywhere).
    # recorded: replay captured provider responses from ``recordings_dir``.
    # live: call the configured provider; falls back to template on any failure.
    mode: Literal["template", "recorded", "live"] = "template"
    provider: Literal["openai_compatible"] = "openai_compatible"
    api_key: SecretStr | None = None
    base_url: str | None = None  # e.g. the provider's /v1 root; no default endpoint
    model: str | None = None
    timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 20
    max_attempts: Annotated[int, Field(ge=1, le=3)] = 2
    max_output_tokens: Annotated[int, Field(ge=128, le=4096)] = 800
    recordings_dir: Path | None = None
    # Live mode only: also write each successful provider response here (sanitized).
    capture_dir: Path | None = None

    @model_validator(mode="after")
    def live_needs_provider(self):
        if self.base_url is not None and not self.base_url.startswith(
            ("https://", "http://localhost", "http://127.0.0.1")
        ):
            raise ValueError(
                "ORDERFIT_MOBILE_AI_BASE_URL must be https (or a localhost test server)"
            )
        return self

    @property
    def live_ready(self) -> bool:
        return bool(
            self.api_key and self.api_key.get_secret_value() and self.base_url and self.model
        )

    def public_summary(self) -> dict:
        """Safe to log: never includes the key."""
        return {
            "mode": self.mode,
            "provider": self.provider,
            "model": self.model,
            "base_url_set": self.base_url is not None,
            "api_key_set": self.api_key is not None,
            "timeout_seconds": self.timeout_seconds,
            "max_attempts": self.max_attempts,
        }
