"""Business-wide inputs for an order evaluation (engine-0.8.0).

``with_business_baseline``: evaluate a proposed (new or draft) order against the whole
business. The baseline is the reconciled ledger: cash on hand, posted transactions after the
opening balance date, outstanding receivables and payables, payroll, rent, tax, loan repayments
and the outstanding commitments of every confirmed order. Draft orders are left out. The
proposed order's own events come only from the order, so they are counted exactly once.

``reevaluation_input``: re-evaluate a confirmed order whose terms change. Its posted
transactions stay history (opening balance or baseline events). Its unsettled receivable
obligations are replaced by the revised payment plan, and each unsettled cost obligation the
revised order names (by the same id) is replaced by the revised cost. Money already received or
paid is attached to the revised order as linked payments, so the revision cannot undo it, and
the original and revised schedules are never counted together.

Neither function writes anything, changes an order's lifecycle or decides who may apply a
plan. Both return the composed ``EngineInput`` for ``analyse``, ``evaluate_plan`` or
``minimum_advance`` and the reconciliation it was built from.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from orderfit_mobile.engine.ledger import (
    BusinessLedger,
    Reconciliation,
    order_settlements,
    reconcile,
)
from orderfit_mobile.engine.models import EngineInput


class CompositionError(ValueError):
    def __init__(self, code: str, message: str, issues: list | None = None):
        super().__init__(message)
        self.code, self.message, self.issues = code, message, issues or []


@dataclass(frozen=True)
class Composition:
    engine_input: EngineInput
    reconciliation: Reconciliation
    replaced_event_ids: list[str] = field(default_factory=list)
    retained_event_ids: list[str] = field(default_factory=list)
    received_minor: int = 0
    paid_minor: dict[str, int] = field(default_factory=dict)


def _reconciled(ledger: BusinessLedger, engine_input: EngineInput) -> Reconciliation:
    rec = reconcile(ledger)
    if rec.blocked:
        first = next(i for i in rec.issues if i.severity == "block")
        raise CompositionError(first.code, first.message, [i for i in rec.issues])
    if ledger.currency != engine_input.currency:
        raise CompositionError(
            "E-CURRENCY-MISMATCH", "The ledger and the order use different currencies."
        )
    return rec


def _revisions(engine_input: EngineInput, ledger: BusinessLedger, rec: Reconciliation) -> dict:
    revisions = dict(engine_input.source_revisions or {})
    revisions["ledger_hash"] = rec.ledger_hash
    if ledger.revision is not None:
        revisions["ledger_revision"] = ledger.revision
    return revisions


def _check_cancellations(raw: dict, ledger: BusinessLedger, events: list[dict]) -> None:
    """A baseline-scope cancellation of a ledger order must state the money the ledger shows
    as received and paid for that order (its refund cap and spend), not a separate figure."""
    by_id = {e["id"]: e for e in events}
    lists = [raw.get("known_cancellations") or []] + [
        s.get("cancellations") or [] for s in raw["scenarios"].values()
    ]
    for items in lists:
        for x in items:
            if x["target_scope"] != "baseline":
                continue
            owners = {
                by_id[i].get("order_id") for i in x["baseline_event_ids"] or [] if i in by_id
            }
            owners.discard(None)
            if len(owners) != 1:
                continue
            (order_id,) = owners
            money = order_settlements(ledger, order_id)
            received = sum(money["received"].values())
            paid = sum(sum(v.values()) for v in money["paid"].values())
            if x.get("received_before_as_of", 0) != received or (
                x.get("paid_before_as_of", 0) != paid
            ):
                raise CompositionError(
                    "E-CANCELLATION-LEDGER-MISMATCH",
                    f"Cancellation {x['id']} of order {order_id} states received "
                    f"{x.get('received_before_as_of', 0)} and paid {x.get('paid_before_as_of', 0)};"
                    f" the ledger shows received {received} and paid {paid}.",
                )


def _finish(raw: dict, ledger, rec, events, order_id) -> EngineInput:
    raw["as_of"] = ledger.as_of
    raw["opening_balance"] = rec.cash_on_hand_minor
    raw["baseline_events"] = events
    raw["baseline_coverage"] = (
        ledger.baseline_coverage.model_dump(mode="python") if ledger.baseline_coverage else None
    )
    raw["order_id"] = order_id
    _check_cancellations(raw, ledger, events)
    try:
        return EngineInput.model_validate(raw)
    except ValueError as exc:
        raise CompositionError("E-INVALID-COMPOSITION", str(exc)) from exc


def with_business_baseline(
    engine_input: EngineInput, ledger: BusinessLedger, order_id: str | None = None
) -> Composition:
    """The proposed order against the reconciled business baseline. ``order_id`` (or the
    input's own) must not be a confirmed order: re-evaluate those with ``reevaluation_input``.
    """
    rec = _reconciled(ledger, engine_input)
    order_id = order_id or engine_input.order_id
    record = next((o for o in ledger.orders if o.id == order_id), None)
    if record is not None and record.status != "draft":
        raise CompositionError(
            "E-ORDER-ALREADY-CONFIRMED",
            f"Order {order_id} is {record.status}; its commitments are already in the baseline. "
            "Use reevaluation_input to evaluate changed terms.",
        )
    raw = engine_input.model_dump(mode="python")
    raw["source_revisions"] = _revisions(engine_input, ledger, rec)
    events = [e.model_dump(mode="python") for e in rec.baseline_events]
    return Composition(engine_input=_finish(raw, ledger, rec, events, order_id),
                       reconciliation=rec)


def reevaluation_input(
    engine_input: EngineInput,
    ledger: BusinessLedger,
    order_id: str,
    retain_obligation_ids: list[str] | None = None,
) -> Composition:
    """``engine_input.order`` is the revised order. Its costs that replace ledger obligations of
    the order carry the obligation id as their id. Unsettled cost obligations the revision does
    not name must be listed in ``retain_obligation_ids`` (they stay in the baseline, still owed);
    a revision never drops a commitment silently."""
    rec = _reconciled(ledger, engine_input)
    record = next((o for o in ledger.orders if o.id == order_id), None)
    if record is None or record.status not in ("confirmed", "completed"):
        raise CompositionError(
            "E-NOT-CONFIRMED", f"Order {order_id} is not a confirmed order in the ledger."
        )
    money = order_settlements(ledger, order_id)
    if money["unallocated"]:
        raise CompositionError(
            "E-UNALLOCATED-ORDER-TRANSACTION",
            "Transactions of order "
            f"{order_id} ({', '.join(money['unallocated'][:5])}) are not fully allocated to its "
            "obligations; allocate them so the money is not counted twice or lost.",
        )
    positions = {p.obligation_id: p for p in rec.obligations if p.order_id == order_id}
    receivables = {i for i, p in positions.items() if p.direction == "in"}
    payables = {i for i, p in positions.items() if p.direction == "out"}
    raw = engine_input.model_dump(mode="python")
    order = raw["order"]
    costs = {c["id"]: c for c in order["costs"]}
    retain = set(retain_obligation_ids or [])
    unknown = retain - payables
    if unknown:
        raise CompositionError(
            "E-UNKNOWN-COST", f"{', '.join(sorted(unknown))} is not a cost obligation of the order."
        )
    if retain & set(costs):
        raise CompositionError(
            "E-CONFLICTING-LINK", "An obligation is both retained and replaced by a revised cost."
        )
    posted = money["posted"]

    def links(amounts: dict[str, int]) -> list[dict]:
        return [
            {"transaction_id": t, "amount_minor": a, "posted_date": posted[t]}
            for t, a in sorted(amounts.items())
        ]

    paid_minor = {}
    for ob_id in sorted(payables):
        pos = positions[ob_id]
        paid = money["paid"].get(ob_id, {})
        if ob_id in costs:
            cost = costs[ob_id]
            expected = links(paid) or None
            if cost.get("paid") is not None and _norm(cost["paid"]) != _norm(expected or []):
                raise CompositionError(
                    "E-PAID-MISMATCH",
                    f"Cost {ob_id} states payments that differ from the ledger's settlements.",
                )
            total = sum(paid.values())
            if cost.get("amount") is not None and cost["amount"] < total:
                raise CompositionError(
                    "E-COST-BELOW-PAID",
                    f"Revised cost {ob_id} ({cost['amount']}) is below the {total} already paid; "
                    "a revision cannot undo a payment.",
                )
            cost["paid"] = expected
            paid_minor[ob_id] = total
        elif pos.outstanding_minor == 0 and pos.forecast == "settled":
            raise CompositionError(
                "E-PAID-COST-OMITTED",
                f"Cost obligation {ob_id} is already paid but the revised order omits it; keep it "
                "in the revised costs so the order's profit includes it.",
            )
        elif ob_id not in retain and pos.event_id is not None:
            raise CompositionError(
                "E-UNADDRESSED-COMMITMENT",
                f"Unsettled cost obligation {ob_id} of order {order_id} is neither replaced by a "
                "revised cost nor retained.",
            )
    received = money["received"]
    plan = order.get("payment_plan")
    total_received = sum(received.values())
    if total_received:
        if plan is None:
            raise CompositionError(
                "E-PAYMENT-PLAN-REQUIRED",
                "Money has been received for this order; give the revised customer terms as an "
                "explicit payment plan.",
            )
        expected = links(received)
        if plan.get("received") is not None and _norm(plan["received"]) != _norm(expected):
            raise CompositionError(
                "E-RECEIVED-MISMATCH",
                "The revised plan states received payments that differ from the ledger.",
            )
        plan["received"] = expected
    replaced, retained, events = [], [], []
    for e in rec.baseline_events:
        item = e.model_dump(mode="python")
        source = e.source_id
        if e.origin != "actual_transaction" and e.order_id == order_id:
            if source in receivables or source in costs:
                replaced.append(e.id)
                continue
            if source in retain:
                # Still owed, outside the revised order: counted once in the baseline.
                item["order_id"] = None
                retained.append(e.id)
        events.append(item)
    raw["source_revisions"] = _revisions(engine_input, ledger, rec)
    composed = _finish(raw, ledger, rec, events, order_id)
    return Composition(
        engine_input=composed,
        reconciliation=rec,
        replaced_event_ids=replaced,
        retained_event_ids=retained,
        received_minor=total_received,
        paid_minor=paid_minor,
    )


def _norm(items) -> list[tuple]:
    return sorted(
        (i["transaction_id"], i["amount_minor"], str(i["posted_date"])) for i in items or []
    )
