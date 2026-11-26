"""Strict financial-only contracts; no HTTP, storage, source text or implicit time."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
    model_validator,
)

MIN_BUSINESS_DATE = date(2000, 1, 1)
MAX_BUSINESS_DATE = date(2100, 12, 31)
MAX_PAYMENT_DAYS = 365


def business_date(value):
    if isinstance(value, str) and len(value) == 10:
        value = date.fromisoformat(value)
    if type(value) is not date or not MIN_BUSINESS_DATE <= value <= MAX_BUSINESS_DATE:
        raise ValueError("ISO business date within 2000..2100 required")
    return value


Date = Annotated[date, BeforeValidator(business_date)]
MAX_MONEY_ABS = 9_000_000_000_000_000
Money = Annotated[int, Field(ge=-MAX_MONEY_ABS, le=MAX_MONEY_ABS)]
Positive = Annotated[Money, Field(gt=0)]
Nonnegative = Annotated[Money, Field(ge=0)]
Days = Annotated[int, Field(ge=0, le=MAX_PAYMENT_DAYS)]
Bps = Annotated[int, Field(ge=0, le=10000)]
ScenarioName = Literal["base", "downside", "severe"]
Priority = Literal[
    "profit",
    "robustness",
    "independence_any",
    "independence_customer",
    "simplicity",
    "low_financing_cost",
]


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class EventInput(Frozen):
    id: str
    date: Date
    amount: Positive
    direction: Literal["in", "out"]
    kind: Literal[
        "payroll",
        "rent",
        "tax",
        "ap_payment",
        "ar_collection",
        "loan_installment",
        "supplier_payment",
        "labour",
        "freight",
        "subcontract",
        "existing_inventory",
        "order_deposit",
        "order_receipt",
        "order_final_receipt",
        "order_stage_receipt",
        "loan_draw",
        "loan_fee",
        "loan_interest",
        "loan_repayment",
        "other",
    ]
    certainty: Literal["confirmed", "expected", "assumed"] = "confirmed"
    ccy: Literal["BDT", "USD", "EUR", "GBP"] | None = None
    invoice_ref: str | None = None


class Cost(Frozen):
    id: str
    date: Date
    amount: Positive
    kind: Literal["supplier_payment", "labour", "freight", "subcontract", "existing_inventory"]
    incremental: bool
    deferrable: bool
    ccy: Literal["BDT", "USD", "EUR", "GBP"] | None = None
    invoice_ref: str | None = None


class Terms(Frozen):
    anchor: Literal["order", "invoice", "delivery", "unknown"] | None
    days: Days
    convention: Literal["calendar"] = "calendar"


class Order(Frozen):
    revenue: Positive
    anchor_dates: dict[Literal["order", "invoice", "delivery"], Date | None]
    terms: Terms
    costs: list[Cost] = Field(max_length=2000)
    deposit_discount_bps: Bps = 0
    deposit_discount_bps_per_10pct: Bps = 0


class FinancingOffer(Frozen):
    offer_id: str
    name: str
    shape: Literal["term_loan"]
    interest_bps: Bps
    fee_bps: Bps
    fee_flat: Nonnegative
    fee_at: Literal["draw", "repayment"]
    lead_days: Days
    min: Positive
    max: Positive
    step: Positive
    term_days: Annotated[int, Field(ge=1, le=540)]
    available_from: Date | None = None
    valid_until: Date | None = None

    @model_validator(mode="after")
    def grid(self):
        if self.min > self.max or (self.max - self.min) // self.step + 1 > 200:
            raise ValueError("invalid or excessive draw grid")
        return self


class Owner(Frozen):
    priorities: list[Priority] = Field(min_length=1, max_length=6)
    min_order_profit: Nonnegative
    max_financing_cost: Nonnegative | None
    target_scenario: ScenarioName
    close_call_bps: Bps
    max_deposit_concession_bps: Bps | None = None
    max_supplier_extension_days: Days | None = None
    min_delay_tolerance_days: None = None
    max_customer_concentration_bps: None = None
    max_financing_cost_bps: None = None


class Extension(Frozen):
    days: Days
    surcharge_bps: Bps


class Space(Frozen):
    deposit_pcts: list[Annotated[int, Field(ge=0, le=100)]] = Field(min_length=1, max_length=101)
    deposit_lead_days: Days
    extensions: list[Extension] = Field(min_length=1, max_length=366)
    offer_ids: list[str] = Field(max_length=20)
    stages: list[Literal[1]] = [1]


Certainty = Literal["confirmed", "expected", "assumed"]
ORDER_RECEIPT_TARGETS = ("order_deposit", "order_receipt_1")


class Recovery(Frozen):
    """One owner-entered recovery of a dishonoured cheque. Never generated or defaulted.

    A baseline target takes an absolute ``amount``; an order receipt takes ``bps_of_target``
    because its amount differs per plan (EN-07 research U2).
    """

    date: Date
    amount: Positive | None = None
    bps_of_target: Annotated[int, Field(ge=1, le=10000)] | None = None
    via: Literal["re_presentment", "direct_payment", "legal_recovery", "other"]
    certainty: Certainty
    recovery_ref: Annotated[str, Field(min_length=1, max_length=100)] | None = None

    @model_validator(mode="after")
    def one_measure(self):
        if (self.amount is None) == (self.bps_of_target is None):
            raise ValueError("a recovery needs exactly one of amount or bps_of_target")
        return self


class Charge(Frozen):
    """A bank charge actually debited to the business (from the bank statement)."""

    date: Date
    amount: Positive
    certainty: Certainty
    charge_ref: Annotated[str, Field(min_length=1, max_length=100)] | None = None


class Dishonour(Frozen):
    """A returned cheque on a named receipt (EN-07).

    ``not_cleared``: the expected receipt never reaches the account.
    ``reversed``: the account was credited and the amount is later debited back.
    The remainder after recoveries is declared, never inferred.
    """

    id: Annotated[str, Field(min_length=1, max_length=100)]
    mode: Literal["not_cleared", "reversed"]
    target_scope: Literal["baseline", "order"] | None = None
    target_event_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    reversed_amount: Positive | None = None
    reversal_date: Date | None = None
    return_reason_code: Annotated[int, Field(ge=1, le=29)] | None = None
    cheque_issue_date: Date | None = None
    recoveries: list[Recovery] = Field(default_factory=list, max_length=10)
    charges: list[Charge] = Field(default_factory=list, max_length=10)
    remainder: Literal["outstanding", "irrecoverable"]

    @model_validator(mode="after")
    def shape(self):
        has_target = self.target_event_id is not None
        if has_target != (self.target_scope is not None):
            raise ValueError("target_scope and target_event_id go together")
        if self.target_scope == "order" and self.target_event_id not in ORDER_RECEIPT_TARGETS:
            raise ValueError("an order target is order_deposit or order_receipt_1")
        if self.mode == "not_cleared":
            if not has_target or self.reversed_amount is not None or self.reversal_date:
                raise ValueError("not_cleared needs a target and no reversal fields")
        else:
            if self.reversal_date is None:
                raise ValueError("reversed needs a reversal_date")
            if has_target == (self.reversed_amount is not None):
                raise ValueError("reversed needs either a target or a reversed_amount")
        if self.target_scope == "order" and any(r.amount is not None for r in self.recoveries):
            raise ValueError("order-receipt recoveries use bps_of_target")
        if sum(r.bps_of_target or 0 for r in self.recoveries) > 10000:
            raise ValueError("recoveries exceed the dishonoured amount")
        return self


class EventStatus(Frozen):
    """The owner's statement about one target event of a cancellation (EN-06).

    ``settled``: already paid or received (allowed up to the cancellation date).
    ``unpaid``: a receipt due on the cancellation date that has not arrived.
    ``committed``: an outflow on or after the cancellation date that must still be paid.
    ``avoided``: an outflow on or after the cancellation date that will not be paid.
    """

    event_id: Annotated[str, Field(min_length=1, max_length=100)]
    status: Literal["settled", "unpaid", "committed", "avoided"]


class CancellationFlow(Frozen):
    """Owner-entered dated money caused by a cancellation. Never generated or defaulted."""

    kind: Literal[
        "advance_refund", "customer_compensation", "supplier_cancellation_charge",
        "salvage_proceeds",
    ]
    date: Date
    amount: Positive | None = None
    bps_of_received: Annotated[int, Field(ge=1, le=10000)] | None = None
    certainty: Certainty
    ref: Annotated[str, Field(min_length=1, max_length=100)] | None = None

    @model_validator(mode="after")
    def one_measure(self):
        if (self.amount is None) == (self.bps_of_received is None):
            raise ValueError("a cancellation flow needs exactly one of amount or bps_of_received")
        if self.bps_of_received is not None and self.kind != "advance_refund":
            raise ValueError("only an advance refund may use bps_of_received")
        return self


class Cancellation(Frozen):
    """A cancelled order (EN-06). See docs/architecture/orderfit/EN-06-RESEARCH.md.

    ``order`` scope cancels the order under evaluation (what-if only); ``baseline`` scope
    cancels an accepted order whose events are already in the baseline.
    """

    id: Annotated[str, Field(min_length=1, max_length=100)]
    target_scope: Literal["order", "baseline"]
    cancellation_date: Date
    baseline_event_ids: list[Annotated[str, Field(min_length=1, max_length=100)]] | None = (
        Field(default=None, max_length=50)
    )
    kept_receipt_bps: Annotated[int, Field(ge=0, le=10000)]
    advance_outcome: Literal["retained", "refunded"]
    statuses: list[EventStatus] = Field(default_factory=list, max_length=200)
    flows: list[CancellationFlow] = Field(default_factory=list, max_length=20)
    # Baseline scope only: money of this order already inside the opening balance.
    received_before_as_of: Nonnegative = 0
    paid_before_as_of: Nonnegative = 0
    unrecovered_spend: Literal["open", "partly_written_off", "written_off"]
    written_off_amount: Positive | None = None
    reason: Literal["customer_cancelled", "business_cancelled", "mutual"] | None = None

    @model_validator(mode="after")
    def shape(self):
        order = self.target_scope == "order"
        if order == (self.baseline_event_ids is not None):
            raise ValueError("baseline_event_ids go with baseline scope only")
        if self.baseline_event_ids is not None and (
            not self.baseline_event_ids
            or len(set(self.baseline_event_ids)) != len(self.baseline_event_ids)
        ):
            raise ValueError("baseline_event_ids must be non-empty and distinct")
        if order and (self.received_before_as_of or self.paid_before_as_of):
            raise ValueError("an order under evaluation has no money before as_of")
        refunds = [f for f in self.flows if f.kind == "advance_refund"]
        if (self.advance_outcome == "refunded") != bool(refunds):
            raise ValueError("refund flows go with advance_outcome 'refunded' only")
        if any((f.bps_of_received is None) == order for f in refunds):
            raise ValueError("order-scope refunds use bps_of_received; baseline refunds an amount")
        if sum(f.bps_of_received or 0 for f in refunds) > 10000:
            raise ValueError("refunds exceed the amount received")
        if (self.unrecovered_spend == "partly_written_off") != (
            self.written_off_amount is not None
        ):
            raise ValueError("written_off_amount goes with partly_written_off only")
        ids = [s.event_id for s in self.statuses]
        if len(ids) != len(set(ids)):
            raise ValueError("an event status is repeated")
        return self


def _no_empty_dishonours(value):
    # An empty list means "no dishonour": normalise it to None so the input hash of an
    # input without dishonours stays exactly what engine-0.2.1 produced.
    return value or None


ScenarioDishonours = Annotated[list[Dishonour], Field(max_length=20)]
RecordedDishonours = Annotated[list[Dishonour], Field(max_length=50)]
ScenarioCancellations = Annotated[list[Cancellation], Field(max_length=20)]
RecordedCancellations = Annotated[list[Cancellation], Field(max_length=50)]


class Stress(Frozen):
    order_receipt_delay_days: Days = 0
    ar_delay_days: Days = 0
    cost_overrun_bps: Bps = 0
    deposit_follows_customer_delay: bool = True
    order_receipt_haircut_bps: Bps = 0
    # What-if dishonours applied in this scenario only.
    dishonours: Annotated[ScenarioDishonours | None, AfterValidator(_no_empty_dishonours)] = None
    # What-if cancellations applied in this scenario only (EN-06).
    cancellations: Annotated[
        ScenarioCancellations | None, AfterValidator(_no_empty_dishonours)
    ] = None


SENSITIVITY_PATHS = Literal[
    "order.deposit_discount_bps_per_10pct",
    "scenarios.downside.order_receipt_delay_days",
    "scenarios.downside.ar_delay_days",
    "scenarios.severe.cost_overrun_bps",
    "strategy_space.deposit_lead_days",
]


class Sensitivity(Frozen):
    path: SENSITIVITY_PATHS
    values: list[Annotated[int, Field(ge=0, le=10000)]] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def field_bounds(self):
        basis_points = {
            "order.deposit_discount_bps_per_10pct",
            "scenarios.severe.cost_overrun_bps",
        }
        if self.path not in basis_points and any(value > 365 for value in self.values):
            raise ValueError("sensitivity day value outside field bounds")
        return self


class Alternative(Frozen):
    label: str
    patch: dict[Literal["order.terms.anchor", "order.terms.days"], str | int]

    @model_validator(mode="after")
    def bounded(self):
        for path, value in self.patch.items():
            if path.endswith("anchor") and value not in {"order", "invoice", "delivery"}:
                raise ValueError("supported anchor required")
            if path.endswith("days") and (type(value) is not int or not 0 <= value <= 365):
                raise ValueError("calendar day bound")
        return self


class Uncertainty(Frozen):
    id: str
    alternatives: list[Alternative] = Field(min_length=2, max_length=10)


class Issue(Frozen):
    code: str
    message: str


class EngineInput(Frozen):
    as_of: Date
    currency: Literal["BDT", "USD", "EUR", "GBP"]
    exponent: Literal[2] = 2
    opening_balance: Money
    reserve: Nonnegative
    baseline_events: list[EventInput] = Field(max_length=2000)
    order: Order
    financing_offers: list[FinancingOffer] = Field(max_length=20)
    owner: Owner
    strategy_space: Space
    scenarios: dict[Literal["downside", "severe"], Stress]
    scan_days: Annotated[int, Field(ge=1, le=540)] = 90
    sensitivity: list[Sensitivity] = Field(default_factory=list, max_length=10)
    uncertain_inputs: list[Uncertainty] = Field(default_factory=list, max_length=20)
    review_issues: list[Issue] = Field(default_factory=list, max_length=100)
    max_work_units: Annotated[int, Field(ge=1, le=100_000_000)] = 100_000_000
    # Recorded (actual) dishonours: facts applied in every scenario and scan.
    known_dishonours: Annotated[
        RecordedDishonours | None, AfterValidator(_no_empty_dishonours)
    ] = None
    # Recorded (actual) cancellations of accepted orders: applied in every scenario (EN-06).
    known_cancellations: Annotated[
        RecordedCancellations | None, AfterValidator(_no_empty_dishonours)
    ] = None

    @model_validator(mode="after")
    def dimensions(self):
        if set(self.scenarios) != {"downside", "severe"}:
            raise ValueError("downside and severe required")
        if len(self.baseline_events) + len(self.order.costs) > 2000:
            raise ValueError("event limit")
        offers = {o.offer_id for o in self.financing_offers}
        if (
            len(offers) != len(self.financing_offers)
            or not set(self.strategy_space.offer_ids) <= offers
        ):
            raise ValueError("duplicate or unknown offer")
        for items in (
            self.owner.priorities,
            self.strategy_space.deposit_pcts,
            self.strategy_space.offer_ids,
            [e.days for e in self.strategy_space.extensions],
        ):
            if len(items) != len(set(items)):
                raise ValueError("duplicate dimension")
        if self.strategy_space.stages != [1]:
            raise ValueError("staged delivery unsupported")
        return self


@dataclass(frozen=True)
class CashEvent:
    id: str
    date: date
    amount: int
    direction: str
    kind: str
    certainty: str = "confirmed"
    scope: str = "baseline"

    def moved(self, days):
        return replace(self, date=self.date + timedelta(days=days))


@dataclass(frozen=True)
class Strategy:
    kind: str = "plan"
    deposit_pct: int = 0
    ext_days: int = 0
    ext_surcharge_bps: int = 0
    stages: int = 1
    defer_days: int = 0
    offer_id: str | None = None
    loan_minor: int = 0
    sized_for: str | None = None

    def __post_init__(self):
        for value, limit in (
            (self.deposit_pct, 100),
            (self.ext_days, 365),
            (self.ext_surcharge_bps, 10000),
            (self.loan_minor, 9_000_000_000_000_000),
        ):
            if type(value) is not int or not 0 <= value <= limit:
                raise ValueError("invalid strategy parameter")
        if self.kind not in {"plan", "decline"} or self.stages != 1 or self.defer_days != 0:
            raise ValueError("unsupported strategy kind, stages or deferral")
        if (self.offer_id is None) != (self.loan_minor == 0):
            raise ValueError("loan identity and amount required together")
        if self.kind == "decline" and (self.deposit_pct or self.ext_days or self.offer_id):
            raise ValueError("decline cannot carry financial levers")

    @property
    def id(self):
        if self.kind == "decline":
            return "decline"
        parts = []
        if self.deposit_pct:
            parts.append(f"dep{self.deposit_pct}")
        if self.ext_days:
            parts.append(
                f"ext{self.ext_days}"
                + (f"s{self.ext_surcharge_bps}" if self.ext_surcharge_bps else "")
            )
        if self.offer_id:
            parts.append(f"fin:{self.offer_id}@{self.loan_minor}")
        return "+".join(parts) or "accept_as_is"

    @property
    def dependencies(self):
        return tuple(
            name
            for active, name in [
                (self.deposit_pct, "customer"),
                (self.ext_days, "supplier"),
                (self.offer_id, "lender"),
            ]
            if active
        )

    @property
    def n_levers(self):
        return len(self.dependencies)


class SeriesPoint(Frozen):
    date: Date
    baseline_trough: int
    baseline_close: int
    candidate_trough: int
    candidate_close: int
    reserve: int
    effective_floor: int


class BreachInterval(Frozen):
    start: Date
    end: Date
    days: Annotated[int, Field(ge=1)]
    max_gap: Annotated[int, Field(ge=1)]


class DishonourEffect(Frozen):
    """Separately reported money of one dishonour in one scenario of one plan.

    The cash shortfall itself is in the scenario's existing series and metrics. These
    figures are never added to order profit (base profit semantics are unchanged).
    """

    dishonour_id: str
    source: Literal["recorded", "what_if"]
    target_scope: Literal["baseline", "order"] | None
    target_event_id: str | None
    mode: Literal["not_cleared", "reversed"]
    applicable: bool
    attributed_to: Literal["baseline", "order"]
    dishonoured_minor: Annotated[int, Field(ge=0)]
    recovered_minor: Annotated[int, Field(ge=0)]
    unrecovered_minor: Annotated[int, Field(ge=0)]
    outstanding_receivable_minor: Annotated[int, Field(ge=0)]
    irrecoverable_loss_minor: Annotated[int, Field(ge=0)]
    bank_charges_minor: Annotated[int, Field(ge=0)]


class CancellationEffect(Frozen):
    """Separately reported money of one cancellation in one scenario of one plan (EN-06).

    Projected profit is never changed. ``unrecovered_spend_minor`` is financial damage still
    open; ``confirmed_loss_minor`` is only what the owner has written off. A zero confirmed
    loss does not mean zero damage.
    """

    cancellation_id: str
    source: Literal["recorded", "what_if"]
    target_scope: Literal["order", "baseline"]
    applicable: bool
    attributed_to: Literal["baseline", "order"]
    receipts_removed_minor: Annotated[int, Field(ge=0)]
    receipts_kept_partial_minor: Annotated[int, Field(ge=0)]
    received_minor: Annotated[int, Field(ge=0)]
    refundable_received_minor: Annotated[int, Field(ge=0)]
    refunded_minor: Annotated[int, Field(ge=0)]
    retained_minor: Annotated[int, Field(ge=0)]
    refund_applicable: bool
    costs_paid_minor: Annotated[int, Field(ge=0)]
    costs_committed_minor: Annotated[int, Field(ge=0)]
    costs_avoided_minor: Annotated[int, Field(ge=0)]
    supplier_charges_minor: Annotated[int, Field(ge=0)]
    compensation_received_minor: Annotated[int, Field(ge=0)]
    salvage_proceeds_minor: Annotated[int, Field(ge=0)]
    cash_effect_minor: int
    net_order_cash_minor: int
    unrecovered_spend_minor: Annotated[int, Field(ge=0)]
    confirmed_loss_minor: Annotated[int, Field(ge=0)]
    still_unrecovered_minor: Annotated[int, Field(ge=0)]
    write_off_capped: bool


class ScenarioMetrics(Frozen):
    scenario: str
    lowest_balance: int
    headroom: int
    lowest_date: Date
    first_shortfall_date: Date | None
    order_caused_violation_days: int
    first_violation_date: Date | None
    max_funding_gap: int
    absolute_gap_vs_reserve: int
    feasible: bool
    final_balance: int
    financing_cost: int
    inherited_baseline_breaches: list[BreachInterval] = Field(default_factory=list)
    order_caused_breaches: list[BreachInterval] = Field(default_factory=list)
    dishonours: list[DishonourEffect] | None = None
    cancellations: list[CancellationEffect] | None = None


class Candidate(Frozen):
    strategy: Strategy
    net_profit: int
    profit_before_financing: int
    financing_cost: int
    concession: int
    surcharge: int
    revenue_net: int
    resilience: Annotated[int, Field(ge=0, le=3)]
    excluded_costs: list[str]
    scenarios: dict[ScenarioName, ScenarioMetrics]
    series: dict[ScenarioName, list[SeriesPoint]]
    hard_feasible: bool
    hard_failures: list[str]
    rank: int | None
    eligible_cost_keys: list[str]
    events: dict[ScenarioName, list[CashEvent]]
    tolerance: Tolerance


class Tolerance(Frozen):
    status: Literal["fails_on_time", "first_failure", "capped_scan"]
    observed_safe_days: Annotated[int, Field(ge=-1, le=540)]
    first_failure_days: Annotated[int, Field(ge=0, le=540)] | None
    scan_cap_days: Annotated[int, Field(ge=1, le=540)]


class Result(Frozen):
    calculator_version: str
    input_hash: str
    horizon_end: Date | None
    decision: Literal[
        "accept_as_is",
        "accept_with_changes",
        "decline_or_renegotiate",
        "needs_input",
        "unsupported_escalate",
        "blocked_data_conflict",
        "analysis_limit",
    ]
    recommended: str | None
    catalogue: list[Candidate]
    diagnostics: dict[str, JsonValue]
    work_units: int
    tolerance: Tolerance | None = None
