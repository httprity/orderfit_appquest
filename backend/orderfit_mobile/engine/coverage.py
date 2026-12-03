"""Baseline coverage (P-06): may a verdict rely on the business's cash records?

The cash simulation itself never changes here. This module only decides whether the verdict
the engine calculated can be published as final, published as qualified (the owner
acknowledged incomplete records), or must be withheld until the records are completed,
confirmed or acknowledged.

Required-through date: the latest date the verdict depends on, across all three verdict
scenarios, for the order as offered and for the recommended plan: customer advance and final
receipts (with each scenario's delay), supplier payments (with extensions), financing draws,
fees and repayments, and every recorded or hypothetical cheque-dishonour and cancellation date.
The separate receipt-delay tolerance scan is not a verdict scenario and is excluded, and so
are the business's own baseline entries, which cannot prove their own completeness.

Covered-through date: only ``baseline_coverage.complete_through``, stated by the owner. The
latest cash entry is reported as an estimate and never authorises a verdict on its own.
"""

from __future__ import annotations

from datetime import date

from orderfit_mobile.engine.cancellation import all_cancellations
from orderfit_mobile.engine.dishonour import all_dishonours
from orderfit_mobile.engine.utilities import d

REQUIRED_SCOPES = {"order", "financing"}
BLOCKING = {"missing", "unverified", "incomplete"}


def required_through(case: dict, rows: list[dict]) -> tuple[date, str]:
    """Latest date the verdict depends on, and what puts it there."""
    latest = (d(case["as_of"]), "opening balance")
    for row in rows:
        plan = row["strategy"].id
        for scenario, metric in row["scen"].items():
            for e in metric["_events"]:
                if e.scope in REQUIRED_SCOPES and e.date > latest[0]:
                    latest = (e.date, f"{e.kind} ({plan}, {scenario})")
    for source, scenario, x in all_dishonours(case):
        where = "recorded" if scenario is None else scenario
        dates = [x["reversal_date"]] if x.get("reversal_date") else []
        dates += [r["date"] for r in x["recoveries"]] + [c["date"] for c in x["charges"]]
        for value in dates:
            if d(value) > latest[0]:
                latest = (d(value), f"cheque dishonour ({source}, {where})")
    for source, scenario, x in all_cancellations(case):
        where = "recorded" if scenario is None else scenario
        for flow in x["flows"]:
            if d(flow["date"]) > latest[0]:
                latest = (d(flow["date"]), f"cancellation ({source}, {where})")
    return latest


def assess(case: dict, rows: list[dict]) -> dict:
    """Coverage status for the verdict built from ``rows`` (as offered and recommended)."""
    required, required_by = required_through(case, rows)
    return assess_through(case, required, required_by)


def assess_through(case: dict, required: date, required_by: str) -> dict:
    """Coverage status for a result that depends on cash records through ``required``
    (engine-0.8.0: shared by the order verdict and the baseline forecast)."""
    as_of = d(case["as_of"])
    stated = case.get("baseline_coverage") or {}
    confirmed = d(stated["complete_through"]) if stated.get("complete_through") else None
    acknowledged = (
        d(stated["gap_acknowledged_through"]) if stated.get("gap_acknowledged_through") else None
    )
    entry_dates = [d(e["date"]) for e in case["baseline_events"]]
    estimated = max(entry_dates, default=None)
    has_future_entries = any(day >= as_of for day in entry_dates)

    if confirmed is not None:
        basis = "confirmed"
    elif has_future_entries:
        basis = "estimated"
    else:
        basis = "none"

    if confirmed is not None and confirmed >= required:
        status = "complete"
    elif acknowledged is not None and acknowledged >= required:
        status = "acknowledged_gap"
    elif basis == "confirmed":
        status = "incomplete"
    elif basis == "estimated":
        status = "unverified"
    else:
        status = "missing"

    covered_from = max(confirmed, as_of) if confirmed is not None else as_of
    gap_days = max(0, (required - covered_from).days) if status != "complete" else 0
    return {
        "status": status,
        "blocking": status in BLOCKING,
        "basis": basis,
        "required_through": required,
        "required_by": required_by,
        "covered_through": confirmed,
        "acknowledged_through": acknowledged,
        "estimated_through": estimated,
        "estimated_gap_days": (
            max(0, (required - estimated).days) if estimated is not None else None
        ),
        "gap_days": gap_days,
    }


def escalation(c: dict) -> dict | None:
    """The reason code that goes with a coverage status, or None when coverage is complete."""
    req = c["required_through"].isoformat()
    short_ack = (
        f" The acknowledgement covers only through {c['acknowledged_through'].isoformat()}."
        if c["acknowledged_through"] is not None and c["status"] in BLOCKING
        else ""
    )
    common = {
        "required_through": req,
        "covered_through": c["covered_through"].isoformat() if c["covered_through"] else None,
        "gap_days": c["gap_days"],
    }
    if c["status"] == "complete":
        return None
    if c["status"] == "acknowledged_gap":
        covered = c["covered_through"].isoformat() if c["covered_through"] else "no date"
        return {
            "code": "E-COVERAGE-ACKNOWLEDGED",
            "message": (
                f"Result based on incomplete cash records: confirmed through {covered}, needed "
                f"through {req}. The owner acknowledged the gap through "
                f"{c['acknowledged_through'].isoformat()}. This is not a guarantee of safety."
            ),
            "acknowledged_through": c["acknowledged_through"].isoformat(),
            **common,
        }
    if c["status"] == "missing":
        message = (
            f"No future cash records or coverage confirmation. The result depends on cash "
            f"movements through {req}, but nothing after {c['estimated_through'] or 'the opening date'} "
            "is recorded or confirmed. Add the missing records, confirm there are none, or "
            "acknowledge the gap."
        )
        code = "E-NO-BASELINE-DATA"
    elif c["status"] == "unverified":
        message = (
            f"Cash records are not confirmed as complete. The result depends on cash movements "
            f"through {req}; the latest entry is on {c['estimated_through'].isoformat()} "
            "(an estimate, not a confirmation). Confirm the records are complete, add the "
            "missing ones, or acknowledge the gap."
        )
        code = "E-COVERAGE-UNVERIFIED"
    else:
        message = (
            f"Cash records are confirmed only through {c['covered_through'].isoformat()}. The "
            f"result depends on cash movements through {req} ({c['gap_days']} days not covered). "
            "Add the missing records, extend the confirmation, or acknowledge the gap."
        )
        code = "E-BASELINE-COVERAGE"
    return {"code": code, "message": message + short_ack, **common}
