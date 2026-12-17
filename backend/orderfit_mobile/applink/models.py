"""Typed Applink wire models and address/money helpers matching catalog/applink-api.json."""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

_SEPARATORS = re.compile(r"[\s()\-]")
BROADCAST_CONFIRMATION = "I_HAVE_VERIFIED_THIS_GOES_TO_ALL_SUBSCRIBERS"


def to_tel_address(msisdn: str) -> str:
    """Normalise an MSISDN or masked subscriberId into Applink's `tel:880...` form."""
    trimmed = (msisdn or "").strip()
    if not trimmed:
        raise ValueError("[applink] Empty subscriber address")
    if trimmed.lower().startswith("tel:"):
        return "tel:" + _SEPARATORS.sub("", trimmed[4:]).lstrip("+")
    digits = _SEPARATORS.sub("", trimmed).lstrip("+")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0"):
        digits = "880" + digits[1:]
    return f"tel:{digits}"


def sms_carrier_address(raw: str | None) -> str | None:
    """Keep opaque carrier IDs intact for both direct sends and DLR correlation."""
    if not raw or raw.lower() == "tel:all":
        return None
    if re.fullmatch(r"(?i:tel:)[^\s]{1,200}", raw):
        body = raw[4:]
        return "tel:" + (body[1:] if re.fullmatch(r"\+[0-9]{1,15}", body) else body)
    if re.fullmatch(r"\+?[0-9]{1,15}", raw):
        return to_tel_address(raw)
    return None


def tel_addresses_equal(a: str | None, b: str | None) -> bool:
    """Compare two ``tel:`` addresses for echo-vs-sent equivalence.

    Tolerant of a leading ``+`` on either side and of ``tel:`` casing. Does NOT
    strip other characters, so carrier-issued masked subscriberIds (which can
    contain ``-``, ``_`` or other non-digit chars) are matched byte-for-byte.
    """

    def _norm(value: str | None) -> str:
        text_ = (value or "").strip()
        if not text_:
            return ""
        if text_.lower().startswith("tel:"):
            return "tel:" + text_[4:].lstrip("+")
        return text_.lstrip("+")

    return _norm(a) == _norm(b) and bool(_norm(a))


def mask_address(address: str | None) -> str:
    """Mask an address for safe display/logging; never log raw subscriber numbers."""
    if not address:
        return "tel:***"
    body = re.sub(r"^tel:", "", address, flags=re.IGNORECASE)
    if len(body) <= 6:
        return "tel:***"
    return f"tel:{body[:3]}{'*' * (len(body) - 6)}{body[-3:]}"


def mask_display_msisdn(address: str | None) -> str | None:
    """Return UI-friendly display mask like '88019•••••376'."""
    if not address:
        return None
    body = re.sub(r"^tel:", "", address, flags=re.IGNORECASE).lstrip("+")
    if len(body) <= 8:
        return body[:3] + "•••••"
    return f"{body[:5]}•••••{body[-3:]}"


def format_amount(amount: Decimal | str) -> str:
    """Format a positive BDT decimal string with exactly 2 decimal places (never float)."""
    if isinstance(amount, float):
        raise TypeError("[applink] Use Decimal or str for money, never float")
    try:
        value = Decimal(str(amount).strip())
    except InvalidOperation as exc:
        raise ValueError(f"[applink] amount is not a decimal: {amount!r}") from exc
    if not value.is_finite() or value <= 0 or value != value.quantize(Decimal("0.01")):
        raise ValueError(
            f"[applink] amount must be positive with at most two decimal places, got {amount!r}"
        )
    return f"{value:.2f}"


def has_subscription_status(response: Mapping[str, Any] | BaseModel, expected: str) -> bool:
    """Prefix check on subscriptionStatus (Applink samples carry trailing dots)."""
    raw = (
        response.get("subscriptionStatus")
        if isinstance(response, Mapping)
        else getattr(response, "subscriptionStatus", None)
    )
    actual = str(raw or "").strip().upper()
    return actual.startswith(expected.upper())


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class _Response(BaseModel):
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)
    statusCode: str | None = None
    statusDetail: str | None = None


# ---- SMS ---------------------------------------------------------------------------------


class SmsSendRequest(_Request):
    version: str = "1.0"
    message: str
    destinationAddresses: list[str]
    sourceAddress: str | None = None
    deliveryStatusRequest: Literal["0", "1"] | None = None
    encoding: Literal["0", "240", "245"] | None = None
    binaryHeader: str | None = None


class SmsDestinationResponse(_Response):
    address: str | None = None
    messageId: str | None = None
    timeStamp: str | None = None


class SmsSendResponse(_Response):
    requestId: str | None = None
    destinationResponses: list[SmsDestinationResponse] = []


# ---- USSD --------------------------------------------------------------------------------

