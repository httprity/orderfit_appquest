"""Typed Applink payloads, with field names exactly as the platform publishes them.

Credentials (`applicationId`, `password`) are added by the client at send time and are
not part of these request models. Response models ignore unknown fields and accept
numbers sent as bare JSON numbers where the docs say string.

Spelling traps that are intentional: CaaS debit uses `Currency` (capital C), the charging
notification uses `currency` and `TotalAmount`.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class _Response(BaseModel):
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)
    statusCode: str | None = None
    statusDetail: str | None = None


# ---- SMS ---------------------------------------------------------------------------------

class SmsSendRequest(_Request):
    message: str
    destinationAddresses: list[str]  # "tel:8801XXXXXXXXX"
    deliveryStatusRequest: Literal["0", "1"] | None = None
    encoding: Literal["0", "240", "245"] | None = None
    version: str = "1.0"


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
    message: str
    sessionId: str
    ussdOperation: UssdOutbound
    destinationAddress: str
    encoding: str | None = None
    version: str = "1.0"


class UssdSendResponse(_Response):
    requestId: str | None = None
    timeStamp: str | None = None


# ---- Subscription ------------------------------------------------------------------------

class SubscriptionSendRequest(_Request):
    subscriberId: str
    action: Literal["0", "1"]  # "1" register (opt-in), "0" unregister; a STRING
    version: str = "1.0"


class SubscriptionSendResponse(_Response):
    subscriptionStatus: str | None = None  # the actual state; S1000 alone proves nothing


class BaseSizeResponse(_Response):
    baseSize: str | None = None


# ---- OTP (activates a subscription; not a login) -----------------------------------------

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
    referenceNo: str | None = None  # server-side only; never sent to the client or logged


class OtpVerifyRequest(_Request):
    referenceNo: str
    otp: str


class OtpVerifyResponse(_Response):
    subscriptionStatus: str | None = None
    subscriberId: str | None = None  # opaque, possibly masked; store as given


# ---- CaaS (two-step charge) --------------------------------------------------------------

class CaasDebitRequest(_Request):
    externalTrxId: str  # our idempotency key; persist BEFORE sending
    amount: str  # decimal string, e.g. "5.00"
    subscriberId: str
    paymentInstrumentName: str = "Mobile Account"
    currency: Literal["BDT"] = Field(default="BDT", serialization_alias="Currency")


class CaasDebitResponse(_Response):
    externalTrxId: str | None = None
    requestCorrelator: str | None = None  # the referenceNo for step 2; persist it
    internalTrxId: str | None = None
    timeStamp: str | None = None


class CaasOtpVerifyRequest(_Request):
    referenceNo: str  # = requestCorrelator from step 1, NOT externalTrxId, NOT /otp referenceNo
    otp: str
    sourceAddress: str


class CaasOtpVerifyResponse(_Response):
    pass


# ---- Inbound callbacks (platform -> us) --------------------------------------------------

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
    """The platform includes `password` in this body. It is dropped here on purpose."""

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
