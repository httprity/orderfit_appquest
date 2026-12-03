"""Customer payment dates and amounts: the one place legacy terms and payment plans are read.

Legacy input (``order.terms``): one final receipt at anchor date + days; an advance exists only
as a strategy lever (``deposit_pct``), dated order date + ``deposit_lead_days``, with the legacy
advance-linked concession. These rules are unchanged from engine-0.2.1.

Explicit input (``order.payment_plan``, engine-0.6.0): the advance (amount or percentage of the
net order value, half-up) and the remaining payment (explicit date, or anchor + days) are given.
Remaining = net value - advance, exactly. Zero amounts produce no event, and an advance already
received adds no event because it is part of the opening balance. A strategy lever
``deposit_pct`` replaces the saved advance with that percentage of the net value on the saved
advance date (or order date + ``deposit_lead_days`` when the plan has no advance date).
"""

from __future__ import annotations

from datetime import date, timedelta

from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.utilities import d


def payment_plan(case: dict) -> dict | None:
    return case["order"].get("payment_plan")


def receipt_anchor(case: dict) -> tuple[date | None, int]:
    """(anchor date or None, days) of the final customer receipt."""
    o = case["order"]
    plan = payment_plan(case)
    if plan is None:
        anchor = o["terms"].get("anchor")
        value = o["anchor_dates"].get(anchor) if anchor in ("order", "invoice", "delivery") else None
        return (d(value) if value else None), o["terms"]["days"]
    rem = plan["remaining"]
    if rem.get("date"):
        return d(rem["date"]), 0
    value = o["anchor_dates"].get(rem["anchor"])
    return (d(value) if value else None), rem["days"]


def final_receipt_date(case: dict) -> date | None:
    anchor, days = receipt_anchor(case)
    return anchor + timedelta(days=days) if anchor else None


def advance_received(case: dict) -> bool:
    plan = payment_plan(case)
    return plan is not None and plan["advance"].get("status", "planned") == "received"


def lever_deposit_date(case: dict) -> date | None:
    """Date of an advance created by a strategy lever (``deposit_pct`` > 0)."""
    plan = payment_plan(case)
    if plan is not None and plan["advance"].get("date") and not advance_received(case):
        return d(plan["advance"]["date"])
    order_date = case["order"]["anchor_dates"].get("order")
    if not order_date:
        return None
    return d(order_date) + timedelta(days=case["strategy_space"]["deposit_lead_days"])


def received_total(case: dict) -> int:
    """Customer money already received for the order through linked transactions
    (engine-0.8.0). Counted in the opening balance or as baseline actual events, never again."""
    plan = payment_plan(case)
    return sum(p["amount_minor"] for p in (plan or {}).get("received") or [])


def deposit_levers(case: dict) -> list[int]:
    """Advance levers the search may use. A received advance cannot be renegotiated, and after
    a linked receipt (partial settlement) a percentage of the net value no longer says what is
    still to be paid, so the grid is not used (the exact minimum advance still is)."""
    pcts = case["strategy_space"].get("deposit_pcts", [0])
    return [0] if advance_received(case) or received_total(case) else list(pcts)


def net_value(case: dict) -> tuple[int, int]:
    """(net order value, agreed discount) of an explicit payment plan."""
    plan = payment_plan(case)
    discount = plan.get("discount_minor", 0)
    return case["order"]["revenue"] - discount, discount


def saved_advance(case: dict) -> tuple[int, date | None, str]:
    """(amount, date, status) of the payment plan's own advance."""
    plan = payment_plan(case)
    adv = plan["advance"]
    net, _ = net_value(case)
    amount = adv["amount_minor"] if adv.get("amount_minor") is not None else apply_bps(net, adv["bps"])
    return amount, (d(adv["date"]) if adv.get("date") else None), adv.get("status", "planned")


def plan_receipts(case: dict, deposit_pct: int, shift: timedelta):
    """Explicit-plan receipts: ([(id, kind, date, amount)], net revenue, discount)."""
    net, discount = net_value(case)
    if deposit_pct:
        amount, when, status = apply_bps(net, deposit_pct * 100), lever_deposit_date(case), "planned"
    else:
        amount, when, status = saved_advance(case)
    out = []
    if amount > 0 and status == "planned":
        out.append(("order_deposit", "order_deposit", when + shift, amount))
    remaining = net - received_total(case) - amount
    if remaining > 0:
        out.append(
            ("order_receipt_1", "order_final_receipt", final_receipt_date(case) + shift, remaining)
        )
    return out, net, discount


def deposit_dates(case: dict) -> set[date]:
    """Every date a customer advance can be received in any plan of the search."""
    plan = payment_plan(case)
    dates = set()
    if any(deposit_levers(case)):
        lever = lever_deposit_date(case)
        if lever:
            dates.add(lever)
    if plan is not None:
        amount, when, status = saved_advance(case)
        if amount > 0 and status == "planned":
            dates.add(when)
    return dates


def deposit_target_date(case: dict) -> date | None:
    """The single advance date a recorded or what-if cheque dishonour can target."""
    plan = payment_plan(case)
    if plan is not None:
        amount, when, status = saved_advance(case)
        if amount > 0 and status == "planned":
            return when
    if not any(deposit_levers(case)):
        return None
    return lever_deposit_date(case)
