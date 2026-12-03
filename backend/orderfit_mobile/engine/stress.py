"""Explicit receipt/AR shifts and eligible order-cost overruns."""

from __future__ import annotations

from dataclasses import replace

from orderfit_mobile.engine.dishonour import apply_dishonours, target_keys
from orderfit_mobile.engine.models import CashEvent as Ev
from orderfit_mobile.engine.money import apply_bps

OUT = "out"
SHIFTED_BY_ORDER_DELAY = {"order_final_receipt", "order_stage_receipt"}
SHIFTED_BY_AR_DELAY = {"ar_collection"}
HAIRCUT_KINDS = SHIFTED_BY_ORDER_DELAY
# Variable order costs a cost-overrun stress applies to. Fixed charges (supplier_surcharge,
# supplier_charge), existing inventory and "other" costs are never inflated (P-08, Q9).
COST_KINDS = {"supplier_payment", "labour", "freight", "subcontract", "production"}


def apply_scenario(events: list[Ev], sc: dict, dishonours=()) -> list[Ev]:
    return apply_scenario_with_effects(events, sc, dishonours)[0]


def apply_scenario_with_effects(events: list[Ev], sc: dict, dishonours=()):
    """Scenario = user-specified shifts. Non-confirmed customer receipts (and, by default, the deposit, which follows
    the customer's delay) and non-confirmed existing collections move; order costs may overrun. Confirmed events never move.

    Dishonours (EN-07) run last. Their target receipts are excluded from every shift and haircut above, so a returned
    cheque is never also delayed or cut. Returns (events, dishonour effects)."""
    out = []
    follows = sc.get("deposit_follows_customer_delay", True)
    overrun = sc.get("cost_overrun_bps", 0)
    excluded = target_keys(dishonours)
    for e in events:
        if (e.scope, e.id) in excluded:
            out.append(e)
            continue
        if e.kind in SHIFTED_BY_ORDER_DELAY and e.certainty != "confirmed":
            e = e.moved(sc.get("order_receipt_delay_days", 0))
            hc = sc.get("order_receipt_haircut_bps", 0)
            if hc and e.kind in HAIRCUT_KINDS:
                e = replace(e, amount=e.amount - apply_bps(e.amount, hc))
        elif e.kind == "order_deposit" and follows and e.certainty != "confirmed":
            e = e.moved(sc.get("order_receipt_delay_days", 0))
        elif e.kind in SHIFTED_BY_AR_DELAY and e.certainty != "confirmed":
            e = e.moved(sc.get("ar_delay_days", 0))
        if overrun and e.scope == "order" and e.direction == OUT and e.kind in COST_KINDS:
            e = replace(e, amount=e.amount + apply_bps(e.amount, overrun))
        out.append(e)
    if not dishonours:
        return out, []
    return apply_dishonours(out, dishonours)
