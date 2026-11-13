"""Applink settings: one endpoint variable per provisioned service.

An unset URL means that API is not provisioned for this application, so the client must
refuse locally instead of sending a request the platform would reject (E1309). Point a URL
at a local mock server to develop without the real platform; never branch on an
environment name to choose a URL.
"""

from enum import StrEnum

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApplinkService(StrEnum):
    SMS_SEND = "sms_send"
    USSD_SEND = "ussd_send"
    SUBSCRIPTION_SEND = "subscription_send"
    SUBSCRIPTION_QUERY_BASE = "subscription_query_base"
    SUBSCRIPTION_CHARGING_INFO = "subscription_charging_info"
    OTP_REQUEST = "otp_request"
    OTP_VERIFY = "otp_verify"
    CAAS_DEBIT = "caas_debit"
    CAAS_OTP_VERIFY = "caas_otp_verify"
    CAAS_BALANCE = "caas_balance"


class ApplinkSettings(BaseSettings):
    """Read from APPLINK_* environment variables. Not loaded by RuntimeConfiguration yet."""

    model_config = SettingsConfigDict(env_prefix="APPLINK_", env_file=None, extra="ignore")

    app_id: str | None = None
    password: SecretStr | None = None

    sms_send_url: str | None = None
    ussd_send_url: str | None = None
    subscription_send_url: str | None = None
    subscription_query_base_url: str | None = None
    subscription_charging_info_url: str | None = None
    otp_request_url: str | None = None
    otp_verify_url: str | None = None
    caas_debit_url: str | None = None
    caas_otp_verify_url: str | None = None
    caas_balance_url: str | None = None

    # Outbound HTTP timeout. A timeout is an UNKNOWN outcome, never a failure to retry blindly.
    timeout_seconds: float = 10.0

    def url_for(self, service: ApplinkService) -> str | None:
        return getattr(self, f"{service.value}_url")

    def is_enabled(self, service: ApplinkService) -> bool:
        return bool(self.app_id and self.password and self.url_for(service))
