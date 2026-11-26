import re
from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

MinorUnits = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,17}$")]
NonnegativeMinorUnits = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,17})$")]
HashHex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def validate_date(value: object) -> object:
    if type(value) is date or (
        isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
    ):
        return value
    raise ValueError("Use YYYY-MM-DD")


CalendarDate = Annotated[date, BeforeValidator(validate_date)]


class SupplierCost(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_minor: MinorUnits
    event_date: CalendarDate


class CreateOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_ref: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=64, pattern=r"^[^\x00-\x1f\x7f]+$"
        ),
    ]
    customer_id: UUID
    order_date: CalendarDate
    delivery_date: CalendarDate
    payment_days: Annotated[int, Field(strict=True, ge=0, le=999)]
    order_value_minor: MinorUnits
    supplier_cost: SupplierCost | None = None

    @model_validator(mode="after")
    def validate_timeline(self) -> "CreateOrder":
        if self.delivery_date < self.order_date:
            raise ValueError("Delivery precedes the order")
        if self.supplier_cost is not None and self.supplier_cost.event_date < self.order_date:
            raise ValueError("Supplier cost precedes the order")
        if self.order_date > date.max - timedelta(days=self.payment_days):
            raise ValueError("Payment date is outside the supported range")
        return self


class OrderView(CreateOrder):
    id: UUID
    business_id: UUID
    currency: Literal["BDT"] = "BDT"
    status: Literal["draft", "confirmed", "accepted"] = "draft"
    version: int = 1
    input_version: int = 1
    confirmed_snapshot_id: UUID | None = None
    live_evaluation_id: UUID | None = None


class UpdateOrder(CreateOrder):
    expected_version: Annotated[StrictInt, Field(ge=1)]


class ReopenOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[StrictInt, Field(ge=1)]


class AcceptOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: UUID


class OrderAcceptanceView(BaseModel):
    order_id: UUID
    evaluation_id: UUID
    accepted_at: datetime


class OrderPage(BaseModel):
    items: list[OrderView]
    next_cursor: UUID | None


class CreateCustomer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$"
        ),
    ]


class CustomerView(BaseModel):
    id: UUID
    name: str


class OpeningCashView(BaseModel):
    amount_minor: NonnegativeMinorUnits
    as_of_date: CalendarDate
    currency: Literal["BDT"] = "BDT"
    source: str


class OpeningBalanceReconciliationView(BaseModel):
    balance_version: int
    engine_amount_minor: str


class ReservePolicyView(BaseModel):
    id: UUID
    revision: int
    min_reserve_minor: NonnegativeMinorUnits
    effective_date: CalendarDate
    currency: Literal["BDT"] = "BDT"
    source: str


ObligationForecastStatus = Literal["original", "revised", "immediate", "unscheduled"]


class ObligationView(BaseModel):
    id: UUID
    revision: int
    direction: Literal["in", "out"]
    amount_minor: MinorUnits
    event_date: CalendarDate
    description: str
    source: str
    forecast_date: CalendarDate | None = None
    forecast_amount_minor: NonnegativeMinorUnits | None = None
    forecast_status: ObligationForecastStatus | None = None
    expected_date: CalendarDate | None = None
    # Historical confirmed obligations omit certainty from their canonical snapshot.
    certainty: Literal["expected", "confirmed"] = Field(
        default="confirmed", exclude_if=lambda certainty: certainty == "confirmed"
    )


class ReviewFinding(BaseModel):
    code: str
    field: str | None
    message: str
    blocking: bool
    resolution: Literal["correct_input", "provide_evidence", "acknowledge_coverage", "refresh"]


class ConfirmedSnapshotView(BaseModel):
    snapshot_id: UUID
    order_id: UUID
    snapshot_hash: HashHex
    order_version: int
    input_version: int
    financial_revision: int
    confirmed_by: UUID
    confirmed_at: datetime
    forecast_reference_date: CalendarDate | None = None


class OrderReviewView(BaseModel):
    order_id: UUID
    order: OrderView
    version: int
    input_version: int
    financial_revision: int
    opening_cash: OpeningCashView | None
    opening_balance_reconciliation: OpeningBalanceReconciliationView | None = None
    reserve_policy: ReservePolicyView | None
    obligations: list[ObligationView]
    forecast_reference_date: CalendarDate
    assumptions: list[str]
    findings: list[ReviewFinding]
    snapshot_hash: HashHex | None
    confirmed_snapshot: ConfirmedSnapshotView | None
    latest_evaluation_id: UUID | None = None
    is_stale: bool = False


class ConfirmOrderInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[StrictInt, Field(ge=1)]
    expected_input_version: Annotated[StrictInt, Field(ge=1)]
    expected_financial_revision: Annotated[StrictInt, Field(ge=1)]
    snapshot_hash: HashHex
    acknowledged_warning_codes: list[
        Annotated[str, StringConstraints(min_length=1, max_length=64)]
    ] = Field(default_factory=list, max_length=50)
