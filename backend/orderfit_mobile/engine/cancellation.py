"""Order cancellation (EN-06): event transformation, validation and separate reporting.

Reference: docs/architecture/orderfit/EN-06-RESEARCH.md (decisions U1-U11, section 12).

- Runs before every other scenario step, on scheduled dates, so a stress never decides
  what was cancelled. Removed events are gone; new flows are of kinds no stress moves.
- History is preserved: an event dated before the cancellation date has happened. An event
  dated on the cancellation date needs the owner's status; nothing is guessed (U4).
- Unpaid receipts are removed (or kept at ``kept_receipt_bps`` for a partial
  cancellation). Outflows on or after the date are ``committed`` (kept) or ``avoided``
  (removed); an unlabelled one is a needs-input error (U2).
- Refunds, compensation, supplier charges and resale proceeds are owner-entered dated
  events. Refunds may not exceed what was actually received and kept, counting only
  confirmed recoveries of a dishonoured receipt (U9).
- Projected profit is untouched (U3). Unrecovered spend, owner-declared write-offs and the
  cash effect are reported separately (U8).
- Order scope changes only the candidate series; baseline scope runs on both series, so a
  cancelled accepted order is not blamed on the new order (research 2.7).
"""

from __future__ import annotations

from datetime import date, timedelta

from orderfit_mobile.engine.diagnostics import deduplicate_diagnostics
from orderfit_mobile.engine.dishonour import recovery_amounts
from orderfit_mobile.engine.models import CashEvent as Ev
from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.terms import deposit_dates, final_receipt_date
from orderfit_mobile.engine.utilities import d

OUT, IN = "out", "in"
FLOW_KINDS = {
    "advance_refund": ("cancellation_refund", OUT),
    "customer_compensation": ("cancellation_compensation", IN),
    "supplier_cancellation_charge": ("cancellation_charge", OUT),
    "salvage_proceeds": ("salvage_proceeds", IN),
}
NOT_TARGETABLE_KINDS = frozenset(
    {"loan_draw", "loan_fee", "loan_interest", "loan_repayment", "loan_installment"}
)
ORDER_DEPOSIT, ORDER_RECEIPT = "order_deposit", "order_receipt_1"


