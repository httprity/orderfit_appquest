from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from orderfit_mobile.contracts.orders import (
    CalendarDate,
    HashHex,
    NonnegativeMinorUnits,
    ReviewFinding,
)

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


class ScenarioSummaryView(BaseModel):
    scenario: Literal["base", "downside", "severe"]
    lowest_balance_minor: SignedMinorUnits
    lowest_headroom_minor: SignedMinorUnits
    lowest_date: CalendarDate
    first_breach_date: CalendarDate | None = None
    shortfall_minor: NonnegativeMinorUnits
    hard_feasible: bool
    meets_target: bool


class CounterTermOptionView(BaseModel):
    option_key: str
    rank: int | None = None
    kind: Literal["accept", "decline"]
    deposit_pct: int
    extension_days: int
    extension_surcharge_bps: int
    base_incremental_profit_minor: SignedMinorUnits
    financing_cost_minor: NonnegativeMinorUnits
    borrowed_minor: NonnegativeMinorUnits
    profit_given_up_minor: NonnegativeMinorUnits
    hard_feasible: bool
    meets_target: bool
    scenarios: list[ScenarioSummaryView]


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
    decision: Literal["accept_as_is", "accept_with_changes", "decline_or_renegotiate"]
    risk_level: Literal["safe", "conditional", "unsafe"]
    reason_codes: list[str]
    baseline: list[ScenarioSummaryView]
    as_is: CounterTermOptionView
    counter_terms: list[CounterTermOptionView]
    recommended_option_key: str | None = None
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
