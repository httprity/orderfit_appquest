"""Business cash ledger, settlement and the business-wide baseline (engine-0.8.0).

The ledger is the backend's validated financial record of one business, given to the engine as
data. ``reconcile`` turns it into baseline cash events with stable identities and provenance,
the cash on hand at the start of the forecast and every obligation's outstanding balance. It
never writes anything and never guesses a relationship: settlements, reversals and order
membership are only what the backend linked explicitly by id.

Opening cash
------------
``opening.amount_minor`` is the reconciled closing balance of ``opening.balance_date``: every
actual transaction posted on or before that date is already in it. The forecast starts at the
beginning of ``as_of`` (after ``balance_date``). A transaction is placed by its posting date
alone, so it is counted exactly once:

- posted on or before ``balance_date``: inside the opening balance (no event);
- posted after ``balance_date`` and before ``as_of``: brought forward into the cash on hand;
- posted on or after ``as_of``: a confirmed baseline event on its posting date.

A "received" status is never a reason to exclude money; the posting date and the explicit
settlement link are.

Settlement
----------
A settlement allocates part of one posted transaction to one obligation. Many payments may
settle one obligation and one payment may settle several obligations, each by an explicit
settlement record. outstanding = amount - effective settlements; a settlement stops being
effective when its transaction is reversed (a returned cheque). Settled obligations produce no
future event; a partly settled one produces its outstanding balance only. Settlements above the
obligation amount are an overpayment: reported, never discarded and never moved to another
obligation. A payment's unallocated part stays where it is (real cash already counted).

Order membership
----------------
Obligations of a confirmed (or completed, or cancelled) order are accepted commitments of the
baseline. Obligations of a draft order are excluded by default. A cancelled order's obligations
keep their own status (open ones are still owed, for example a supplier charge); EN-06
cancellation inputs describe what the cancellation changes.

Overdue obligations (dated before ``as_of`` with an outstanding balance) are never given an
invented date. An overdue payment without a new ``expected_date`` is assumed due at the start of
the forecast (conservative); an overdue receipt without one is left out of the forecast
(conservative) and reported. Both carry a warning.
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from orderfit_mobile.engine.models import (
    BaselineCoverage,
    Date,
    EventInput,
    EventOrigin,
    Frozen,
    Money,
    Positive,
)

Id = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[^:#]+$")]
ObligationKind = Literal[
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
TransactionKind = Literal[
    "customer_receipt",
    "supplier_payment",
    "payroll",
    "rent",
    "tax",
    "loan_disbursement",
    "loan_repayment",
    "loan_fee",
    "loan_interest",
    "refund",
    "cheque_return",
    "bank_charge",
    "other",
]
TRANSACTION_EVENT_KIND = {
    "customer_receipt": "ar_collection",
    "supplier_payment": "ap_payment",
    "payroll": "payroll",
    "rent": "rent",
    "tax": "tax",
    "loan_disbursement": "loan_draw",
    "loan_repayment": "loan_repayment",
    "loan_fee": "loan_fee",
    "loan_interest": "loan_interest",
}
FINANCING_KINDS = {"loan_installment", "loan_repayment", "loan_fee", "loan_interest"}
COMMITTED_ORDER = {"confirmed", "completed", "cancelled"}


class OpeningCash(Frozen):
    amount_minor: Money
    balance_date: Date


class ActualTransaction(Frozen):
    """Money that has actually moved, from the bank statement or cash book."""

    id: Id
    posted_date: Date
    amount_minor: Positive
    direction: Literal["in", "out"]
    kind: TransactionKind
    order_id: Id | None = None
    # This transaction reverses that one in full (for example a returned cheque).
    reverses_transaction_id: Id | None = None


class Obligation(Frozen):
    """Money owed to or by the business: a receivable, payable, payroll, rent, tax, loan
    installment or an accepted order's planned receipt or cost. ``amount_minor`` is the full
    original amount; what is still outstanding comes from the settlements."""

    id: Id
    direction: Literal["in", "out"]
    kind: ObligationKind
    amount_minor: Positive
    due_date: Date
    expected_date: Date | None = None
    certainty: Literal["confirmed", "expected", "assumed"]
    order_id: Id | None = None
    status: Literal["open", "cancelled", "written_off"] = "open"
    invoice_ref: Annotated[str, Field(max_length=100)] | None = None


class Settlement(Frozen):
    id: Id
    transaction_id: Id
    obligation_id: Id
    amount_minor: Positive


class OrderRecord(Frozen):
    id: Id
    status: Literal["draft", "confirmed", "completed", "cancelled"]
    plan_revision: Annotated[str, Field(min_length=1, max_length=128)] | None = None


class BusinessLedger(Frozen):
    currency: Literal["BDT", "USD", "EUR", "GBP"]
    as_of: Date
    opening: OpeningCash
    transactions: list[ActualTransaction] = Field(default_factory=list, max_length=20000)
    obligations: list[Obligation] = Field(default_factory=list, max_length=2000)
    settlements: list[Settlement] = Field(default_factory=list, max_length=40000)
    orders: list[OrderRecord] = Field(default_factory=list, max_length=2000)
    baseline_coverage: BaselineCoverage | None = None
    revision: Annotated[str, Field(min_length=1, max_length=128)] | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.as_of <= self.opening.balance_date:
            raise ValueError("the forecast starts after the opening balance date")
        return self


class LedgerIssue(Frozen):
    code: str
    severity: Literal["block", "warning", "info"]
    message: str
    ids: list[str] = []


class ObligationPosition(Frozen):
    obligation_id: str
    order_id: str | None
    direction: Literal["in", "out"]
    kind: str
    amount_minor: int
    settled_minor: int
    reversed_minor: int
    outstanding_minor: int
    overpaid_minor: int
    status: Literal[
        "open", "partly_settled", "settled", "overpaid", "cancelled", "written_off"
    ]
    forecast: Literal[
        "included",
        "included_overdue_due_now",
        "settled",
        "excluded_overdue_receipt",
        "excluded_cancelled",
        "excluded_written_off",
        "excluded_draft_order",
    ]
    due_date: Date
    forecast_date: Date | None
    overdue: bool
    event_id: str | None
    settlement_ids: list[str]


class TransactionPosition(Frozen):
    transaction_id: str
    posted_date: Date
    direction: Literal["in", "out"]
    amount_minor: int
    placement: Literal["opening_balance", "brought_forward", "forecast_event"]
    allocated_minor: int
    unapplied_minor: int
    reversed_by: str | None
    event_id: str | None


class Reconciliation(Frozen):
    ledger_hash: str
    as_of: Date
    balance_date: Date
    opening_balance_minor: int
    brought_forward_minor: int
    cash_on_hand_minor: int
    obligations: list[ObligationPosition]
    transactions: list[TransactionPosition]
    baseline_events: list[EventInput]
    outstanding_receivables_minor: int
    outstanding_payables_minor: int
    overdue_receivables_minor: int
    overdue_payables_minor: int
    excluded_overdue_receivables_minor: int
    overpaid_minor: int
    unapplied_receipts_minor: int
    unapplied_payments_minor: int
    issues: list[LedgerIssue]
    blocked: bool


def ledger_hash(ledger: BusinessLedger) -> str:
    payload = ledger.model_dump(mode="json", exclude_none=True)
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _duplicates(values) -> list[str]:
    seen, dup = set(), []
    for v in values:
        if v in seen and v not in dup:
            dup.append(v)
        seen.add(v)
    return dup


def obligation_origin(ob: Obligation, orders: dict[str, OrderRecord]) -> EventOrigin:
    order = orders.get(ob.order_id) if ob.order_id is not None else None
    if order is not None and order.status in COMMITTED_ORDER:
        return "order_commitment"
    if ob.direction == "out" and ob.kind in FINANCING_KINDS:
        return "financing_repayment"
    if ob.direction == "in" and ob.kind == "loan_draw":
        return "financing_disbursement"
    return "expected_receipt" if ob.direction == "in" else "expected_payment"


def reconcile(ledger: BusinessLedger) -> Reconciliation:
    """Deterministic reconciliation; every conflict is an issue, nothing raises."""
    issues: list[LedgerIssue] = []

    def issue(code, severity, message, ids=()):
        issues.append(LedgerIssue(code=code, severity=severity, message=message, ids=list(ids)))

    as_of, balance_date = ledger.as_of, ledger.opening.balance_date
    txns = {t.id: t for t in ledger.transactions}
    obls = {o.id: o for o in ledger.obligations}
    orders = {o.id: o for o in ledger.orders}
    for code, values in (
        ("E-DUPLICATE-TRANSACTION", [t.id for t in ledger.transactions]),
        ("E-DUPLICATE-OBLIGATION", [o.id for o in ledger.obligations]),
        ("E-DUPLICATE-SETTLEMENT", [s.id for s in ledger.settlements]),
        ("E-DUPLICATE-ORDER", [o.id for o in ledger.orders]),
    ):
        dup = _duplicates(values)
        if dup:
            issue(code, "block", f"Repeated identifier: {', '.join(dup[:5])}.", dup)
    pairs = _duplicates((s.transaction_id, s.obligation_id) for s in ledger.settlements)
    if pairs:
        issue(
            "E-DUPLICATE-SETTLEMENT",
            "block",
            "The same transaction is allocated to the same obligation more than once: "
            + ", ".join(f"{t}->{o}" for t, o in pairs[:5]),
            [f"{t}->{o}" for t, o in pairs],
        )
    for record in list(ledger.transactions) + list(ledger.obligations):
        if record.order_id is not None and record.order_id not in orders:
            issue("E-UNKNOWN-ORDER", "block", f"{record.id} names unknown order {record.order_id}.",
                  [record.id])

    # Reversals: full, opposite direction, on or after the original, at most once.
    reversed_by: dict[str, str] = {}
    for t in ledger.transactions:
        target = t.reverses_transaction_id
        if target is None:
            continue
        original = txns.get(target)
        if original is None:
            issue("E-UNKNOWN-LINK", "block", f"Transaction {t.id} reverses unknown {target}.",
                  [t.id])
            continue
        if original.reverses_transaction_id is not None:
            issue("E-CONFLICTING-LINK", "block", f"{t.id} reverses a reversal ({target}).", [t.id])
            continue
        if original.direction == t.direction or t.posted_date < original.posted_date:
            issue("E-CONFLICTING-LINK", "block",
                  f"{t.id} must go the other way from {target}, on or after it.", [t.id])
            continue
        if t.amount_minor != original.amount_minor:
            issue("E-PARTIAL-REVERSAL", "block",
                  f"{t.id} reverses only part of {target}; a partial reversal is not supported. "
                  "Record the reversal in full and the money received again as a new "
                  "transaction.", [t.id])
            continue
        if target in reversed_by:
            issue("E-DUPLICATE-REVERSAL", "block",
                  f"{target} is reversed by both {reversed_by[target]} and {t.id}.", [t.id])
            continue
        reversed_by[target] = t.id

    # Settlements.
    allocated: dict[str, int] = {}
    effective: dict[str, int] = {}
    undone: dict[str, int] = {}
    by_obligation: dict[str, list[str]] = {}
    for s in ledger.settlements:
        t, ob = txns.get(s.transaction_id), obls.get(s.obligation_id)
        if t is None or ob is None:
            issue("E-UNKNOWN-LINK", "block",
                  f"Settlement {s.id} links unknown "
                  f"{'transaction ' + s.transaction_id if t is None else 'obligation ' + s.obligation_id}.",
                  [s.id])
            continue
        if t.direction != ob.direction or t.reverses_transaction_id is not None:
            issue("E-CONFLICTING-LINK", "block",
                  f"Settlement {s.id}: transaction {t.id} cannot settle obligation {ob.id} "
                  "(different direction, or the transaction is a reversal).", [s.id])
            continue
        if t.order_id is not None and ob.order_id is not None and t.order_id != ob.order_id:
            issue("E-CONFLICTING-LINK", "block",
                  f"Settlement {s.id}: transaction {t.id} belongs to order {t.order_id} and "
                  f"obligation {ob.id} to order {ob.order_id}.", [s.id])
            continue
        allocated[t.id] = allocated.get(t.id, 0) + s.amount_minor
        by_obligation.setdefault(ob.id, []).append(s.id)
        if t.id in reversed_by:
            undone[ob.id] = undone.get(ob.id, 0) + s.amount_minor
        else:
            effective[ob.id] = effective.get(ob.id, 0) + s.amount_minor
    for tid, total in sorted(allocated.items()):
        if total > txns[tid].amount_minor:
            issue("E-OVERALLOCATED-TRANSACTION", "block",
                  f"Settlements of transaction {tid} ({total}) exceed its amount "
                  f"({txns[tid].amount_minor}).", [tid])

    # Transactions: placement by posting date only.
    brought_forward = 0
    events: list[EventInput] = []
    tx_positions = []
    unapplied_in = unapplied_out = 0
    for t in sorted(ledger.transactions, key=lambda x: (x.posted_date, x.id)):
        if t.posted_date <= balance_date:
            placement, event_id = "opening_balance", None
        elif t.posted_date < as_of:
            placement, event_id = "brought_forward", None
            brought_forward += t.amount_minor if t.direction == "in" else -t.amount_minor
        else:
            placement, event_id = "forecast_event", f"txn:{t.id}"
            original = txns.get(t.reverses_transaction_id or "")
            events.append(
                EventInput(
                    id=event_id,
                    date=t.posted_date,
                    amount=t.amount_minor,
                    direction=t.direction,
                    kind=TRANSACTION_EVENT_KIND.get(t.kind, "other"),
                    certainty="confirmed",
                    origin="actual_transaction",
                    source_id=t.id,
                    order_id=t.order_id,
                    reverses_event_id=(
                        f"txn:{original.id}"
                        if original is not None and original.posted_date >= as_of
                        else None
                    ),
                )
            )
        share = allocated.get(t.id, 0)
        unapplied = 0
        if t.reverses_transaction_id is None and t.id not in reversed_by:
            unapplied = max(0, t.amount_minor - share)
            if t.direction == "in":
                unapplied_in += unapplied
            else:
                unapplied_out += unapplied
        tx_positions.append(
            TransactionPosition(
                transaction_id=t.id,
                posted_date=t.posted_date,
                direction=t.direction,
                amount_minor=t.amount_minor,
                placement=placement,
                allocated_minor=share,
                unapplied_minor=unapplied,
                reversed_by=reversed_by.get(t.id),
                event_id=event_id,
            )
        )

    # Obligations: outstanding balance, forecast date and inclusion.
    positions = []
    totals = dict.fromkeys(
        ("recv", "pay", "overdue_recv", "overdue_pay", "excluded_recv", "overpaid"), 0
    )
    for ob in sorted(ledger.obligations, key=lambda x: x.id):
        settled = effective.get(ob.id, 0)
        outstanding = max(0, ob.amount_minor - settled)
        overpaid = max(0, settled - ob.amount_minor)
        if overpaid:
            totals["overpaid"] += overpaid
            issue("W-OVERPAYMENT", "warning",
                  f"Obligation {ob.id} is settled by {settled}, {overpaid} more than its "
                  f"{ob.amount_minor}. The excess is real cash already counted; it is not "
                  "applied to any other obligation. Reconcile it (refund or allocate it "
                  "explicitly).", [ob.id])
        order = orders.get(ob.order_id) if ob.order_id else None
        when = ob.expected_date or ob.due_date
        overdue = outstanding > 0 and when < as_of
        forecast_date = None
        event_id = None
        if ob.status == "cancelled":
            forecast = "excluded_cancelled"
        elif ob.status == "written_off":
            forecast = "excluded_written_off"
        elif order is not None and order.status == "draft":
            forecast = "excluded_draft_order"
        elif outstanding == 0:
            forecast = "settled"
        elif overdue and ob.direction == "in":
            forecast = "excluded_overdue_receipt"
            totals["excluded_recv"] += outstanding
            issue("W-OVERDUE-RECEIPT-UNDATED", "warning",
                  f"Receipt {ob.id} ({outstanding}) was due {when.isoformat()} and is not "
                  "received. It is left out of the forecast until a new expected date is "
                  "entered.", [ob.id])
        elif overdue:
            forecast = "included_overdue_due_now"
            forecast_date = as_of
            issue("W-OVERDUE-PAYMENT-DUE-NOW", "warning",
                  f"Payment {ob.id} ({outstanding}) was due {when.isoformat()} and is not paid. "
                  "It is assumed due at the start of the forecast until a new expected date is "
                  "entered.", [ob.id])
        else:
            forecast = "included"
            forecast_date = when
        counted = forecast not in (
            "excluded_cancelled", "excluded_written_off", "excluded_draft_order"
        )
        if counted and outstanding:
            key = "recv" if ob.direction == "in" else "pay"
            totals[key] += outstanding
            if overdue:
                totals["overdue_" + key] += outstanding
        if forecast_date is not None:
            event_id = f"obl:{ob.id}"
            events.append(
                EventInput(
                    id=event_id,
                    date=forecast_date,
                    amount=outstanding,
                    direction=ob.direction,
                    kind=ob.kind,
                    certainty=ob.certainty,
                    invoice_ref=ob.invoice_ref,
                    origin=obligation_origin(ob, orders),
                    source_id=ob.id,
                    order_id=ob.order_id,
                )
            )
        if ob.status in ("cancelled", "written_off"):
            status = ob.status
        elif overpaid:
            status = "overpaid"
        elif outstanding == 0:
            status = "settled"
        elif settled:
            status = "partly_settled"
        else:
            status = "open"
        positions.append(
            ObligationPosition(
                obligation_id=ob.id,
                order_id=ob.order_id,
                direction=ob.direction,
                kind=ob.kind,
                amount_minor=ob.amount_minor,
                settled_minor=settled,
                reversed_minor=undone.get(ob.id, 0),
                outstanding_minor=outstanding,
                overpaid_minor=overpaid,
                status=status,
                forecast=forecast,
                due_date=ob.due_date,
                forecast_date=forecast_date,
                overdue=overdue,
                event_id=event_id,
                settlement_ids=sorted(by_obligation.get(ob.id, [])),
            )
        )
        if order is not None and order.status == "cancelled" and forecast == "included":
            issue("W-CANCELLED-ORDER-OPEN-OBLIGATION", "info",
                  f"Order {order.id} is cancelled but obligation {ob.id} is still open and "
                  "counted.", [ob.id])
    if len(events) > 2000:
        issue("E-LEDGER-EVENT-LIMIT", "block", "More than 2000 baseline events.", [])
    events.sort(key=lambda e: (e.date, e.id))
    return Reconciliation(
        ledger_hash=ledger_hash(ledger),
        as_of=as_of,
        balance_date=balance_date,
        opening_balance_minor=ledger.opening.amount_minor,
        brought_forward_minor=brought_forward,
        cash_on_hand_minor=ledger.opening.amount_minor + brought_forward,
        obligations=positions,
        transactions=tx_positions,
        baseline_events=events,
        outstanding_receivables_minor=totals["recv"],
        outstanding_payables_minor=totals["pay"],
        overdue_receivables_minor=totals["overdue_recv"],
        overdue_payables_minor=totals["overdue_pay"],
        excluded_overdue_receivables_minor=totals["excluded_recv"],
        overpaid_minor=totals["overpaid"],
        unapplied_receipts_minor=unapplied_in,
        unapplied_payments_minor=unapplied_out,
        issues=issues,
        blocked=any(i.severity == "block" for i in issues),
    )


def order_settlements(ledger: BusinessLedger, order_id: str) -> dict:
    """Effective money received and paid for one order, per obligation and per transaction:
    {"received": {txn: amount}, "paid": {obligation: {txn: amount}}, "posted": {txn: date},
    "unallocated": [txn ids of the order with an unallocated part]}."""
    txns = {t.id: t for t in ledger.transactions}
    reversed_ids = {t.reverses_transaction_id for t in ledger.transactions}
    obls = {o.id: o for o in ledger.obligations}
    received: dict[str, int] = {}
    paid: dict[str, dict[str, int]] = {}
    received_by: dict[str, dict[str, int]] = {}
    used: dict[str, int] = {}
    for s in ledger.settlements:
        t, ob = txns.get(s.transaction_id), obls.get(s.obligation_id)
        if t is None or ob is None:
            continue
        used[t.id] = used.get(t.id, 0) + s.amount_minor
        if ob.order_id != order_id or t.id in reversed_ids:
            continue
        if ob.direction == "in":
            received[t.id] = received.get(t.id, 0) + s.amount_minor
            received_by.setdefault(ob.id, {})[t.id] = s.amount_minor
        else:
            paid.setdefault(ob.id, {})[t.id] = paid.get(ob.id, {}).get(t.id, 0) + s.amount_minor
    unallocated = sorted(
        t.id
        for t in ledger.transactions
        if t.order_id == order_id
        and t.reverses_transaction_id is None
        and t.id not in reversed_ids
        and used.get(t.id, 0) < t.amount_minor
    )
    return {
        "received": received,
        "received_by_obligation": received_by,
        "paid": paid,
        "posted": {t.id: t.posted_date for t in ledger.transactions},
        "unallocated": unallocated,
    }


__all__ = [
    "ActualTransaction",
    "BusinessLedger",
    "LedgerIssue",
    "Obligation",
    "ObligationPosition",
    "OpeningCash",
    "OrderRecord",
    "Reconciliation",
    "Settlement",
    "TransactionPosition",
    "ledger_hash",
    "order_settlements",
    "reconcile",
]
