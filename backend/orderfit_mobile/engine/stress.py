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
# Legacy category rule for event lists without an exposure resolution (engine-0.2.1 categories
# plus production). The engine passes ``stressed_ids`` from ``exposure.stressed_cost_ids``
# (engine-0.8.0), so a cost's resolved exposure, not its category alone, decides.
COST_KINDS = {"supplier_payment", "labour", "freight", "subcontract", "production"}


def apply_scenario(events: list[Ev], sc: dict, dishonours=(), stressed_ids=None) -> list[Ev]:
    return apply_scenario_with_effects(events, sc, dishonours, stressed_ids)[0]


def apply_scenario_with_effects(events: list[Ev], sc: dict, dishonours=(), stressed_ids=None):
    """Scenario = user-specified shifts. Non-confirmed customer receipts (and, by default, the deposit, which follows
    the customer's delay) and non-confirmed existing collections move; order costs may overrun. Confirmed events never move.

    Dishonours (EN-07) run last. Their target receipts are excluded from every shift and haircut above, so a returned
    cheque is never also delayed or cut. Returns (events, dishonour effects).

    ``stressed_ids``: ids of the order cost events a cost overrun inflates (engine-0.8.0). None
    keeps the legacy category rule. A fixed surcharge event is never in it (P-08)."""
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
        exposed = e.kind in COST_KINDS if stressed_ids is None else e.id in stressed_ids
        if overrun and e.scope == "order" and e.direction == OUT and exposed:
            e = replace(e, amount=e.amount + apply_bps(e.amount, overrun))
        out.append(e)
    if not dishonours:
        return out, []
    return apply_dishonours(out, dishonours)
