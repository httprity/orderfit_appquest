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


EventOrigin = Literal[
    "actual_transaction",
    "expected_receipt",
    "expected_payment",
    "order_commitment",
    "financing_disbursement",
    "financing_repayment",
]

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
    # engine-0.8.0 provenance, set by ``compose.with_business_baseline`` (or supplied by the
    # backend). ``origin``: what the event is. ``source_id``: the ledger record it comes from
    # (an obligation or a posted transaction). ``order_id``: the confirmed order it belongs to.
    # ``reverses_event_id``: this posted transaction reverses that baseline event (a returned
    # cheque already on the bank statement). Never inferred from amounts, dates or names.
    origin: EventOrigin | None = None
    source_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    order_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    reverses_event_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None




class LinkedPayment(Frozen):
    """Money already received or paid for an order, linked explicitly to one posted transaction
    (engine-0.8.0). ``amount_minor`` is the part of that transaction allocated here.

    Where the money is counted is decided by dates alone: posted before ``as_of`` it is in the
    opening balance; posted on or after ``as_of`` it is the baseline event whose ``source_id``
    is ``transaction_id`` (origin ``actual_transaction``). It is never counted again as a
    future receipt or payment of the order."""

    transaction_id: Annotated[str, Field(min_length=1, max_length=100)]
    amount_minor: Positive
    posted_date: Date


class Cost(Frozen):
    """One order cost. ``amount`` None means the amount is not known yet (missing): the order
    cannot get a final verdict until it is entered. ``0`` means the owner stated there is no
    such cost. A zero or missing cost produces no cash event (engine-0.6.0).

    engine-0.8.0: ``overrun_exposure`` says whether a cost-overrun stress can raise the amount
    (``variable``), cannot (``fixed``) or nobody knows (``unknown``, stressed conservatively);
    absent, the category default applies (see ``exposure.py``). ``paid`` lists money already
    paid towards this cost: profit uses the full amount, cash only the unpaid part."""

    id: str
    date: Date
    amount: Nonnegative | None
    kind: Literal[
        "supplier_payment",
        "labour",
        "freight",
        "subcontract",
        "existing_inventory",
        "production",
        "other",
        # A separately agreed fixed supplier charge (engine-0.7.0): never stressed by a
        # cost overrun (P-08).
        "supplier_charge",
    ]
    incremental: bool
    deferrable: bool
    ccy: Literal["BDT", "USD", "EUR", "GBP"] | None = None
    invoice_ref: str | None = None
    overrun_exposure: Literal["variable", "fixed", "unknown"] | None = None
    paid: Annotated[list[LinkedPayment], Field(min_length=1, max_length=50)] | None = None

    @model_validator(mode="after")
    def exposure_and_payments(self):
        if self.kind == "supplier_charge" and self.overrun_exposure in ("variable", "unknown"):
            raise ValueError(
                "a separately agreed supplier charge is fixed; it cannot be exposed to a cost "
                "overrun (P-08)"
            )
        if self.paid is not None:
            if self.amount is None:
                raise ValueError("a cost with payments needs its amount")
            if sum(p.amount_minor for p in self.paid) > self.amount:
                raise ValueError("payments towards a cost exceed its amount")
            ids = [p.transaction_id for p in self.paid]
            if len(ids) != len(set(ids)):
                raise ValueError("a transaction is linked to the same cost twice")
        return self


class Terms(Frozen):
    anchor: Literal["order", "invoice", "delivery", "unknown"] | None
    days: Days
    convention: Literal["calendar"] = "calendar"


