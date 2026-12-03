"""Reference inputs for integration (the revised OrderFit prototype's four seeded orders).

Business, from the prototype: as of 16 Dec 2026, opening cash BDT 18,90,000, reserve
BDT 6,50,000, existing business payments of BDT 9,80,000 on 17 Dec. Each order has a
production cost on 17 Dec, a supplier payment, other costs on delivery, an advance and the
remaining payment, all as explicit terms. Product decisions applied: the headline scenario is
Normal (``target_scenario = base``); stresses only when configured (none here); a 30% advance
policy as a business setting; no implicit discount; records confirmed through 31 Jan 2027.

The figures are BDT in minor units (paisa): BDT 1 = 100.
"""

from __future__ import annotations

T = 100  # minor units per taka
AS_OF = "2026-12-16"

SEEDS = {
    # id: value, delivery, production, supplier, other (None = not entered), advance %,
    # advance date, remaining date, supplier date
    "OF-2841": dict(name="Mitali", value=480000, delivery="2026-12-18", production=180000,
                    supplier=100000, other=20000, advance_pct=25, advance_date="2026-12-16",
                    remaining_date="2027-01-02", supplier_date="2026-12-18"),
    "OF-2839": dict(name="Nahar", value=725000, delivery="2026-12-21", production=200000,
                    supplier=100000, other=28000, advance_pct=0, advance_date="2026-12-18",
                    remaining_date="2027-01-20", supplier_date="2026-12-21"),
    "OF-2836": dict(name="Shapla", value=340000, delivery="2026-12-24", production=160000,
                    supplier=90000, other=None, advance_pct=20, advance_date="2026-12-18",
                    remaining_date="2027-01-08", supplier_date="2026-12-24"),
    "OF-2832": dict(name="Apon", value=810000, delivery="2026-12-28", production=440000,
                    supplier=220000, other=40000, advance_pct=0, advance_date="2026-12-18",
                    remaining_date="2027-01-27", supplier_date="2026-12-28"),
}


def seeded_input(order_id: str, **overrides) -> dict:
    """The engine input for one seeded order (JSON-ready). ``overrides`` replace top-level
    keys; use ``other`` to set the other-costs amount (None = missing)."""
    s = dict(SEEDS[order_id])
    if "other" in overrides:
        s["other"] = overrides.pop("other")
    costs = [
        {"id": "production", "date": "2026-12-17", "amount": s["production"] * T,
         "kind": "production", "incremental": True, "deferrable": False,
         "overrun_exposure": "variable"},
        {"id": "supplier", "date": s["supplier_date"], "amount": s["supplier"] * T,
         "kind": "supplier_payment", "incremental": True, "deferrable": False,
         "overrun_exposure": "variable"},
        {"id": "other", "date": s["delivery"],
         "amount": None if s["other"] is None else s["other"] * T,
         "kind": "other", "incremental": True, "deferrable": False,
         "overrun_exposure": "fixed"},
    ]
    raw = {
        "as_of": AS_OF,
        "currency": "BDT",
        "opening_balance": 1890000 * T,
        "reserve": 650000 * T,
        "baseline_events": [
            {"id": "existing_payments", "date": "2026-12-17", "amount": 980000 * T,
             "direction": "out", "kind": "ap_payment", "certainty": "confirmed",
             "origin": "expected_payment", "source_id": "existing_payments"},
        ],
        "baseline_coverage": {"complete_through": "2027-01-31"},
        "order_id": order_id,
        "order": {
            "revenue": s["value"] * T,
            "anchor_dates": {"order": AS_OF, "invoice": s["delivery"], "delivery": s["delivery"]},
            "costs": costs,
            "payment_plan": {
                "advance": {"bps": s["advance_pct"] * 100, "date": s["advance_date"]},
                "remaining": {"date": s["remaining_date"]},
            },
        },
        "policy": {"max_advance_bps": 3000},
        "owner": {
            "priorities": ["profit", "independence_any", "simplicity"],
            "min_order_profit": 0,
            "max_financing_cost": None,
            "target_scenario": "base",
            "close_call_bps": 200,
        },
        "financing_offers": [],
        # The advance is negotiable (0-100%); the exact minimum advance is solved, not the grid.
        "strategy_space": {
            "deposit_pcts": [0, 100],
            "deposit_lead_days": 0,
            "extensions": [{"days": 0, "surcharge_bps": 0}],
            "offer_ids": [],
        },
        "scenarios": {"downside": {}, "severe": {}},
        "scan_days": 30,
    }
    raw.update(overrides)
    return raw
