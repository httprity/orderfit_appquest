"""Event identity and explicit linkage checks (engine-0.8.0).

These checks run inside ``validate_case`` on every engine input. They only compare identifiers
that the backend (or ``compose.with_business_baseline``) supplied; they never infer that two
records are the same money from matching amounts, dates or names.

Every finding is a data conflict (``blocked_data_conflict``): a figure that might count the same
money twice, or miss it, is never published as a verdict.
"""

from __future__ import annotations

from orderfit_mobile.engine.dishonour import all_dishonours
from orderfit_mobile.engine.terms import payment_plan
from orderfit_mobile.engine.utilities import d


def _block(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def linked_payments(case: dict) -> list[tuple[str, str, dict]]:
    """(direction, owner, link) for every linked receipt of the order and payment of a cost."""
    out = []
    plan = payment_plan(case)
    for link in (plan or {}).get("received") or []:
        out.append(("in", "order receipt", link))
    for cost in case["order"]["costs"]:
        for link in cost.get("paid") or []:
            out.append(("out", f"cost {cost['id']}", link))
    return out


def provenance_blocks(case: dict) -> list[dict]:
    blocks: list[dict] = []
    as_of = d(case["as_of"])
    events = case["baseline_events"]
    order_id = case.get("order_id")
    if order_id is not None:
        # Posted transactions of the order are history and stay in the baseline; the order's
        # planned (unsettled) events must not.
        twice = sorted(
            e["id"]
            for e in events
            if e.get("order_id") == order_id and e.get("origin") != "actual_transaction"
        )
        if twice:
            blocks.append(_block(
                "E-ORDER-COUNTED-TWICE",
                f"The baseline already contains events of order {order_id} "
                f"({', '.join(twice[:5])}); the order's commitments would be counted twice. "
                "Re-evaluate a confirmed order with compose.reevaluation_input.",
            ))
    seen: dict[tuple[str, str], str] = {}
    actual: dict[str, dict] = {}
    for e in events:
        origin, source = e.get("origin"), e.get("source_id")
        if origin is None or source is None:
            continue
        family = "transaction" if origin == "actual_transaction" else "obligation"
        key = (family, source)
        if key in seen:
            blocks.append(_block(
                "E-DUPLICATE-SOURCE",
                f"Baseline events {seen[key]} and {e['id']} come from the same {family} {source}.",
            ))
            continue
        seen[key] = e["id"]
        if family == "transaction":
            actual[source] = e
    by_id = {e["id"]: e for e in events}
    for e in events:
        target = e.get("reverses_event_id")
        if target is None:
            continue
        if e.get("origin") != "actual_transaction":
            blocks.append(_block(
                "E-CONFLICTING-LINK",
                f"Event {e['id']} reverses {target} but is not a posted transaction.",
            ))
        original = by_id.get(target)
        if original is not None and (
            original["direction"] == e["direction"] or d(original["date"]) > d(e["date"])
        ):
            blocks.append(_block(
                "E-CONFLICTING-LINK",
                f"Event {e['id']} cannot reverse {target}: a reversal goes the other way, on or "
                "after the original.",
            ))
    used: dict[str, int] = {}
    directions: dict[str, str] = {}
    for direction, owner, link in linked_payments(case):
        tid, posted = link["transaction_id"], d(link["posted_date"])
        if directions.setdefault(tid, direction) != direction:
            blocks.append(_block(
                "E-CONFLICTING-LINK",
                f"Transaction {tid} is linked both as a customer receipt and as a cost payment.",
            ))
            continue
        used[tid] = used.get(tid, 0) + link["amount_minor"]
        if posted < as_of:
            if tid in actual:
                blocks.append(_block(
                    "E-CONFLICTING-LINK",
                    f"Transaction {tid} ({owner}) is dated before the opening balance date, so it "
                    "is in the opening balance, but it is also a baseline event.",
                ))
            continue
        event = actual.get(tid)
        if event is None:
            blocks.append(_block(
                "E-LINKED-PAYMENT-NOT-IN-BASELINE",
                f"Transaction {tid} ({owner}) is posted on or after the opening balance date but "
                "is not a baseline posted transaction; the money would not be counted.",
            ))
            continue
        if event["direction"] != direction or d(event["date"]) != posted:
            blocks.append(_block(
                "E-CONFLICTING-LINK",
                f"Transaction {tid} ({owner}) does not match its baseline event's direction or "
                "date.",
            ))
    for tid, total in sorted(used.items()):
        event = actual.get(tid)
        if event is not None and total > event["amount"]:
            blocks.append(_block(
                "E-OVERALLOCATED-TRANSACTION",
                f"More than the {event['amount']} of transaction {tid} is allocated to this order.",
            ))
    for _, _, x in all_dishonours(case):
        target = x.get("target_event_id")
        if x.get("target_scope") != "baseline" or target is None:
            continue
        if any(e.get("reverses_event_id") == target for e in events):
            blocks.append(_block(
                "E-DISHONOUR-ALREADY-REVERSED",
                f"Dishonour {x['id']}: the return of {target} is already a posted transaction; "
                "it would be debited twice.",
            ))
        event = by_id.get(target)
        if event is not None and event.get("origin") == "actual_transaction" and (
            x["mode"] == "not_cleared"
        ):
            blocks.append(_block(
                "E-DISHONOUR-OF-POSTED",
                f"Dishonour {x['id']}: {target} is already posted to the account; a returned "
                "posted cheque is 'reversed', not 'not_cleared'.",
            ))
    return blocks