class AdvanceTerm(Frozen):
    """The customer's advance in an explicit payment plan (engine-0.6.0).

    Exactly one of ``amount_minor`` (authoritative when given) or ``bps`` (a percentage with
    up to two decimals: 12.5% = 1250) is supplied. A percentage becomes an amount of the net
    order value with the single half-up rule. ``status`` "received" means the money is already
    in the opening balance: it counts towards the order value and profit but adds no cash event.
    """

    amount_minor: Nonnegative | None = None
    bps: Bps | None = None
    date: Date | None = None
    status: Literal["planned", "received"] = "planned"

    @model_validator(mode="after")
    def one_form(self):
        if (self.amount_minor is None) == (self.bps is None):
            raise ValueError("give the advance as either amount_minor or bps, not both")
        if (self.amount_minor or self.bps) and self.date is None:
            raise ValueError("a non-zero advance needs its date")
        if self.status == "received" and self.date is None:
            raise ValueError("a received advance needs the date it was received")
        return self


class RemainingTerm(Frozen):
    """When the rest of the order value is paid: an explicit date, or a number of calendar
    days after the order, invoice or delivery date (on delivery = delivery, 0 days)."""

    date: Date | None = None
    anchor: Literal["order", "invoice", "delivery"] | None = None
    days: Days | None = None

    @model_validator(mode="after")
    def one_form(self):
        relative = self.anchor is not None or self.days is not None
        if self.date is not None and relative:
            raise ValueError("give the remaining payment as a date or as anchor and days, not both")
        if self.date is None and (self.anchor is None or self.days is None):
            raise ValueError("the remaining payment needs a date, or an anchor and days")
        return self


class PaymentPlan(Frozen):
    """Explicit customer payment terms. ``discount_minor`` is an agreed discount only: the engine
    never derives a discount from the advance.

    engine-0.8.0: ``received`` lists customer money already received for this order, each linked
    to one posted transaction (full or partial settlement). The planned ``advance`` (if any) and
    the remaining payment are what is still to come:
    remaining = net value - received - planned advance, exactly. With ``received`` the advance
    must be ``planned``: the legacy ``status: received`` shorthand cannot be reconciled with a
    transaction and keeps its conditional warning."""

    advance: AdvanceTerm
    remaining: RemainingTerm
    discount_minor: Nonnegative = 0
    received: Annotated[list[LinkedPayment], Field(min_length=1, max_length=100)] | None = None

    @model_validator(mode="after")
    def linked_receipts(self):
        if self.received is None:
            return self
        if self.advance.status == "received":
            raise ValueError(
                "give money already received either as linked received payments or as a "
                "received advance, not both"
            )
        ids = [p.transaction_id for p in self.received]
        if len(ids) != len(set(ids)):
            raise ValueError("a transaction is linked to this order's receipts twice")
        return self


class Order(Frozen):
    revenue: Positive
    anchor_dates: dict[Literal["order", "invoice", "delivery"], Date | None]
    # Exactly one of the legacy ``terms`` (single receipt, advance from the strategy grid) or an
    # explicit ``payment_plan`` describes how the customer pays.
    terms: Terms | None = None
    costs: list[Cost] = Field(max_length=2000)
    deposit_discount_bps: Bps = 0
    deposit_discount_bps_per_10pct: Bps = 0
    payment_plan: PaymentPlan | None = None

    @model_validator(mode="after")
    def customer_terms(self):
        if (self.terms is None) == (self.payment_plan is None):
            raise ValueError("give either terms or payment_plan for the customer payments")
        plan = self.payment_plan
        if plan is None:
            return self
        if self.deposit_discount_bps or self.deposit_discount_bps_per_10pct:
            raise ValueError(
                "a payment plan takes only an agreed discount_minor; "
                "a discount derived from the advance is not supported"
            )
        net = self.revenue - plan.discount_minor
        if net <= 0:
            raise ValueError("the agreed discount must be smaller than the order value")
        received = sum(p.amount_minor for p in plan.received or [])
        if received > net:
            raise ValueError(
                "money received for the order exceeds its net value (overpayment); reconcile "
                "the excess before evaluating"
            )
        if plan.advance.amount_minor is not None and plan.advance.amount_minor > net - received:
            raise ValueError("the advance cannot exceed the net order value still to be paid")
        if plan.advance.bps is not None and received and plan.advance.bps:
            raise ValueError(
                "after a payment has been received the further advance is an exact amount_minor"
            )
        return self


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
    # engine-0.7.0: True only when the lender has confirmed the funds are available. Absent
    # means the offer is hypothetical: simulated, never eligible to accept.
    funding_confirmed: bool | None = None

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
    # engine-0.7.0: True when the supplier has agreed to this extension. Absent means it is a
    # proposal: a plan that uses it needs the supplier's agreement before it can be accepted.
    agreed: bool | None = None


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
            len(set(self.baseline_event_ids)) != len(self.baseline_event_ids)
        ):
            raise ValueError("baseline_event_ids must be distinct")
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
    # Where these assumptions come from (for example a business setting or a documented
    # default and its version). Reported with the results; never used in a calculation.
    source: Annotated[str, Field(min_length=1, max_length=200)] | None = None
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


