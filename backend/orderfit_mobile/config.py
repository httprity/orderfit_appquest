from pydantic import AliasChoices, Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ORDERFIT_MOBILE_", populate_by_name=True, hide_input_in_errors=True
    )

    database_name: str = "orderfit_mobile"
    database_url: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("ORDERFIT_MOBILE_DATABASE_URL", "DATABASE_URL")
    )
    on_render: bool = Field(default=False, validation_alias="RENDER")
    cors_origins: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "ORDERFIT_MOBILE_CORS_ORIGINS", "ORDERFIT_MOBILE_ALLOWED_ORIGINS", "ALLOWED_ORIGINS"
        ),
    )

    @field_validator("database_url")
    @classmethod
    def validate_runtime_target(
        cls, value: SecretStr | None, info: ValidationInfo
    ) -> SecretStr | None:
        if value is not None:
            try:
                url = make_url(value.get_secret_value())
            except (ArgumentError, ValueError):
                raise ValueError("Invalid database URL") from None
            # Ignore unrelated platform URLs before constructing a pool or opening a connection.
            if (
                url.database != info.data.get("database_name")
                or {"dbname", "service"} & url.query.keys()
            ):
                return None
            if (url.host or "").lower().endswith(".neon.tech"):
                if url.query.get("sslmode") != "verify-full":
                    raise ValueError("Neon connections require sslmode=verify-full")
        return value