UssdOutbound = Literal["mt-init", "mt-cont", "mt-fin"]
UssdInbound = Literal["mo-init", "mo-cont"]


class UssdSendRequest(_Request):
    version: str = "1.0"
    message: str
    sessionId: str
    ussdOperation: UssdOutbound
    destinationAddress: str
    encoding: str = "440"


class UssdSendResponse(_Response):
    requestId: str | None = None
    timeStamp: str | None = None


# ---- Subscription ------------------------------------------------------------------------


class SubscriptionSendRequest(_Request):
    subscriberId: str
    action: Literal["0", "1"]


class SubscriptionSendResponse(_Response):
    subscriptionStatus: str | None = None


class BaseSizeResponse(_Response):
    baseSize: str | None = None

    @property
    def size(self) -> int:
        return int(self.baseSize or 0)


class ChargingInfoRequest(_Request):
    subscriberIds: list[str]


class SubscriberChargingEntry(BaseModel):
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)
    subscriberId: str | None = None
    subscriptionStatus: str | None = None
    lastChargedDate: str | None = None
    lastChargedAmount: str | None = None
    lastChargedTimeStamp: str | None = None
    numberType: str | None = None
    statusCode: str | None = None
    statusDetail: str | None = None


class ChargingInfoResponse(_Response):
    subscriberChargingInfo: list[SubscriberChargingEntry] = Field(
        default_factory=list,
        # Live AppLink returns "subscriberInfo"; the published spec says "destinationResponses".
        validation_alias=AliasChoices(
            "subscriberInfo", "destinationResponses", "subscriberChargingInfo"
        ),
    )


# ---- OTP ---------------------------------------------------------------------------------


class OtpApplicationMetaData(_Request):
    client: Literal["MOBILEAPP", "WEBAPP"] | str = "MOBILEAPP"
    device: str | None = None
    os: str | None = None
    appCode: str | None = None


class OtpRequest(_Request):
    subscriberId: str
    applicationHash: str | None = None
    applicationMetaData: OtpApplicationMetaData | None = None


class OtpRequestResponse(_Response):
    referenceNo: str | None = None


class OtpVerifyRequest(_Request):
    referenceNo: str
    otp: str


class OtpVerifyResponse(_Response):
    subscriptionStatus: str | None = None
    subscriberId: str | None = None


# ---- CaaS --------------------------------------------------------------------------------


class CaasDebitRequest(_Request):
    externalTrxId: str
    amount: str
    paymentInstrumentName: str = "Mobile Account"
    subscriberId: str
    currency: Literal["BDT"] = Field(default="BDT", serialization_alias="Currency")


class CaasDebitResponse(_Response):
    externalTrxId: str | None = None
    requestCorrelator: str | None = None
    internalTrxId: str | None = None
    timeStamp: str | None = None


class CaasOtpVerifyRequest(_Request):
    referenceNo: str
    otp: str
    sourceAddress: str


class CaasOtpVerifyResponse(_Response):
    externalTrxId: str | None = None
    internalTrxId: str | None = None
    timeStamp: str | None = None


class CaasBalanceRequest(_Request):
    subscriberId: str
    paymentInstrumentName: str = "MobileAccount"
    currency: Literal["BDT"] = "BDT"


class CaasBalanceResponse(_Response):
    chargeableBalance: str | None = None
    accountStatus: str | None = None


# ---- Inbound callbacks -------------------------------------------------------------------


class _Callback(BaseModel):
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)


class SmsMoCallback(_Callback):
    applicationId: str | None = None
    sourceAddress: str | None = None
    message: str | None = None
    requestId: str | None = None
    encoding: str | None = None
    version: str | None = None


class SmsDeliveryReportCallback(_Callback):
    destinationAddress: str | None = None
    timeStamp: str | None = None
    requestId: str | None = None
    deliveryStatus: str | None = None


class UssdMoCallback(_Callback):
    applicationId: str | None = None
    message: str | None = None
    requestId: str | None = None
    sessionId: str | None = None
    ussdOperation: str | None = None
    sourceAddress: str | None = None
    vlrAddress: str | None = None
    encoding: str | None = None
    version: str | None = None


class SubscriberNotificationCallback(_Callback):
    """Strips `password` intentionally so credentials are never parsed or stored."""

    applicationId: str | None = None
    subscriberId: str | None = None
    frequency: str | None = None
    status: str | None = None
    timeStamp: str | None = None
    version: str | None = None


class ChargingNotificationCallback(_Callback):
    externalTrxId: str | None = None
    internalTrxId: str | None = None
    referenceId: str | None = None
    statusCode: str | None = None
    statusDetail: str | None = None
    TotalAmount: str | None = None
    paidAmount: str | None = None
    balanceDue: str | None = None
    currency: str | None = None
    timeStamp: str | None = None
    version: str | None = None