class BaselineCoverage(Frozen):
    """What the owner has explicitly stated about the baseline cash records (P-06).

    ``complete_through``: every obligation and receipt up to this date is recorded. Zero events
    with this date is how a business confirms it genuinely has no future obligations.
    ``gap_acknowledged_through``: the owner accepts that the records may be incomplete up to this
    date. An acknowledgement never counts as confirmed coverage; it only lets a qualified verdict
    through. The date of the latest cash entry is never treated as either of these.
    """

    complete_through: Date | None = None
    gap_acknowledged_through: Date | None = None


class BusinessPolicy(Frozen):
    """Business rules that decide whether financially valid terms may be applied (engine-0.6.0).

    None means the rule is not configured (no limit); 0 is an explicit limit. Terms outside a
    policy are still simulated and reported, but are never eligible to apply.
    ``reserve_buffer_minor``: extra cash the business wants to keep above the reserve.
    """

    max_advance_bps: Bps | None = None
    reserve_buffer_minor: Nonnegative | None = None


class HypotheticalFinancing(Frozen):
    """Exploratory financing with explicitly supplied terms (engine-0.7.0). No loan is applied
    for, approved or assumed available; ``funding_status`` says whether funds are confirmed.

    Fee: ``fee_minor`` (exact) or ``fee_bps`` of the principal (half up), paid
    ``deducted_at_disbursement`` (net disbursement = principal - fee), ``paid_at_disbursement``
    or ``paid_at_repayment``. Interest: ``none``; ``flat_amount`` (``interest_minor``, paid at
    repayment); or ``simple_act_365`` (``interest_rate_bps`` a year on the principal for the
    calendar days from disbursement to repayment, rounded half up once).
    """

    id: Annotated[str, Field(min_length=1, max_length=64)] = "hypothetical_financing"
    principal_minor: Positive
    disbursement_date: Date
    repayment_date: Date
    fee_minor: Nonnegative | None = None
    fee_bps: Bps | None = None
    fee_timing: Literal["deducted_at_disbursement", "paid_at_disbursement", "paid_at_repayment"]
    interest_basis: Literal["none", "flat_amount", "simple_act_365"]
    interest_minor: Nonnegative | None = None
    interest_rate_bps: Bps | None = None
    funding_status: Literal["hypothetical", "confirmed"] = "hypothetical"

    @model_validator(mode="after")
    def explicit_terms(self):
        if (self.fee_minor is None) == (self.fee_bps is None):
            raise ValueError("give the fee as either fee_minor or fee_bps (0 for no fee)")
        if self.repayment_date <= self.disbursement_date:
            raise ValueError("repayment must be after disbursement")
        if (self.interest_basis == "flat_amount") != (self.interest_minor is not None):
            raise ValueError("interest_minor is given exactly when the basis is flat_amount")
        if (self.interest_basis == "simple_act_365") != (self.interest_rate_bps is not None):
            raise ValueError("interest_rate_bps is given exactly when the basis is simple_act_365")
        return self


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
    # Owner statements about how complete the baseline records are (P-06). Absent means nothing
    # has been confirmed or acknowledged, so no verdict can be final.
    baseline_coverage: BaselineCoverage | None = None
    # Business policy rules (engine-0.6.0). Absent means no policy is configured.
    policy: BusinessPolicy | None = None
    # Exploratory financing with explicit terms, part of every plan with the order
    # (engine-0.7.0). Not combined with the financing-offer search.
    hypothetical_financing: HypotheticalFinancing | None = None
    # engine-0.8.0: the id of the order under evaluation. When given, no baseline event may
    # belong to it (``order_id``): its commitments are counted once, as the order's own events.
    order_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    # engine-0.8.0: opaque revision identifiers supplied by the backend (for example the ledger,
    # order and policy revisions the input was built from). Part of the input hash, so a change
    # to any of them makes an earlier result stale. Never used in a calculation.
    source_revisions: (
        Annotated[
            dict[
                Annotated[str, Field(min_length=1, max_length=40)],
                Annotated[str, Field(min_length=1, max_length=128)],
            ],
            Field(max_length=12),
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def dimensions(self):
        if self.order.payment_plan is not None and (
            self.uncertain_inputs
            or any(s.path == "order.deposit_discount_bps_per_10pct" for s in self.sensitivity)
        ):
            raise ValueError(
                "uncertain terms and the advance-discount sensitivity apply to legacy terms only"
            )
        if set(self.scenarios) != {"downside", "severe"}:
            raise ValueError("downside and severe required")
        if self.hypothetical_financing is not None and self.strategy_space.offer_ids:
            raise ValueError("hypothetical financing is not combined with the offer search")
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


class ScenarioView(Frozen):
    """One scenario of one plan, with the stress assumptions that produced it.

    ``order_feasible``: the order neither causes nor deepens a reserve shortfall (the engine's
    baseline-relative rule). ``reserve_protected``: cash never falls below the reserve on any
    day (absolute; zero headroom counts as protected). ``pre_existing_shortfall``: the business
    is below the reserve without the order.
    """

    scenario: ScenarioName
    label: Literal["Normal", "Downside", "Severe"]
    stress: dict[str, int | bool]
    stress_source: str | None
    order_feasible: bool
    reserve_protected: bool
    pre_existing_shortfall: bool
    lowest_balance_minor: int
    lowest_date: Date
    headroom_minor: int
    buffer_minor: int | None
    headroom_above_buffer_minor: int | None
    first_shortfall_date: Date | None
    first_order_caused_shortfall_date: Date | None
    order_caused_shortfall_days: Annotated[int, Field(ge=0)]
    max_funding_gap_minor: Annotated[int, Field(ge=0)]
    absolute_gap_minor: Annotated[int, Field(ge=0)]
    final_balance_minor: int


class PolicyViolation(Frozen):
    rule: Literal[
        "MAX_ADVANCE",
        "RESERVE_BUFFER",
        "MIN_ORDER_PROFIT",
        "MAX_FINANCING_COST",
        "MAX_SUPPLIER_EXTENSION",
    ]
    message: str
    limit: int
    actual: int
    unit: Literal["minor", "days"]


class PlanCashEvent(Frozen):
    """One dated cash movement of a plan as offered (normal scenario). ``provenance``:
    ``order_plan`` for the order's own receipts and costs, ``financing`` for a draw, fee,
    interest or repayment. Money already received or paid is never in this schedule."""

    id: str
    date: Date
    amount_minor: Annotated[int, Field(gt=0)]
    direction: Literal["in", "out"]
    kind: str
    certainty: str
    provenance: Literal["order_plan", "financing"]
    # engine-0.7.0: what the event comes from (cost id, "payment_plan.advance",
    # "payment_plan.remaining", an offer id or the hypothetical financing id) and the basis of
    # its date and amount.
    source_id: str
    basis: Literal["saved_terms", "plan_change", "financing_terms", "hypothetical_financing"]


class PlanCost(Frozen):
    id: str
    kind: str
    status: Literal["known", "zero", "missing"]
    amount_minor: int | None
    date: Date
    incremental: bool
    # engine-0.7.0: the saved cost this line comes from (an installment or a supplier charge
    # added by the plan has its own id), and its saved date.
    source_id: str
    saved_date: Date | None


class PlanTerms(Frozen):
    """The payment terms of one plan, resolved to exact amounts and dates."""

    order_value_minor: int
    discount_minor: int
    net_value_minor: int
    advance_minor: int
    advance_bps: int | None
    advance_date: Date | None
    advance_status: Literal["planned", "received", "none"]
    remaining_minor: int
    remaining_date: Date | None
    supplier_extension_days: int
    supplier_surcharge_bps: int
    financing_offer_id: str | None
    financing_minor: int
    costs: list[PlanCost]
    # engine-0.7.0 financing detail (zero / None without financing).
    financing_kind: Literal["none", "offer", "hypothetical"]
    funding_status: Literal["none", "hypothetical", "confirmed"]
    disbursement_date: Date | None
    net_disbursement_minor: int
    financing_fee_minor: int
    financing_interest_minor: int
    total_repayment_minor: int
    repayment_date: Date | None


class PlanAssessment(Frozen):
    plan_id: str
    terms: PlanTerms
    target_scenario: ScenarioName
    financial_risk: Literal["safe", "existing_shortfall", "unsafe"]
    resilience: Annotated[int, Field(ge=0, le=3)]
    scenarios: list[ScenarioView]
    net_profit_minor: int
    profit_before_financing_minor: int
    financing_cost_minor: int
    concession_minor: int
    surcharge_minor: int
    revenue_net_minor: int
    policy_compliant: bool
    policy_violations: list[PolicyViolation]
    financially_eligible: bool
    eligibility_reasons: list[str]
    cash_schedule: list[PlanCashEvent]
    # engine-0.7.0. ``requires``: agreements the plan needs beyond the saved terms.
    # ``acceptance_blockers``: unconfirmed funding or unagreed supplier terms. A plan is
    # ``eligible_to_accept`` only when it is financially eligible and has no blocker; user
    # authorisation and the current revision remain the backend's checks.
    requires: list[Literal["CUSTOMER_TERMS_CHANGE", "SUPPLIER_AGREEMENT", "FUNDING_CONFIRMATION"]]
    acceptance_blockers: list[Literal["SUPPLIER_AGREEMENT_NOT_CONFIRMED", "FUNDING_NOT_CONFIRMED"]]
    eligible_to_accept: bool


class AdvanceOption(Frozen):
    """One exact advance: the amount is authoritative. ``display_bps`` is the percentage shown
    to people, rounded up so that the percentage applied with the half-up rule is never less
    than the amount (``display_bps_amount_minor``)."""

    amount_minor: int
    display_bps: int
    display_bps_amount_minor: int
    date: Date | None
    remaining_minor: int
    remaining_date: Date | None
    plan: PlanAssessment


class MinimumAdvance(Frozen):
    """The smallest customer advance that makes the plan feasible up to the target scenario,
    every other saved term and date unchanged (engine-0.7.0).

    ``status``:
    - ``feasible_within_policy``: ``policy_minimum`` is within every configured policy.
    - ``feasible_outside_policy``: ``financial_minimum`` exists but no advance within policy
      works (``policy_blockers`` says which rule).
    - ``proven_infeasible``: monotonicity holds and even a 100 % advance fails: no advance
      alone can fix this plan.
    - ``not_found_in_search_space``: monotonicity is not established and no evaluated amount
      works; infeasibility is not proven.
    - ``not_applicable``: the advance cannot be changed here (``reason``).
    - ``review``: the inputs do not allow an evaluation (``reason``).

    ``proven_minimum``: True only with established monotonicity and the amount one minor unit
    below verified to fail. ``minimum_is_lower_bound``: a missing cost would only raise it.
    """

    status: Literal[
        "feasible_within_policy",
        "feasible_outside_policy",
        "proven_infeasible",
        "not_found_in_search_space",
        "not_applicable",
        "review",
    ]
    reason: str | None
    method: Literal["monotone_bisection", "bounded_scan", "none"]
    monotonic: bool
    monotonicity_notes: list[str]
    proven_minimum: bool
    # engine-0.8.0: what ``financial_minimum`` is. ``exact_minimum``: proven smallest amount
    # (monotone, one minor unit below verified to fail). ``smallest_found_in_scan``: smallest
    # feasible amount among the scanned amounts only. ``none``: no feasible amount found.
    result_kind: Literal["exact_minimum", "smallest_found_in_scan", "none"] = "none"
    # engine-0.8.0: customer money already received (linked payments); the advance solved for is
    # in [0, net_value_minor - received_minor].
    received_minor: int = 0
    target_scenario: ScenarioName
    net_value_minor: int
    advance_date: Date | None
    advance_date_source: Literal["requested", "saved_plan", "strategy_space_lead_days"] | None
    policy_limit_minor: int | None
    policy_blockers: list[str]
    financial_minimum: AdvanceOption | None
    policy_minimum: AdvanceOption | None
    one_unit_below_feasible: bool | None
    policy_one_unit_below_ok: bool | None
    evaluations: int
    amounts_evaluated: list[int]
    data_completeness: Literal["complete", "incomplete"]
    missing_inputs: list[str]
    minimum_is_lower_bound: bool


class SearchSpace(Frozen):
    """The finite set of alternatives the search evaluated. "None found" is proven only for
    this set, never for every possible payment term."""

    advance_pcts: list[int]
    supplier_extension_days: list[int]
    offer_ids: list[str]
    plans_evaluated: int


class Assessment(Frozen):
    """Separated status outputs (engine-0.6.0). Financial eligibility only: user authorisation,
    the current financial revision and permission enforcement belong to the backend."""

    product_state: Literal["Safe", "Adjust", "Review", "Unsafe"]
    state_reason: Literal[
        "current_plan_safe",
        "feasible_alternative_in_policy",
        "missing_input",
        "coverage_withheld",
        "unresolved_input",
        "data_conflict",
        "unsupported",
        "analysis_limit",
        "financially_unsafe_no_alternative",
        "policy_prohibited_no_alternative",
        "solution_outside_policy",
        "alternative_below_target",
    ]
    qualified: bool
    conditions: list[str]
    evaluation_status: Literal[
        "verdict", "withheld", "needs_input", "blocked_data_conflict", "unsupported",
        "analysis_limit",
    ]
    data_completeness: Literal["complete", "incomplete"]
    missing_inputs: list[str]
    coverage_status: str | None
    # below_target: feasible in the Normal scenario but not in every scenario up to the target.
    current_plan_issue: (
        Literal["none", "financially_unsafe", "below_target", "policy_prohibited"] | None
    )
    alternatives_status: Literal[
        "not_needed",
        "in_policy_found",
        "outside_policy_only",
        "below_target_only",
        "none_found",
        "not_searched",
    ]
    known_shortfall: bool
    shortfall_is_lower_bound: bool
    eligible_to_apply: bool
    eligibility_reasons: list[str]
    current_plan: PlanAssessment | None
    alternative: PlanAssessment | None
    # Financially feasible up to the target scenario but outside a policy.
    outside_policy_plan_ids: list[str]
    # Within policy and feasible in the Normal scenario, but not up to the target scenario.
    below_target_plan_ids: list[str]
    search_space: SearchSpace | None
    # engine-0.7.0: where ``alternative`` comes from, and the exact minimum advance for the
    # current plan (computed when the current plan is not Safe).
    # engine-0.8.0: ``advance_scan``: the smallest advance found by a bounded scan where
    # monotonicity is not established; it is not proven minimal.
    alternative_source: (
        Literal["exact_minimum_advance", "advance_scan", "search_space"] | None
    ) = None
    minimum_advance: MinimumAdvance | None = None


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
    assessment: Assessment | None = None
