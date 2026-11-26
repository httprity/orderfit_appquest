from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORDERFIT_MOBILE_")

    database_url: SecretStr | None = None
    cors_origins: list[str] = []
