from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

Language = Literal["en", "bn"]
EmailAddress = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=254,
        pattern=r"^[^@\s\p{Cc}]+@[^@\s\p{Cc}]+$",
    ),
]


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailAddress
    lang: Language = "en"


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: SecretStr
    lang: Language = "en"

    @field_validator("password")
    @classmethod
    def bounded_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value().encode()) <= 1024:
            raise ValueError("Invalid password length")
        return value


class LinkConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr

    @model_validator(mode="after")
    def valid_token(self) -> "LinkConfirmation":
        token = self.token.get_secret_value()
        if (
            len(token) != 43
            or not token.isascii()
            or not all(char.isalnum() or char in "-_" for char in token)
        ):
            raise ValueError("Invalid link format")
        return self


class ResetConfirmation(LinkConfirmation):
    password: SecretStr
    password_confirmation: SecretStr

    @model_validator(mode="after")
    def strong_matching_password(self) -> "ResetConfirmation":
        password = self.password.get_secret_value()
        if len(password) < 15 or len(password.encode()) > 1024:
            raise ValueError("Use at least 15 characters and no more than 1024 UTF-8 bytes")
        if password != self.password_confirmation.get_secret_value():
            raise ValueError("Passwords must match")
        return self


class EmailVerification(BaseModel):
    verified: bool


class AccountMailAccepted(BaseModel):
    status: Literal["accepted"] = "accepted"
