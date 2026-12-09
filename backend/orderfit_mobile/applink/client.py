"""Server-side Banglalink Applink HTTPS client matching official Applink-as-a-Skill contracts."""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
import urllib.request
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, TypeVar

from pydantic import BaseModel

from orderfit_mobile.applink.config import ApplinkService, ApplinkSettings
from orderfit_mobile.applink.models import (
    BROADCAST_CONFIRMATION,
    BaseSizeResponse,
    CaasBalanceRequest,
    CaasBalanceResponse,
    CaasDebitRequest,
    CaasDebitResponse,
    CaasOtpVerifyRequest,
    CaasOtpVerifyResponse,
    ChargingInfoRequest,
    ChargingInfoResponse,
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
    to_tel_address,
)
from orderfit_mobile.applink.status import (
    CAAS_OTP_SENT,
    SUCCESS,
    ApplinkNotProvisioned,
    ApplinkPlatformError,
    ApplinkTimeoutError,
    ApplinkTransportError,
)

TResponse = TypeVar("TResponse", bound=BaseModel)

_NO_REDIRECT_SERVICES = frozenset(
    {
        ApplinkService.SMS_SEND,
        ApplinkService.CAAS_DEBIT,
        ApplinkService.CAAS_OTP_VERIFY,
        ApplinkService.SUBSCRIPTION_CHARGING_INFO,
    }
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ApplinkClient:
    """Typed HTTPS client for Applink CPaaS. Always inject credentials from server settings."""

    def __init__(
        self,
        settings: ApplinkSettings,
        *,
        opener: urllib.request.OpenerDirector | None = None,
    ) -> None:
        self.settings = settings
        self._opener = opener
        self._ssl_context = (
            ssl.create_default_context(cafile=settings.ca_bundle_path)
            if settings.ca_bundle_path
            else ssl.create_default_context()
        )

    def _require(self, service: ApplinkService) -> str:
        url = self.settings.url_for(service)
        if not self.settings.has_secure_endpoint(service) or url is None:
            raise ApplinkNotProvisioned(service.value)
        if service in (ApplinkService.CAAS_DEBIT, ApplinkService.CAAS_OTP_VERIFY):
            self.settings.validate_charging_pair()
        return url

    def _http_post(self, service: str, url: str, raw_body: bytes) -> dict[str, Any]:
        req = urllib.request.Request(
            url,
            data=raw_body,
            method="POST",
            headers={
                "Content-Type": "application/json;charset=utf-8",
                "Content-Length": str(len(raw_body)),
            },
        )
        try:
            if self._opener is not None:
                resp = self._opener.open(req, timeout=self.settings.timeout_seconds)
            elif service in _NO_REDIRECT_SERVICES:
                # SMS, charging, and subscriber lookup must not follow a redirect onto another host.
                opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({}),
                    _NoRedirect(),
                    urllib.request.HTTPSHandler(context=self._ssl_context),
                )
                resp = opener.open(req, timeout=self.settings.timeout_seconds)
            else:
                resp = urllib.request.urlopen(
                    req,
                    timeout=self.settings.timeout_seconds,
                    context=self._ssl_context,
                )
            with resp:
                text = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                raise ApplinkTransportError(service, "Redirect refused") from exc
            # Applink normally uses HTTP 200 even for errors; still parse body if JSON.
            text = exc.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as exc:
            timed_out = isinstance(exc.reason, TimeoutError | socket.timeout)
            if timed_out or "timed out" in str(exc).lower():
                raise ApplinkTimeoutError(service) from exc
            raise ApplinkTransportError(service, str(exc.reason)) from exc
        except TimeoutError as exc:
            raise ApplinkTimeoutError(service) from exc
        except OSError as exc:
            raise ApplinkTransportError(service, str(exc)) from exc

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ApplinkTransportError(service, f"Non-JSON response: {text[:160]}") from exc
        if not isinstance(parsed, dict):
            raise ApplinkTransportError(service, "Expected JSON object response")
        return parsed

    def _post(
        self,
        service: ApplinkService,
        body: Mapping[str, Any],
        response_model: type[TResponse],
        accepted_codes: Iterable[str] = (),
    ) -> TResponse:
        url = self._require(service)
        app_id = (self.settings.app_id or "").strip()
        password = self.settings.password.get_secret_value() if self.settings.password else ""
        payload = {
            "applicationId": app_id,
            "password": password,
            **body,
        }
        raw_bytes = json.dumps(payload).encode("utf-8")
        data = self._http_post(service.value, url, raw_bytes)
        status = str(data.get("statusCode") or "")
        allowed = {SUCCESS, *accepted_codes}
        if status not in allowed:
            raise ApplinkPlatformError(
                status_code=status or "UNKNOWN",
                status_detail=str(data.get("statusDetail") or ""),
                service=service.value,
                raw=data,
            )
        return response_model.model_validate(data)

    # ---- SMS -----------------------------------------------------------------------------

    def send_sms(
        self, request: SmsSendRequest, *, preserve_addresses: bool = False
    ) -> SmsSendResponse:
        destinations = request.destinationAddresses
        if not preserve_addresses:
            destinations = [to_tel_address(addr) for addr in destinations]
        if any(addr.strip().lower() == "tel:all" for addr in destinations):
            raise ValueError("Use broadcast_sms() for tel:all broadcasts.")
        payload = request.model_copy(update={"destinationAddresses": destinations}).model_dump(
            exclude_none=True, by_alias=True
        )
        return self._post(ApplinkService.SMS_SEND, payload, SmsSendResponse)

    def broadcast_sms(
        self,
        message: str,
        confirmation: str,
        *,
        source_address: str | None = None,
        delivery_status_request: str | None = None,
        encoding: str | None = None,
    ) -> SmsSendResponse:
        if confirmation != BROADCAST_CONFIRMATION:
            raise ValueError("[applink] Broadcast confirmation token missing")
        payload: dict[str, Any] = {
            "version": "1.0",
            "message": message,
            "destinationAddresses": ["tel:all"],
        }
        if source_address:
            payload["sourceAddress"] = source_address
        if delivery_status_request:
            payload["deliveryStatusRequest"] = delivery_status_request
        if encoding:
            payload["encoding"] = encoding
        return self._post(ApplinkService.SMS_SEND, payload, SmsSendResponse)

    # ---- USSD ----------------------------------------------------------------------------

    def send_ussd(self, request: UssdSendRequest) -> UssdSendResponse:
        payload = request.model_copy(
            update={"destinationAddress": to_tel_address(request.destinationAddress)}
        ).model_dump(exclude_none=True, by_alias=True)
        return self._post(ApplinkService.USSD_SEND, payload, UssdSendResponse)

    # ---- Subscription --------------------------------------------------------------------

    def subscription_send(self, request: SubscriptionSendRequest) -> SubscriptionSendResponse:
        payload = request.model_dump(exclude_none=True, by_alias=True)
        if not request.subscriberId.startswith("tel:"):
            payload["subscriberId"] = to_tel_address(request.subscriberId)
        return self._post(ApplinkService.SUBSCRIPTION_SEND, payload, SubscriptionSendResponse)

    def register(self, subscriber_id: str) -> SubscriptionSendResponse:
        return self.subscription_send(
            SubscriptionSendRequest(subscriberId=subscriber_id, action="1")
        )

    def unregister(self, subscriber_id: str) -> SubscriptionSendResponse:
        return self.subscription_send(
            SubscriptionSendRequest(subscriberId=subscriber_id, action="0")
        )

    def base_size(self) -> BaseSizeResponse:
        return self._post(ApplinkService.SUBSCRIPTION_QUERY_BASE, {}, BaseSizeResponse)

    def charging_info(self, subscriber_ids: Sequence[str]) -> ChargingInfoResponse:
        ids = list(subscriber_ids)
        if not ids:
            raise ValueError("charging_info requires at least one subscriberId")
        if len(ids) > 10:
            raise ValueError("charging_info accepts at most 10 MSISDNs per call")
        req = ChargingInfoRequest(
            subscriberIds=[s if s.startswith("tel:") else to_tel_address(s) for s in ids]
        )
        return self._post(
            ApplinkService.SUBSCRIPTION_CHARGING_INFO,
            req.model_dump(exclude_none=True),
            ChargingInfoResponse,
        )

    # ---- OTP -----------------------------------------------------------------------------

    def otp_request(self, request: OtpRequest) -> OtpRequestResponse:
        payload = request.model_copy(
            update={"subscriberId": to_tel_address(request.subscriberId)}
        ).model_dump(exclude_none=True, by_alias=True)
        return self._post(ApplinkService.OTP_REQUEST, payload, OtpRequestResponse)

    def otp_verify(self, request: OtpVerifyRequest) -> OtpVerifyResponse:
        return self._post(
            ApplinkService.OTP_VERIFY,
            request.model_dump(exclude_none=True, by_alias=True),
            OtpVerifyResponse,
        )

    # ---- CaaS ----------------------------------------------------------------------------

    @staticmethod
    def _caas_address(address: str) -> str:
        # Carrier-provided tel: identities can contain opaque masked data.
        return address if address.startswith("tel:") else to_tel_address(address)

    def caas_debit(self, request: CaasDebitRequest) -> CaasDebitResponse:
        """Step 1 of two-step charge. P1003 means OTP was sent and NOTHING was charged."""
        payload = request.model_copy(
            update={"subscriberId": self._caas_address(request.subscriberId)}
        ).model_dump(exclude_none=True, by_alias=True)
        return self._post(
            ApplinkService.CAAS_DEBIT,
            payload,
            CaasDebitResponse,
            accepted_codes=[CAAS_OTP_SENT],
        )

    def caas_otp_verify(self, request: CaasOtpVerifyRequest) -> CaasOtpVerifyResponse:
        """Step 2 of two-step charge. Final outcome arrives on charging notification."""
        payload = request.model_copy(
            update={"sourceAddress": self._caas_address(request.sourceAddress)}
        ).model_dump(exclude_none=True, by_alias=True)
        return self._post(ApplinkService.CAAS_OTP_VERIFY, payload, CaasOtpVerifyResponse)

    def caas_balance(self, request: CaasBalanceRequest) -> CaasBalanceResponse:
        payload = request.model_copy(
            update={"subscriberId": to_tel_address(request.subscriberId)}
        ).model_dump(exclude_none=True, by_alias=True)
        return self._post(ApplinkService.CAAS_BALANCE, payload, CaasBalanceResponse)
