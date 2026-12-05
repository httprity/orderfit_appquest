"""Ask OrderFit v2 contracts (``agent.ask.v2``): one question about one saved order.

The backend builds an ``OrderContext`` from its own authorized records (the business's order,
its current engine input and the business policy) and passes the app's ``AskRequest``. The
agent answers with an ``AskResponse``. It never stores the conversation: a clarification
returns ``pending``, which the app sends back with the answer (approved decision Q13).

Everything is advisory. The saved order and its terms are never changed, nothing is sent to
the customer, and every figure in the answer comes from the deterministic engine.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from orderfit_mobile.agent.ask_changes import AskKind
from orderfit_mobile.engine.fitting import PlanComparison
from orderfit_mobile.engine.integration import FinancialSummary, Notice
from orderfit_mobile.engine.models import BusinessPolicy, EngineInput

ASK_VERSION = "agent.ask.v2"
MAX_QUESTION_CHARS = 1000
MAX_CLARIFICATION_TURNS = 3
ADVISORY = {
    "en": "Advisory only. Your original order hasn't changed. Nothing has been sent to your "
          "customer.",
    "bn": "শুধু পরামর্শ। আপনার মূল অর্ডার বদলায়নি। গ্রাহককে কিছু পাঠানো হয়নি।",
}

Question = Annotated[str, StringConstraints(min_length=1, max_length=MAX_QUESTION_CHARS)]
Need = Literal["advance_value", "customer_delay_value", "supplier_cost_value",
               "supplier_days_value", "reserve_value", "cost_value", "unclear"]
UnsupportedReason = Literal["installments", "production_timing", "financing", "action_request",
                            "coverage_statement", "cross_order", "other"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ContextRef(Strict):
    """What the app last saw. Any value given must match the saved order now, else the
    question is rejected as stale (the app reloads the order first)."""

    order_id: str
    input_version: int | None = None
    financial_revision: int | None = None
    saved_input_hash: str | None = None


class Pending(Strict):
    """An unanswered clarification, returned by the agent and sent back by the app as is."""

    question: Question  # the canonical question that needed a value
    need: Need
    input_hash: str  # the saved input it was asked about
    turn: int = Field(ge=1, le=MAX_CLARIFICATION_TURNS)


class AskRequest(Strict):
    question: Question
    context: ContextRef
    pending: Pending | None = None
    reply_language: Literal["auto", "en", "bn"] = "auto"


class OrderContext(BaseModel):
    """Built by the backend from its own records after authorization (never from the app).

    ``engine_input``: the order's current engine input, as the evaluation service maps it.
    ``policy``: the business policy setting (None = not configured)."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    business_id: str
    order_id: str
    order_ref: str | None = None
    customer_name: str | None = None
    input_version: int | None = None
    financial_revision: int | None = None
    engine_input: EngineInput
    policy: BusinessPolicy | None = None


class ChangeView(Strict):
    """A validated change as the owner reads it. ``value``: days, signed bps or minor units."""

    kind: AskKind
    value: int | None = None
    date: dt.date | None = None
    text: str  # in the reply language, e.g. "Advance: 10% (৳72,500) on 18 Dec 2026"


class AskProvenance(Strict):
    """Who read the question. ``interpretation``: ``template`` (the deterministic grammar),
    ``live`` / ``recorded`` (a real model's answer, live or replayed) or ``mock`` (tests)."""

    interpretation: Literal["template", "live", "recorded", "mock"]
    model_consulted: bool
    fallback_code: str | None = None
    model: str | None = None
    response_id: str | None = None
    prompt_version: str
    calculator_version: str | None = None


class AskLanguage(Strict):
    question: Literal["en", "bn", "banglish"]
    reply: Literal["en", "bn"]


class AskError(Strict):
    code: str
    message: str


class AskResponse(Strict):
    schema_version: Literal["agent.ask.v2"] = ASK_VERSION
    status: Literal["completed", "needs_clarification", "unsupported", "rejected", "failed"]
    order_id: str
    saved_input_hash: str | None = None
    language: AskLanguage
    provenance: AskProvenance
    changes: list[ChangeView] = Field(default_factory=list)
    notices: list[Notice] = Field(default_factory=list)  # assumptions the answer relies on
    warnings: list[Notice] = Field(default_factory=list)  # policy and coverage
    original: FinancialSummary | None = None  # the saved terms, exactly
    hypothetical: FinancialSummary | None = None  # the saved terms with the changes
    comparisons: list[PlanComparison] = Field(default_factory=list)  # per scenario
    answer: list[str] = Field(default_factory=list)  # sentences; figures from the engine only
    short_summary: str = ""  # ASCII, at most 160 characters (SMS / USSD)
    advisory: str
    clarification: str | None = None
    options: list[str] = Field(default_factory=list)  # suggested answers (chips)
    pending: Pending | None = None
    unsupported_reason: UnsupportedReason | None = None
    error: AskError | None = None
    changed_saved_input: Literal[False] = False
