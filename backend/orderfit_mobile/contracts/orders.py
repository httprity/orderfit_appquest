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

from orderfit_mobile.contracts.costing import Costing
from orderfit_mobile.engine.models import (
    MAX_BUSINESS_DATE,
    MAX_MONEY_ABS,
    MIN_BUSINESS_DATE,
    CostKind,
)
from orderfit_mobile.engine.money import apply_bps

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


class ExplicitPaymentTerms(BaseModel):
    model_config = ConfigDict(extra="forbid")

    advance_amount_minor: NonnegativeMinorUnits | None = None
    advance_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] | None = None
    advance_date: CalendarDate | None = None
    remaining_date: CalendarDate | None = None

    def advance_minor(self, revenue: int) -> int:
        if self.advance_amount_minor is not None:
            return int(self.advance_amount_minor)
        return apply_bps(revenue, self.advance_bps or 0)

    @model_validator(mode="after")
    def validate_advance(self) -> "ExplicitPaymentTerms":
        if self.advance_amount_minor is not None and self.advance_bps is not None:
            raise ValueError("Use either advance_amount_minor or advance_bps.")
        if self.advance_date and self.remaining_date and self.remaining_date < self.advance_date:
            raise ValueError("remaining_date precedes advance_date.")
        return self


class OrderCostLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
    kind: CostKind
    date: CalendarDate
    amount_minor: NonnegativeMinorUnits | None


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
    payment_days: Annotated[int, Field(strict=True, ge=0, le=999)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    order_value_minor: MinorUnits
    supplier_cost: SupplierCost | None = None
    payment_terms: ExplicitPaymentTerms | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    costs: Annotated[list[OrderCostLine], Field(max_length=100)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    costing: Costing | None = Field(default=None, exclude_if=lambda v: v is None)

    def costed_supplier_minor(self) -> int | None:
        """The one dated supplier payable that apparel costing describes, if any.

        Legacy orders use supplier_cost. Explicit orders use their single supplier_payment
        line; several supplier lines would need an allocation rule, so costing is refused.
        """
        if self.costs is None:
            return int(self.supplier_cost.amount_minor) if self.supplier_cost else None
        lines = [c for c in self.costs if c.kind == "supplier_payment"]
        if len(lines) != 1 or lines[0].amount_minor is None:
            return None
        return int(lines[0].amount_minor)

    def validate_costing(self) -> None:
        if not self.costing:
            return
        supplier_side = bool(
            self.costing.packaging or self.costing.cost_fx or self.costing.fabric_minor
        )
        supplier = self.costed_supplier_minor()
        if supplier_side and self.costs is not None and supplier is None:
            raise ValueError(
                "Supplier costing requires exactly one supplier_payment line with an amount."
            )
        cost = supplier or 0
        other_cost = cost
        if self.costing.packaging:
            packaging = self.costing.packaging
            other_cost = int(packaging.other_supplier_minor)
            if supplier is None or other_cost + packaging.amount_minor() != cost:
                raise ValueError("Supplier cost must equal packaging plus other supplier costs")
        if self.costing.cost_fx and supplier is None:
            raise ValueError("A supplier FX quote requires a dated supplier cost")
        for quote, amount in (
            (self.costing.revenue_fx, int(self.order_value_minor)),
            (self.costing.cost_fx, other_cost),
        ):
            if quote and quote.base_minor() != amount:
                raise ValueError("Converted BDT amount does not match the recorded quote")
        if int(self.costing.fabric_minor or 0) > other_cost:
            raise ValueError("Fabric must be included in the non-packaging supplier cost")

    @model_validator(mode="after")
    def validate_timeline(self) -> "CreateOrder":
        self.validate_costing()
        if self.delivery_date < self.order_date:
            raise ValueError("Delivery precedes the order")
        if self.payment_terms is not None:
            self.validate_explicit_terms(self.payment_terms)
            return self
        if self.payment_days is None:
            raise ValueError("Enter payment_terms or legacy payment_days.")
        if self.costs is not None:
            raise ValueError("Typed costs require payment_terms.")
        if self.supplier_cost is not None and self.supplier_cost.event_date < self.order_date:
            raise ValueError("Supplier cost precedes the order")
        if self.order_date > date.max - timedelta(days=self.payment_days):
            raise ValueError("Payment date is outside the supported range")
        return self

    def validate_explicit_terms(self, terms: ExplicitPaymentTerms) -> None:
        if self.payment_days is not None or self.supplier_cost is not None:
            raise ValueError("Use either explicit payment_terms and costs or the legacy fields.")
        if not self.costs or not any(cost.kind == "supplier_payment" for cost in self.costs):
            raise ValueError("Include a supplier payment line with an amount, zero or null.")
        if len({cost.id for cost in self.costs}) != len(self.costs):
            raise ValueError("Cost line IDs must be unique.")
        revenue = int(self.order_value_minor)
        if revenue > MAX_MONEY_ABS:
            raise ValueError(f"order_value_minor must be at most {MAX_MONEY_ABS}.")
        advance = terms.advance_minor(revenue)
        if advance > revenue:
            raise ValueError("The advance exceeds order_value_minor.")
        if advance > 0 and terms.advance_date is None:
            raise ValueError("Enter advance_date for a positive advance.")
        for cost in self.costs:
            if cost.amount_minor is not None and int(cost.amount_minor) > MAX_MONEY_ABS:
                raise ValueError(f"Each costs.amount_minor must be at most {MAX_MONEY_ABS}.")
        if advance < revenue and terms.remaining_date is None:
            raise ValueError("Enter remaining_date for the unpaid balance.")
        dates = [
            ("order_date", self.order_date),
            ("delivery_date", self.delivery_date),
            ("advance_date", terms.advance_date),
            ("remaining_date", terms.remaining_date),
            *(("costs.date", cost.date) for cost in self.costs),
        ]
        for field, day in dates:
            earliest = max(MIN_BUSINESS_DATE, self.order_date)
            if day is not None and not earliest <= day <= MAX_BUSINESS_DATE:
                raise ValueError(f"{field} must fall between {earliest} and {MAX_BUSINESS_DATE}.")


class OrderView(CreateOrder):
    id: UUID
    business_id: UUID
    customer_name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    currency: Literal["BDT"] = "BDT"
    status: Literal["draft", "confirmed", "accepted"] = "draft"
    version: int = 1
    input_version: int = 1
    confirmed_snapshot_id: UUID | None = None
    live_evaluation_id: UUID | None = None
    assessment_status: Literal["safe", "adjust", "review", "unsafe", "not_safe"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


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


class CustomerPage(BaseModel):
    items: list[CustomerView]
    next_cursor: UUID | None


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
