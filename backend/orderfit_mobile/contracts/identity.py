from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, SecretStr, StringConstraints, field_validator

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
