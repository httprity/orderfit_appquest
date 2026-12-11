"""App-facing Applink API schemas aligned with mobile/src/lib/api/applink.ts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_serializer

SubscriptionState = Literal[
    "NOT_LINKED",
    "INITIAL",
    "REG_PENDING",
    "REGISTERED",
    "TRIAL",
    "TEMPORARY_BLOCKED",
    "UNREGISTERED",
    "CANCEL_PENDING",
]

ChargeState = Literal["PENDING_OTP", "SUBMITTED", "PAID", "FAILED", "UNKNOWN"]


class PlanView(BaseModel):
    name: str
    amount_bdt: str
    frequency: str


class SignupTerms(BaseModel):
    version: str
    consent_text: str
    plan: PlanView


class OtpAttemptView(BaseModel):
    attempt_id: UUID
    expires_at: datetime
    status: Literal["REQUESTING", "READY"]

    @field_serializer("expires_at", when_used="json")
    def expiry_utc(self, value: datetime) -> datetime:
        return value.astimezone(UTC)


class SubscriptionView(BaseModel):
    state: SubscriptionState
    msisdn_display: str | None = None
    plan: PlanView
    confirmed_at: datetime | None = None
    cancel_available: bool = False
    signup_available: bool = False
    sms_available: bool = False
    signup_terms: SignupTerms | None = None
    otp_attempt: OtpAttemptView | None = None


class CancelSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubscriptionOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    msisdn: Annotated[
        str,
        StringConstraints(strip_whitespace=True, pattern=r"^(?:\+?880|0)1[0-9]{9}$"),
    ]
    terms_version: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class SubscriptionVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    msisdn: Annotated[
        str,
        StringConstraints(strip_whitespace=True, pattern=r"^(?:\+?880|0)1[0-9]{9}$"),
    ]


class SubscriptionOtpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_id: UUID
    # AppLink documents no PIN length; live subscription PINs are five digits.
    otp: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{4,10}$")]


class ChargeStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: Literal["decision_report_export"]
    evaluation_id: UUID
    consent_version: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ChargeOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    otp: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{4,10}$")]


class ChargeView(BaseModel):
    charge_id: str
    state: ChargeState
    amount_bdt: str
    purpose: str


class ReportQuote(BaseModel):
    amount_bdt: str
    currency: Literal["BDT"] = "BDT"
    msisdn_display: str
    consent_version: str


class ReportPurchaseSummary(ChargeView):
    evaluation_id: UUID
    evaluated_at: datetime


class ReportPurchaseView(BaseModel):
    charge: ChargeView | None = None
    quote: ReportQuote | None = None


class SmsAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=320),
    ]


class SmsAlertResultView(BaseModel):
    """Carrier acceptance. ``delivery_confirmed`` stays false until a delivery report."""

    sent: bool
    accepted: bool
    delivery_confirmed: bool = False
    request_id: str | None = None
    masked_address: str


class SmsCommandView(BaseModel):
    """A direct SMS command whose carrier outcome is not settled."""

    command_key: UUID
    state: Literal["PENDING", "UNKNOWN"]
    stale: bool
    masked_address: str
    request_id: str | None = None
    carrier_status: str | None = None
    created_at: datetime
    delivery_confirmed: Literal[False] = False
