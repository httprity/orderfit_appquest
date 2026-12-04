from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from orderfit_mobile.contracts.financial_views import FinancialSummaryResponse
from orderfit_mobile.contracts.orders import (
    CalendarDate,
    HashHex,
    NonnegativeMinorUnits,
    ReviewFinding,
)
from orderfit_mobile.engine.integration import CoverageRequirement

SignedMinorUnits = Annotated[str, StringConstraints(pattern=r"^-?(0|[1-9][0-9]{0,18})$")]


class EvaluateOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: UUID
    expected_version: Annotated[StrictInt, Field(ge=1)]
    expected_input_version: Annotated[StrictInt, Field(ge=1)]
    expected_financial_revision: Annotated[StrictInt, Field(ge=1)]


class OperationView(BaseModel):
    operation_id: UUID
    order_id: UUID
    snapshot_id: UUID
    status: Literal["pending", "running", "succeeded", "failed"]
    evaluation_id: UUID | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
    attempt_count: int = 0
    max_attempts: int = 3
    lease_expires_at: datetime | None = None


class DatedEventView(BaseModel):
    event_key: str
    scope: Literal["order", "financing"]
    source_id: str
    kind: str
    event_date: CalendarDate
    amount_minor: NonnegativeMinorUnits
    direction: Literal["in", "out"]
    certainty: Literal["confirmed", "expected", "estimated"]


class MinimumChangeView(BaseModel):
    min_deposit_pct: Annotated[int, Field(ge=0, le=100)] | None = None
    max_funding_gap_as_is_minor: NonnegativeMinorUnits | None = None
    first_breach_with_full_deposit: CalendarDate | None = None


class CancellationEffectView(BaseModel):
    cancellation_id: str
    source: Literal["recorded", "what_if"]
    target_scope: Literal["order", "baseline"]
    applicable: bool
    receipts_removed_minor: NonnegativeMinorUnits
    received_minor: NonnegativeMinorUnits
    refundable_received_minor: NonnegativeMinorUnits
    refunded_minor: NonnegativeMinorUnits
    retained_minor: NonnegativeMinorUnits
    costs_paid_minor: NonnegativeMinorUnits
    costs_committed_minor: NonnegativeMinorUnits
    costs_avoided_minor: NonnegativeMinorUnits
    supplier_charges_minor: NonnegativeMinorUnits = "0"
    compensation_received_minor: NonnegativeMinorUnits = "0"
    salvage_proceeds_minor: NonnegativeMinorUnits = "0"
    cash_effect_minor: SignedMinorUnits
    net_order_cash_minor: SignedMinorUnits
    unrecovered_spend_minor: NonnegativeMinorUnits
    confirmed_loss_minor: NonnegativeMinorUnits
    still_unrecovered_minor: NonnegativeMinorUnits


class ScenarioSummaryView(BaseModel):
    scenario: Literal["base", "downside", "severe"]
    lowest_balance_minor: SignedMinorUnits
    lowest_headroom_minor: SignedMinorUnits
    lowest_date: CalendarDate
    lowest_balance_date: CalendarDate
    first_breach_date: CalendarDate | None = None
    first_order_caused_breach_date: CalendarDate | None = None
    first_reserve_shortfall_date: CalendarDate | None = None
    shortfall_minor: NonnegativeMinorUnits
    max_funding_gap_minor: NonnegativeMinorUnits
    absolute_gap_minor: NonnegativeMinorUnits
    shortage_days: Annotated[int, Field(ge=0)]
    final_balance_minor: SignedMinorUnits
    hard_feasible: bool
    meets_target: bool
    cancellations: list[CancellationEffectView] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class CounterTermOptionView(BaseModel):
    option_key: str
    rank: int | None = None
    kind: Literal["accept", "decline"]
    deposit_pct: int
    extension_days: int
    extension_surcharge_bps: int
    resilience_level: Annotated[int, Field(ge=0, le=3)] | None
    net_revenue_minor: NonnegativeMinorUnits
    concession_minor: NonnegativeMinorUnits
    surcharge_minor: NonnegativeMinorUnits
    profit_before_financing_minor: SignedMinorUnits
    base_incremental_profit_minor: SignedMinorUnits
    financing_cost_minor: NonnegativeMinorUnits
    borrowed_minor: NonnegativeMinorUnits
    profit_given_up_minor: NonnegativeMinorUnits
    excluded_cost_keys: list[str]
    cash_terms: list[DatedEventView]
    hard_feasible: bool
    meets_target: bool
    scenarios: list[ScenarioSummaryView]


class OrderCoverageRequirementView(BaseModel):
    input_version: int
    financial_revision: int
    requirement: CoverageRequirement | None = None
    findings: list[ReviewFinding]


class EvaluationView(BaseModel):
    id: UUID
    business_id: UUID
    order_id: UUID
    snapshot_id: UUID
    snapshot_hash: HashHex
    input_version: int
    financial_revision: int
    engine_version: str
    reference_input_hash: HashHex
    currency: Literal["BDT"] = "BDT"
    evaluated_at: datetime
    decision: Literal[
        "accept_as_is", "accept_with_changes", "decline_or_renegotiate", "needs_input"
    ]
    summary: FinancialSummaryResponse | None = None
    risk_level: Literal["safe", "conditional", "unsafe", "review"]
    target_resilience_level: Annotated[int, Field(ge=1, le=3)]
    reason_codes: list[str]
    baseline: list[ScenarioSummaryView]
    as_is: CounterTermOptionView
    counter_terms: list[CounterTermOptionView]
    recommended_option_key: str | None = None
    minimum_change: MinimumChangeView | None = None
    assumptions: list[str]
    alerts: list[ReviewFinding]
    is_stale: bool = False


class CashSeriesPointView(BaseModel):
    date: CalendarDate
    baseline_trough_minor: SignedMinorUnits
    baseline_close_minor: SignedMinorUnits
    candidate_trough_minor: SignedMinorUnits
    candidate_close_minor: SignedMinorUnits
    reserve_minor: NonnegativeMinorUnits
    effective_floor_minor: SignedMinorUnits


class CashSeriesView(BaseModel):
    evaluation_id: UUID
    option_key: str
    scenario: Literal["base", "downside", "severe"]
    currency: Literal["BDT"] = "BDT"
    points: list[CashSeriesPointView]
