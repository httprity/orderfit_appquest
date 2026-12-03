"""Cost-overrun exposure (engine-0.8.0): which order costs a cost-overrun stress inflates.

The cost category alone does not decide exposure. Each order cost resolves to one of:

- ``variable``: the amount can still rise (materials, labour, freight, production inputs,
  electricity, variable packaging or transport). Stressed.
- ``fixed``: a fixed contractual amount (a fixed-price contract, a quoted fixed fee, stock
  already owned). Not stressed.
- ``unknown``: nobody has said. Stressed, as a stated conservative assumption
  (``COST_OVERRUN_EXPOSURE_ASSUMED``): unknown exposure is never treated as risk-free.

An explicit ``Cost.overrun_exposure`` always wins. Without it the legacy category rule is
kept where it is financially sound: supplier payments, labour, freight, subcontracting and
production are variable (engine-0.2.1 behaviour, production since engine-0.7.0), stock
already owned (``existing_inventory``) is fixed, and ``other`` is unknown. A separately agreed
fixed supplier charge (``supplier_charge``) and an extension surcharge event are always fixed
(P-08); declaring a supplier charge variable is rejected by the input model.

Only the unpaid part of a cost produces a cash event, so money already paid is never stressed.
"""

from __future__ import annotations

LEGACY_VARIABLE_KINDS = frozenset(
    {"supplier_payment", "labour", "freight", "subcontract", "production"}
)
LEGACY_FIXED_KINDS = frozenset({"existing_inventory", "supplier_charge"})


def cost_exposure(cost: dict) -> tuple[str, str]:
    """(exposure, basis): basis ``declared`` or ``category_default``."""
    declared = cost.get("overrun_exposure")
    if declared is not None:
        return declared, "declared"
    kind = cost["kind"]
    if kind in LEGACY_VARIABLE_KINDS:
        return "variable", "category_default"
    if kind in LEGACY_FIXED_KINDS:
        return "fixed", "category_default"
    return "unknown", "category_default"


def stressed_cost_ids(case: dict) -> frozenset[str]:
    """Ids of the order cost events a cost-overrun stress inflates (variable or unknown)."""
    return frozenset(
        c["id"] for c in case["order"]["costs"] if cost_exposure(c)[0] in ("variable", "unknown")
    )


def overrun_applies(case: dict) -> bool:
    return any(s.get("cost_overrun_bps", 0) for s in case["scenarios"].values())


def assumed_exposure_costs(case: dict) -> list[str]:
    """Costs stressed only because their exposure is unknown, when an overrun stress is set and
    the cost has an unpaid amount (otherwise the assumption changes nothing)."""
    if not overrun_applies(case):
        return []
    out = []
    for c in case["order"]["costs"]:
        if not c.get("incremental", True) or cost_exposure(c)[0] != "unknown":
            continue
        if (c.get("amount") or 0) - paid_total(c) > 0:
            out.append(c["id"])
    return out


def exposure_report(case: dict) -> list[dict]:
    """Per incremental cost: exposure, its basis and whether an overrun stress inflates it."""
    applies = overrun_applies(case)
    report = []
    for c in case["order"]["costs"]:
        if not c.get("incremental", True):
            continue
        exposure, basis = cost_exposure(c)
        report.append(
            {
                "cost_id": c["id"],
                "kind": c["kind"],
                "exposure": exposure,
                "basis": basis,
                "stressed": applies and exposure in ("variable", "unknown"),
            }
        )
    return report


def paid_total(cost: dict) -> int:
    return sum(p["amount_minor"] for p in cost.get("paid") or [])
