"""Applink status codes, wire acknowledgement envelope, and typed error classes."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any

SUCCESS = "S1000"
CAAS_OTP_SENT = "P1003"
ACK_BODY = {"statusCode": SUCCESS, "statusDetail": "Success"}

# Platform-side transient errors safe to retry ONLY on non-debit idempotent reads/SMS.
TRANSIENT = frozenset({"E1318", "E1319", "E1341", "E1601", "E1602", "E1603"})

# Provisioning or credential configuration errors — retrying will never help.
CONFIGURATION = frozenset(
    {"E1301", "E1303", "E1309", "E1311", "E1313", "E1315", "E1328", "E1331"}
)


class ApplinkErrorCode(StrEnum):
    APP_NOT_ALLOWED_FOR_OPERATOR = "E1301"
    HOST_NOT_ALLOWED = "E1303"
    PERMANENT_CHARGING_ERROR = "E1308"
    SERVICE_NOT_PROVISIONED = "E1309"
    MISSING_MANDATORY_FIELD = "E1312"
    AUTHENTICATION_FAILED = "E1313"
    INVALID_URI = "E1315"
    TPS_LIMIT = "E1318"
    TPD_LIMIT = "E1319"
    INSUFFICIENT_BALANCE = "E1326"
    DUPLICATE_REQUEST = "E1337"
    NUMBER_NOT_WHITELISTED = "E1343"
    TEMPORARY_SYSTEM_ERROR = "E1603"
    INVALID_OTP = "E1850"
    OTP_EXPIRED = "E1851"
    INVALID_REFERENCE = "E1855"
    INVALID_REQUEST = "E1856"


class ApplinkPlatformError(Exception):
    """Error returned by Applink with a non-S1000 statusCode."""

    def __init__(
        self,
        status_code: str,
        status_detail: str,
        service: str,
        raw: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(f"[{status_code}] {status_detail} ({service})")
        self.status_code = status_code
        self.status_detail = status_detail
        self.service = service
        self.raw = raw

    @property
    def retryable(self) -> bool:
        return self.status_code in TRANSIENT

    @property
    def is_configuration(self) -> bool:
        return self.status_code in CONFIGURATION


class ApplinkTimeoutError(TimeoutError):
    """Raised when an Applink HTTP request times out (outcome is UNKNOWN)."""

    def __init__(self, service: str, detail: str = "Request timed out") -> None:
        super().__init__(f"[TIMEOUT] {detail} ({service})")
        self.service = service


class ApplinkTransportError(RuntimeError):
    """Raised on network/TLS failure or malformed non-JSON HTTP response."""

    def __init__(self, service: str, detail: str) -> None:
        super().__init__(f"[TRANSPORT] {detail} ({service})")
        self.service = service


class ApplinkNotProvisioned(RuntimeError):
    """Raised locally when credentials or an endpoint URL are not configured."""

    def __init__(self, service: str) -> None:
        super().__init__(f"Applink service not provisioned: {service}")
        self.service = service


def is_success(code: str | None) -> bool:
    return code == SUCCESS


def is_pending(code: str | None) -> bool:
    return bool(code) and code.startswith("P")
