"""App-facing Applink API schemas aligned with mobile/src/lib/api/applink.ts."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

SubscriptionState = Literal[
    "NOT_LINKED",
    "INITIAL",
    "REG_PENDING",
    "REGISTERED",
    "TRIAL",
    "TEMPORARY_BLOCKED",
    "UNREGISTERED",
]

ChargeState = Literal["PENDING_OTP", "SUBMITTED", "PAID", "FAILED", "UNKNOWN"]


class PlanView(BaseModel):
    name: str
    amount_bdt: str
    frequency: str


class SubscriptionView(BaseModel):
    state: SubscriptionState
    msisdn_display: str | None = None
    plan: PlanView
    confirmed_at: datetime | None = None


class SubscriptionOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    msisdn: Annotated[
        str,
        StringConstraints(strip_whitespace=True, pattern=r"^(?:\+?880|0)1\d{9}$"),
    ]
    consent_text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=10, max_length=500),
    ]


class OtpAttemptView(BaseModel):
    attempt_id: UUID
    expires_at: datetime


class SubscriptionOtpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_id: UUID
    otp: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=10)]


class ChargeStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=2, max_length=64),
    ]


class ChargeOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    otp: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=10)]


class ChargeView(BaseModel):
    charge_id: str
    state: ChargeState
    amount_bdt: str
    purpose: str


class SmsAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=320),
    ]


class SmsAlertResultView(BaseModel):
    sent: bool
    request_id: str | None = None
    masked_address: str
