"""Typed what-if request and response (``agent.whatif.v1``).

Financial blocks reuse the EN-08 evaluation views from ``contracts/evaluations.py``
unchanged, so the app reads a what-if exactly like a normal evaluation. Every figure in
these models comes from the engine through ``compute_order_evaluation``.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from orderfit_mobile.agent.changes import WhatIfChange
from orderfit_mobile.contracts.evaluations import (
    CashSeriesPointView,
    CounterTermOptionView,
    MinimumChangeView,
    ScenarioSummaryView,
    SignedMinorUnits,
)
from orderfit_mobile.contracts.orders import HashHex, ReviewFinding

SCHEMA_VERSION = "agent.whatif.v1"
Status = Literal["completed", "needs_clarification", "unsupported", "rejected", "failed"]
Provenance = Literal["live", "recorded", "template", "mock"]
ScenarioName = Literal["base", "downside", "severe"]


class AgentContext(BaseModel):
    """Optional identifiers the backend passes through for logs. Not verified here:
    authentication and tenant checks belong to the API layer that calls the agent."""

    model_config = ConfigDict(extra="forbid")

    business_id: UUID | None = None
    order_id: UUID | None = None
    request_id: str | None = Field(default=None, max_length=100)


class WhatIfRequest(BaseModel):
    """Proposed HTTP body for the mobile what-if route (Pantha owns the route)."""

    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, Field(min_length=1, max_length=1000)]
    snapshot_id: UUID
    expected_input_version: Annotated[int, Field(ge=1)]
    expected_financial_revision: Annotated[int, Field(ge=1)]


class Notice(BaseModel):
    code: str
    message: str


class LanguageInfo(BaseModel):
    """Where the interpretation came from. ``fallback_code`` explains a template answer
    when live or recorded was configured (for example ``TIMEOUT`` or ``NOT_CONFIGURED``)."""

    prompt_version: str
    model: str | None = None
    response_id: str | None = None
    fallback_code: str | None = None


class AssessmentView(BaseModel):
    """One engine evaluation, in EN-08 field names."""

    decision: Literal["accept_as_is", "accept_with_changes", "decline_or_renegotiate"]
    risk_level: Literal["safe", "conditional", "unsafe"]
    target_resilience_level: Annotated[int, Field(ge=1, le=3)]
    reason_codes: list[str]
    recommended_option_key: str | None = None
    minimum_change: MinimumChangeView | None = None
    baseline: list[ScenarioSummaryView]
    as_is: CounterTermOptionView
    counter_terms: list[CounterTermOptionView]
    focus_option_key: str
    # Daily cash points of the focus plan; empty unless requested (see run_what_if).
    focus_series: dict[ScenarioName, list[CashSeriesPointView]] = {}
    alerts: list[ReviewFinding]
    assumptions: list[str]


class ScenarioComparison(BaseModel):
    scenario: ScenarioName
    original_lowest_balance_minor: SignedMinorUnits
    updated_lowest_balance_minor: SignedMinorUnits
    lowest_balance_change_minor: SignedMinorUnits
    original_max_funding_gap_minor: SignedMinorUnits
    updated_max_funding_gap_minor: SignedMinorUnits
    original_shortage_days: int
    updated_shortage_days: int
    original_hard_feasible: bool
    updated_hard_feasible: bool


class ComparisonView(BaseModel):
    original_option_key: str
    updated_option_key: str
    original_risk_level: str
    updated_risk_level: str
    original_decision: str
    updated_decision: str
    original_profit_minor: SignedMinorUnits
    updated_profit_minor: SignedMinorUnits
    scenarios: list[ScenarioComparison]


class WhatIfResponse(BaseModel):
    schema_version: Literal["agent.whatif.v1"] = SCHEMA_VERSION
    status: Status
    provenance: Provenance
    language: LanguageInfo
    interpretation: list[str] = []
    applied_changes: list[WhatIfChange] = []
    clarification: str | None = None
    unsupported_reason: str | None = None
    error: Notice | None = None
    engine_version: str | None = None
    original_snapshot_sha256: HashHex | None = None
    scenario_snapshot_sha256: HashHex | None = None
    original: AssessmentView | None = None
    updated: AssessmentView | None = None
    comparison: ComparisonView | None = None
    explanation: list[str] = []
    explanation_provenance: Literal["template"] = "template"
    short_summary: Annotated[str, Field(max_length=160)] | None = None
    warnings: list[Notice] = []
    context: AgentContext | None = None