class CancellationConflict(Exception):
    """A data conflict that only shows in one plan (for example a refund larger than the
    deposit actually received). Reported as ``blocked_data_conflict``."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def scenario_cancellations(case: dict, sc: dict) -> list[tuple[str, dict]]:
    """Recorded cancellations apply in every scenario; what-if ones only in their own."""
    return [("recorded", x) for x in case.get("known_cancellations") or []] + [
        ("what_if", x) for x in sc.get("cancellations") or []
    ]


def all_cancellations(case: dict) -> list[tuple[str, str | None, dict]]:
    rows = [("recorded", None, x) for x in case.get("known_cancellations") or []]
    for name in ("downside", "severe"):
        rows += [("what_if", name, x) for x in case["scenarios"][name].get("cancellations") or []]
    return rows


def cancellation_dates(case: dict) -> list[date]:
    """Every date a cancellation can add, so the horizon covers it in full."""
    return [d(f["date"]) for _, _, x in all_cancellations(case) for f in x["flows"]]


def _split(total: int, shares: list[int]) -> list[int]:
    """Half-up bps shares of ``total``; when they sum to 100 % the last takes the remainder."""
    out = []
    for index, bps in enumerate(shares):
        if sum(shares) == 10000 and index == len(shares) - 1:
            out.append(total - sum(out))
        else:
            out.append(apply_bps(total, bps))
    return out


def _confirmed_recovered(event: Ev, dishonour: dict) -> int:
    values = recovery_amounts(event.amount, dishonour["recoveries"])
    return sum(
        v for r, v in zip(dishonour["recoveries"], values, strict=True)
        if r["certainty"] == "confirmed"
    )


def _effect(source, x, applicable, **money):
    fields = (
        "receipts_removed", "receipts_kept_partial", "received", "refundable_received",
        "refunded", "retained", "costs_paid", "costs_committed", "costs_avoided",
        "supplier_charges", "compensation_received", "salvage_proceeds",
    )
    m = {k: money.get(k, 0) for k in fields}
    cash_effect = (
        -m["receipts_removed"] + m["receipts_kept_partial"] + m["costs_avoided"]
        - m["refunded"] - m["supplier_charges"] + m["compensation_received"]
        + m["salvage_proceeds"]
    )
    net = (
        m["retained"] + m["receipts_kept_partial"] + m["compensation_received"]
        + m["salvage_proceeds"] - m["costs_paid"] - m["costs_committed"] - m["supplier_charges"]
    )
    unrecovered = max(0, -net) if applicable else 0
    declared = x["unrecovered_spend"]
    if not applicable or declared == "open":
        confirmed = 0
    elif declared == "written_off":
        confirmed = unrecovered
    else:
        confirmed = min(x["written_off_amount"], unrecovered)
    return {
        "cancellation_id": x["id"],
        "source": source,
        "target_scope": x["target_scope"],
        "applicable": applicable,
        "attributed_to": x["target_scope"],
        **{f"{k}_minor": v for k, v in m.items()},
        "refund_applicable": money.get("refund_applicable", applicable),
        "cash_effect_minor": cash_effect if applicable else 0,
        "net_order_cash_minor": net if applicable else 0,
        "unrecovered_spend_minor": unrecovered,
        "confirmed_loss_minor": confirmed,
        "still_unrecovered_minor": unrecovered - confirmed,
        "write_off_capped": bool(
            applicable and declared == "partly_written_off"
            and x["written_off_amount"] > unrecovered
        ),
    }


def apply_cancellations(events: list[Ev], cancellations, dishonours=()):
    """Return (events, effects). Deterministic: cancellations are applied in id order."""
    if not cancellations:
        return events, []
    dishonoured = {
        (x["target_scope"], x["target_event_id"]): x
        for _, x in dishonours if x.get("target_event_id") is not None
    }
    current = list(events)
    effects = []
    for source, x in sorted(cancellations, key=lambda item: (item[1]["id"], item[0])):
        scope = x["target_scope"]
        if scope == "order":
            targets = [e for e in current if e.scope == "order"]
        else:
            wanted = set(x["baseline_event_ids"])
            targets = [e for e in current if e.scope == "baseline" and e.id in wanted]
        if not targets and (scope == "order" or x["baseline_event_ids"]):
            effects.append(_effect(source, x, applicable=False, refund_applicable=False))
            continue
        cday = d(x["cancellation_date"])
        status = {s["event_id"]: s["status"] for s in x["statuses"]}
        k = x["kept_receipt_bps"]
        m = dict.fromkeys(
            ("receipts_removed", "receipts_kept_partial", "costs_paid", "costs_committed",
             "costs_avoided"), 0)
        replace_with: dict[tuple[str, str], Ev | None] = {}
        settled_in: list[Ev] = []
        for e in targets:
            # A fixed extension surcharge (P-08) shares its supplier cost's status.
            st = status.get(e.id, status.get(e.id.removesuffix(":surcharge")))
            if e.direction == IN:
                happened = (
                    (e.date < cday and st != "unpaid")
                    or (e.date == cday and st == "settled")
                )
            else:
                happened = e.date < cday or (e.date == cday and st == "settled")
            if e.date == cday and st is None:
                raise CancellationConflict(
                    "E-CANCELLATION-STATUS-UNKNOWN",
                    f"cancellation {x['id']}: {e.id} is due on the cancellation date; "
                    "say whether it was already paid",
                )
            if e.direction == IN:
                if happened:
                    settled_in.append(e)
                    continue
                m["receipts_removed"] += e.amount
                kept = apply_bps(e.amount, k) if k else 0
                m["receipts_kept_partial"] += kept
                replace_with[(e.scope, e.id)] = (
                    Ev(e.id, e.date, kept, e.direction, e.kind, e.certainty, e.scope)
                    if kept > 0 else None
                )
            elif happened:
                m["costs_paid"] += e.amount
            elif st == "committed":
                m["costs_committed"] += e.amount
            elif st == "avoided":
                m["costs_avoided"] += e.amount
                replace_with[(e.scope, e.id)] = None
            else:
                raise CancellationConflict(
                    "E-CANCELLATION-UNCLASSIFIED-COST",
                    f"cancellation {x['id']}: say whether {e.id} must still be paid",
                )
        received = sum(e.amount for e in settled_in) + x.get("received_before_as_of", 0)
        refundable = x.get("received_before_as_of", 0) + sum(
            _confirmed_recovered(e, dishonoured[(e.scope, e.id)])
            if (e.scope, e.id) in dishonoured else e.amount
            for e in settled_in
        )
        m["costs_paid"] += x.get("paid_before_as_of", 0)
        refunds = [f for f in x["flows"] if f["kind"] == "advance_refund"]
        refund_applicable = not (scope == "order" and received == 0)
        if refunds and not refund_applicable:
            refund_values = [0] * len(refunds)
        elif refunds and refunds[0].get("bps_of_received") is not None:
            refund_values = _split(received, [f["bps_of_received"] for f in refunds])
        else:
            refund_values = [f.get("amount") or 0 for f in refunds]
        refunded = sum(refund_values)
        if refunded > refundable:
            raise CancellationConflict(
                "E-CANCELLATION-REFUND-EXCEEDS",
                f"cancellation {x['id']}: refunds of {refunded} exceed the {refundable} "
                "actually received and kept",
            )
        added: list[Ev] = []
        refund_iter = iter(refund_values)
        totals = dict.fromkeys(FLOW_KINDS, 0)
        for n, f in enumerate(x["flows"], 1):
            value = next(refund_iter) if f["kind"] == "advance_refund" else f["amount"]
            totals[f["kind"]] += value
            if value > 0:
                kind, direction = FLOW_KINDS[f["kind"]]
                added.append(Ev(f"{x['id']}:{kind}:{n}", d(f["date"]), value, direction, kind,
                                f["certainty"], scope))
        kept_events = []
        for e in current:
            key = (e.scope, e.id)
            if key in replace_with:
                if replace_with[key] is not None:
                    kept_events.append(replace_with[key])
            else:
                kept_events.append(e)
        current = kept_events + added
        effects.append(_effect(
            source, x, True, received=received, refundable_received=refundable,
            refunded=refunded, retained=refundable - refunded,
            supplier_charges=totals["supplier_cancellation_charge"],
            compensation_received=totals["customer_compensation"],
            salvage_proceeds=totals["salvage_proceeds"],
            refund_applicable=refund_applicable, **m,
        ))
    return current, effects


# ---------- validation ----------


def _order_targets(case: dict) -> dict[str, tuple[str, set[date]]]:
    """Every order event a cancellation can name: id -> (direction, possible dates)."""
    o, space = case["order"], case["strategy_space"]
    out: dict[str, tuple[str, set[date]]] = {}
    deposits = deposit_dates(case)
    if deposits:
        out[ORDER_DEPOSIT] = (IN, deposits)
    receipt = final_receipt_date(case)
    if receipt:
        out[ORDER_RECEIPT] = (IN, {receipt})
    for c in o["costs"]:
        if not c.get("incremental", True):
            continue
        dates = {d(c["date"])}
        if c.get("deferrable"):
            dates |= {d(c["date"]) + timedelta(days=e["days"]) for e in space["extensions"]}
        out[c["id"]] = (OUT, dates)
    return out


def validate_cancellations(case: dict):
    """(warnings, blocks, needs). Needs are questions for the owner; blocks are conflicts."""
    flags, blocks, needs = [], [], []
    rows = all_cancellations(case)
    if not rows:
        return flags, blocks, needs
    as_of = d(case["as_of"])
    baseline = {e["id"]: e for e in case["baseline_events"]}
    refs = {e["invoice_ref"] for e in case["baseline_events"] if e.get("invoice_ref")}
    order_targets = _order_targets(case)

    def block(code, x, message):
        blocks.append({"code": code, "message": f"cancellation {x['id']}: {message}"})

    def need(code, x, message):
        needs.append({"code": code, "message": f"cancellation {x['id']}: {message}"})

    for source, _, x in rows:
        cday = d(x["cancellation_date"])
        if source == "recorded" and x["target_scope"] == "order":
            block("E-CANCELLATION-SCOPE", x, "the order under evaluation cannot have been "
                  "cancelled yet; a recorded cancellation names an accepted order")
            continue
        if source == "what_if" and cday < as_of:
            block("E-DATE-IN-PAST", x, "a what-if cancellation is dated before as_of")
        for f in x["flows"]:
            if d(f["date"]) < as_of:
                block("E-DATE-IN-PAST", x, f"a {f['kind']} is dated before as_of")
            elif d(f["date"]) < cday:
                block("E-DATE-ORDER", x, f"a {f['kind']} is dated before the cancellation")
            if f.get("ref") in refs:
                block("E-DUPLICATE-CANCELLATION-FLOW", x,
                      f"{f['ref']} is also a baseline event (counted once only)")
        if x["target_scope"] == "baseline":
            targets = {}
            for event_id in x["baseline_event_ids"]:
                event = baseline.get(event_id)
                if event is None or event["kind"] in NOT_TARGETABLE_KINDS:
                    block("E-CANCELLATION-TARGET", x,
                          f"{event_id} is not a baseline event of an order")
                    continue
                targets[event_id] = (event["direction"], {d(event["date"])})
        else:
            targets = order_targets
        status = {s["event_id"]: s["status"] for s in x["statuses"]}
        for event_id in status:
            if event_id not in targets and (
                x["target_scope"] == "order" or event_id not in x["baseline_event_ids"]
            ):
                block("E-CANCELLATION-TARGET", x, f"status given for {event_id}, which is "
                      "not an event of this order")
        for event_id, (direction, dates) in targets.items():
            st = status.get(event_id)
            due_on = any(day == cday for day in dates)
            later = any(day > cday for day in dates)
            if direction == IN:
                if st in ("committed", "avoided"):
                    block("E-CANCELLATION-STATUS", x, f"{event_id} is a receipt; it can only "
                          "be settled or unpaid")
                elif st == "settled" and later:
                    block("E-CANCELLATION-STATUS", x, f"{event_id} is due after the "
                          "cancellation, so it cannot be settled already")
                elif st is None and due_on:
                    need("E-CANCELLATION-STATUS-UNKNOWN", x, f"{event_id} is due on the "
                         "cancellation date; was it already received?")
            else:
                if st == "unpaid":
                    block("E-CANCELLATION-STATUS", x, f"{event_id} is a payment; use settled, "
                          "committed or avoided")
                elif st == "settled" and later:
                    block("E-CANCELLATION-STATUS", x, f"{event_id} is due after the "
                          "cancellation, so it cannot be paid already")
                elif st in ("committed", "avoided") and not (due_on or later):
                    block("E-CANCELLATION-AVOIDED-PAST", x, f"{event_id} was paid before the "
                          "cancellation; it is history")
                elif st is None and due_on:
                    need("E-CANCELLATION-STATUS-UNKNOWN", x, f"{event_id} is due on the "
                         "cancellation date; was it already paid?")
                elif st is None and later:
                    need("E-CANCELLATION-UNCLASSIFIED-COST", x, f"{event_id} is due after the "
                         "cancellation; say whether it must still be paid or is avoided")
        has_overdue_unpaid_receipt = any(
            direction == IN and status.get(eid) == "unpaid"
            for eid, (direction, _) in targets.items()
        )
        if not x["flows"] and not has_overdue_unpaid_receipt and all(
            max(dates) < cday for _, dates in targets.values()
        ):
            flags.append({"code": "W-CANCELLATION-NO-EFFECT",
                          "message": f"cancellation {x['id']}: every event of the order is "
                                     "before the cancellation date"})

    recorded = [x for source, _, x in rows if source == "recorded"]
    for name in ("downside", "severe"):
        group = recorded + [x for _, scenario, x in rows if scenario == name]
        ids = [x["id"] for x in group]
        targets = [t for x in group for t in (x.get("baseline_event_ids") or [])]
        orders = [x for x in group if x["target_scope"] == "order"]
        if len(ids) != len(set(ids)) or len(targets) != len(set(targets)) or len(orders) > 1:
            blocks.append({"code": "E-DUPLICATE-CANCELLATION",
                           "message": f"an order or cancellation is repeated in {name}"})
        flow_refs = [f["ref"] for x in group for f in x["flows"] if f.get("ref")]
        if len(flow_refs) != len(set(flow_refs)):
            blocks.append({"code": "E-DUPLICATE-CANCELLATION-FLOW",
                           "message": f"a cancellation flow ref is used twice in {name}"})
    return (
        deduplicate_diagnostics(flags),
        deduplicate_diagnostics(blocks),
        deduplicate_diagnostics(needs),
    )
