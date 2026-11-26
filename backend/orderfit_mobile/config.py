import os

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    """Runtime settings for the standalone mobile backend.

    Keeps the mobile runtime target strictly isolated from legacy web DB URLs while
    allowing standard Render/Neon `DATABASE_URL` when it explicitly targets `database_name`.
    """

    model_config = SettingsConfigDict(
        env_prefix="ORDERFIT_MOBILE_",
        populate_by_name=True,
        hide_input_in_errors=True,
    )

    database_name: str = "orderfit_mobile"
    database_url: SecretStr | None = None
    cors_origins: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "ORDERFIT_MOBILE_CORS_ORIGINS",
            "ORDERFIT_MOBILE_ALLOWED_ORIGINS",
            "ALLOWED_ORIGINS",
        ),
    )
    on_render: bool = Field(default=False, validation_alias="RENDER")

    @model_validator(mode="after")
    def validate_and_resolve_database_url(self) -> "Settings":
        candidate = self.database_url
        from_fallback = False
        if candidate is None:
            fallback = (os.environ.get("DATABASE_URL") or "").strip()
            if fallback:
                candidate = SecretStr(fallback)
                from_fallback = True
        if candidate is None:
            return self

        try:
            url = make_url(candidate.get_secret_value())
        except (ArgumentError, ValueError):
            if from_fallback:
                return self
            raise ValueError("Invalid database URL") from None

        # Ignore unrelated platform URLs (e.g. legacy web `orderfit`) before opening a pool.
        if url.database != self.database_name or {"dbname", "service"} & url.query.keys():
            self.database_url = None
            return self

        if (url.host or "").lower().endswith(".neon.tech"):
            if url.query.get("sslmode") != "verify-full":
                raise ValueError("Neon connections require sslmode=verify-full")

        self.database_url = candidate
        return self
