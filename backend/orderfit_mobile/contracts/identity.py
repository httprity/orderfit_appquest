from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, SecretStr, StringConstraints, field_validator

from orderfit_mobile.contracts.cash_settings import CashSettingsInput
from orderfit_mobile.contracts.orders import HashHex

Role = Literal["owner", "risk_officer", "commercial_lead", "auditor", "viewer"]


class SignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^\s\x00]+@[^\s\x00]+$"
        ),
    ]
    password: SecretStr

    @field_validator("password")
    @classmethod
    def limit_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value().encode("utf-8")) <= 1024:
            raise ValueError("Invalid password length")
        return value


class SignUp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^\s\x00]+@[^\s\x00]+$"
        ),
    ]
    password: SecretStr
    full_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    ]
    business_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=160),
    ]
    currency: Literal["BDT"] = "BDT"
    timezone: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ] = "Asia/Dhaka"
    cash_settings: CashSettingsInput | None = None

    @field_validator("password")
    @classmethod
    def limit_password(cls, value: SecretStr) -> SecretStr:
        if not 12 <= len(value.get_secret_value().encode("utf-8")) <= 1024:
            raise ValueError("Invalid password length")
        return value


class MembershipView(BaseModel):
    business_id: UUID
    role: Role


class SessionView(BaseModel):
    user_id: UUID
    email: str
    memberships: list[MembershipView]


class MobileSession(BaseModel):
    token: str
    session: SessionView


class StepUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_id: UUID
    bundle_id: UUID
    bundle_hash: HashHex
    purpose: Literal["send_message"] = "send_message"
    password: SecretStr

    @field_validator("password")
    @classmethod
    def limit_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value().encode("utf-8")) <= 1024:
            raise ValueError("Invalid password length")
        return value


class StepUpView(BaseModel):
    grant_id: UUID
    expires_at: datetime
    bundle_hash: HashHex
