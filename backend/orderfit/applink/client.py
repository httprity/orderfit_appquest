"""The only module that may call Applink over HTTP. SCAFFOLD: method bodies are stubs.

Implementation notes for the Backend role (task BE-03):
- Add `applicationId` and `password` from ApplinkSettings to every body at send time.
- Refuse locally with ApplinkNotProvisioned when `settings.is_enabled(service)` is False.
- POST JSON with `Content-Type: application/json;charset=utf-8` and the configured timeout.
- A timeout or connection reset is an UNKNOWN outcome. For CaaS, mark the charge UNKNOWN and
  settle it from the charging notification; never re-run /caas/direct/debit.
- Redact `password`, `otp`, `referenceNo` and `requestCorrelator` from every log line.
"""

from orderfit.applink.config import ApplinkService, ApplinkSettings
from orderfit.applink.models import (
    BaseSizeResponse,
    CaasDebitRequest,
    CaasDebitResponse,
    CaasOtpVerifyRequest,
    CaasOtpVerifyResponse,
    OtpRequest,
    OtpRequestResponse,
    OtpVerifyRequest,
    OtpVerifyResponse,
    SmsSendRequest,
    SmsSendResponse,
    SubscriptionSendRequest,
    SubscriptionSendResponse,
    UssdSendRequest,
    UssdSendResponse,
)


class ApplinkNotProvisioned(RuntimeError):
    """The service URL or credentials are not configured for this application."""

    def __init__(self, service: ApplinkService):
        super().__init__(f"Applink service not provisioned: {service.value}")
        self.service = service


class ApplinkClient:
    def __init__(self, settings: ApplinkSettings):
        self.settings = settings

    def _require(self, service: ApplinkService) -> str:
        url = self.settings.url_for(service)
        if not self.settings.is_enabled(service) or url is None:
            raise ApplinkNotProvisioned(service)
        return url

    # SMS -----------------------------------------------------------------------------------
    async def send_sms(self, request: SmsSendRequest) -> SmsSendResponse:
        self._require(ApplinkService.SMS_SEND)
        raise NotImplementedError("BE-03: POST sms_send_url")

    # USSD ----------------------------------------------------------------------------------
    async def send_ussd(self, request: UssdSendRequest) -> UssdSendResponse:
        self._require(ApplinkService.USSD_SEND)
        raise NotImplementedError("BE-03: POST ussd_send_url")

    # Subscription --------------------------------------------------------------------------
    async def subscription_send(self, request: SubscriptionSendRequest) -> SubscriptionSendResponse:
        self._require(ApplinkService.SUBSCRIPTION_SEND)
        raise NotImplementedError("BE-03: POST subscription_send_url")

    async def base_size(self) -> BaseSizeResponse:
        """Cheapest credentials/whitelist/connectivity smoke test: no subscriber, no charge."""
        self._require(ApplinkService.SUBSCRIPTION_QUERY_BASE)
        raise NotImplementedError("BE-03: POST subscription_query_base_url")

    # OTP (subscription activation) ---------------------------------------------------------
    async def otp_request(self, request: OtpRequest) -> OtpRequestResponse:
        self._require(ApplinkService.OTP_REQUEST)
        raise NotImplementedError("BE-03: POST otp_request_url")

    async def otp_verify(self, request: OtpVerifyRequest) -> OtpVerifyResponse:
        self._require(ApplinkService.OTP_VERIFY)
        raise NotImplementedError("BE-03: POST otp_verify_url")

    # CaaS (two-step charge) ----------------------------------------------------------------
    async def caas_debit(self, request: CaasDebitRequest) -> CaasDebitResponse:
        """Step 1. Expect P1003. Nothing is charged until caas_otp_verify succeeds."""
        self._require(ApplinkService.CAAS_DEBIT)
        raise NotImplementedError("BE-03: POST caas_debit_url (serialize with by_alias=True)")

    async def caas_otp_verify(self, request: CaasOtpVerifyRequest) -> CaasOtpVerifyResponse:
        """Step 2. Money moves here; the charging notification is still the authority."""
        self._require(ApplinkService.CAAS_OTP_VERIFY)
        raise NotImplementedError("BE-03: POST caas_otp_verify_url")
