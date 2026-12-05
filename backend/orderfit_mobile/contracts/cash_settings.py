from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from orderfit_mobile.engine.models import MAX_MONEY_ABS, business_date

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


OpeningDisposition = Literal["included", "apply"]


class OpeningReconciliationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    posting_id: UUID
    disposition: OpeningDisposition


class OpeningReconciliationPosting(BaseModel):
    id: UUID
    amount_minor: Money
    direction: Literal["in", "out"]
    effective_date: Day
    kind: str
    reference: str | None
    corrects_posting_id: UUID | None
    disposition: OpeningDisposition | None


class OpeningCashReconciliationView(BaseModel):
    cutoff: Day
    financial_revision: int
    balance_version: int | None
    postings: list[OpeningReconciliationPosting]


class RecordsCoverageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    complete_through: Annotated[Day, AfterValidator(business_date)] | None


class RecordsCoverageView(RecordsCoverageInput):
    recorded_by: UUID | None = None
    recorded_at: datetime | None = None


def validate_reserve_buffer(value: str) -> str:
    if int(value) > MAX_MONEY_ABS:
        raise ValueError(f"Reserve buffer must be at most {MAX_MONEY_ABS} minor units")
    return value


class CashSettingsUpdate(CashSettingsInput):
    max_advance_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] | None = None
    reserve_buffer_minor: Annotated[Money, AfterValidator(validate_reserve_buffer)] | None = None
    records_coverage: RecordsCoverageInput = Field(
        default_factory=lambda: RecordsCoverageInput(complete_through=None)
    )
    opening_reconciliation: list[OpeningReconciliationDecision] | None = None
    expected_financial_revision: Annotated[int, Field(strict=True, ge=1, le=2147483647)]

    @model_validator(mode="after")
    def require_input(self) -> "CashSettingsUpdate":
        if (
            self.opening_cash is None
            and self.reserve_policy is None
            and not self.model_fields_set.intersection(
                {"records_coverage", "max_advance_bps", "reserve_buffer_minor"}
            )
        ):
            raise ValueError("Provide at least one cash setting")
        if self.opening_reconciliation is not None and self.opening_cash is None:
            raise ValueError("Provide the opening cash reviewed against these postings")
        return self


class CashSettingsView(BaseModel):
    max_advance_bps: int | None
    reserve_buffer_minor: Money | None
    financial_revision: int
    opening_cash: OpeningCash | None
    reserve_policy: CashReserve | None
    records_coverage: RecordsCoverageView
