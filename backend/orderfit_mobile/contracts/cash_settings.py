from datetime import date
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Money = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,17})$")]
Source = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=240, pattern=r"^[^\x00]+$"),
]


def parse_day(value: object) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str) and len(value) == 10:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    raise ValueError("Use a calendar date in YYYY-MM-DD format")


Day = Annotated[date, BeforeValidator(parse_day)]


class OpeningCash(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: Money
    as_of_date: Day
    source: str


class CashReserve(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_reserve_minor: Money
    effective_date: Day
    source: str


class OpeningCashInput(OpeningCash):
    source: Source


class CashReserveInput(CashReserve):
    source: Source


class CashSettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opening_cash: OpeningCashInput | None = None
    reserve_policy: CashReserveInput | None = None


class CashSettingsUpdate(CashSettingsInput):
    expected_financial_revision: Annotated[int, Field(strict=True, ge=1, le=2147483647)]

    @model_validator(mode="after")
    def require_input(self) -> "CashSettingsUpdate":
        if self.opening_cash is None and self.reserve_policy is None:
            raise ValueError("Provide at least one cash setting")
        return self


class CashSettingsView(BaseModel):
    financial_revision: int
    opening_cash: OpeningCash | None
    reserve_policy: CashReserve | None
