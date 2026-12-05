"""Exact minimum customer advance (engine-0.7.0).

The smallest advance, in minor units, that makes a plan feasible in every scenario up to the
owner's target scenario (default Downside), with every other saved term and date unchanged.
Every candidate amount is evaluated by the one deterministic pipeline (``evaluate``); nothing
here re-implements a cash formula.

Monotonicity (why bisection is valid when it is used)
----------------------------------------------------
Hold everything except the advance A fixed. In each scenario the order contributes an advance
event A on day D_s and a remaining event (net - A) on day R_s, with D_s <= R_s (enforced: an
advance after the remaining payment is a data conflict; a customer delay moves the remaining
payment, and the advance too when it follows the delay, so the order is kept). The daily trough
counts a receipt from the day after it arrives (outflows come first within a day), so

    trough_t(A) = C_t + A * [D_s < t] + received(net - A) * [R_s < t]

where C_t does not depend on A and received(x) is x minus the scenario's haircut on the remaining
payment (``x - round_half_up(x * h)``; the haircut never applies to the advance). For
D_s < t <= R_s the trough grows with A. For t > R_s it is ``A + received(net - A)``, which also
never decreases with A because ``x - received(x)`` never decreases with x. Before D_s it does not
depend on A. Zero-amount events are dropped, which changes nothing in this formula. The
feasibility floor ``min(reserve, baseline trough)`` and the buffer floor do not depend on A
either, so "feasible in a scenario" and "within the buffer" are monotone in A, and so is their
conjunction across scenarios. Profit, financing cost and the extension do not depend on A on an
explicit payment plan (no discount is derived from the advance).

This argument fails when a cheque dishonour targets an order receipt (removing the advance makes
a larger advance worse) and is not established for a cancellation of the order under evaluation
(refunds can depend on the advance received). Then the amounts are scanned on a bounded set,
the result is labelled ``smallest_found_in_scan`` and neither minimality nor infeasibility is
claimed.

Audit (engine-0.8.0), each item checked against the formula above:

- Same-day advance and remaining payment (D_s = R_s): both count from the next day; the sum
  ``A + received(net - A)`` is non-decreasing. Holds.
- Intraday ordering: outflows before inflows on every day, independent of A. Holds.
- Opening balance and cash on hand: constants in C_t. Holds.
- Received and partially received payments (linked ``received``): a constant already in the
  opening balance or in the baseline; the advance is solved on [0, net - received] and the
  remaining payment is ``net - received - A``. Holds with ``net`` replaced by the open amount.
  The legacy received-advance status makes the advance not applicable.
- Stress-adjusted dates: the remaining payment moves by the customer delay; the advance moves
  too when it follows the delay, so D_s <= R_s is kept either way. Confirmed events never move.
  Holds.
- Remaining-payment haircut: applies to the remaining payment only and ``x - received(x)`` is
  non-decreasing. Holds.
- Reserve and buffer floors: ``min(reserve, baseline trough)`` and the buffer do not depend on
  A. Holds.
- Financing: offer draws and hypothetical financing have fixed amounts and dates. Holds.
- Coverage: the complete horizon is computed once and used for every amount; coverage status
  decides publication, not feasibility. Holds.
- Cancellation of a baseline (accepted) order and dishonour of a baseline receipt: they change
  only baseline events, which do not depend on A. Holds.
- Cancellation of the order under evaluation and dishonour of an order receipt: not
  established; bounded scan.

When bisection is used, the result is re-evaluated independently (fresh caches and its own
complete horizon) at the minimum and one minor unit below it; a feasible amount one unit below
would contradict the proof and raises instead of being reported.
"""

from __future__ import annotations

import json
from datetime import timedelta

from orderfit_mobile.engine.cancellation import all_cancellations
from orderfit_mobile.engine.dishonour import all_dishonours
from orderfit_mobile.engine.evaluation import evaluate, target_level
from orderfit_mobile.engine.horizon import horizon_end
from orderfit_mobile.engine.models import Strategy
from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.status import (
    buffer_breach,
    missing_costs,
    plan_assessment,
    policy_violations,
)
from orderfit_mobile.engine.terms import final_receipt_date, payment_plan, received_total
from orderfit_mobile.engine.utilities import d
from orderfit_mobile.engine.validation import plan_date_problems

STATIC_RULES = ("MIN_ORDER_PROFIT", "MAX_FINANCING_COST", "MAX_SUPPLIER_EXTENSION")
BOUNDED_SCAN_PCTS = range(0, 101)


class NotApplicable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def as_plan_case(case: dict) -> dict:
    """A copy of the case with explicit payment terms. Legacy single-receipt terms become
    ``remaining = anchor + days`` with a zero advance; a discount derived from the advance has no
    exact-amount meaning, so such an input is not applicable."""
    out = json.loads(json.dumps({k: v for k, v in case.items() if not k.startswith("_")},
                                default=str))
    order = out["order"]
    if order.get("payment_plan") is None:
        if order.get("deposit_discount_bps") or order.get("deposit_discount_bps_per_10pct"):
            raise NotApplicable("IMPLICIT_ADVANCE_DISCOUNT")
        terms = order["terms"]
        if terms.get("anchor") not in ("order", "invoice", "delivery"):
            raise NotApplicable("UNKNOWN_REMAINING_ANCHOR")
        order["payment_plan"] = {
            "advance": {"bps": 0},
            "remaining": {"anchor": terms["anchor"], "days": terms["days"]},
        }
        order.pop("terms", None)
    return out


def advance_date(case: dict, requested=None):
    """(date, source) of the advance whose amount is solved for."""
    if requested is not None:
        return d(requested), "requested"
    adv = payment_plan(case)["advance"]
    if adv.get("date"):
        return d(adv["date"]), "saved_plan"
    order_date = case["order"]["anchor_dates"].get("order")
    if order_date:
        lead = case["strategy_space"]["deposit_lead_days"]
        return d(order_date) + timedelta(days=lead), "strategy_space_lead_days"
    return None, None


def with_advance(case: dict, amount: int, when) -> dict:
    out = dict(case)
    order = dict(case["order"])
    plan = dict(order["payment_plan"])
    plan["advance"] = {"amount_minor": amount, "date": when.isoformat(), "status": "planned"}
    order["payment_plan"] = plan
    out["order"] = order
    return out


def relaxed(case: dict) -> dict:
    """Simulation copy: terms outside the owner's search caps are evaluated and reported as
    policy violations instead of being skipped."""
    out = dict(case)
    out["owner"] = {**case["owner"], "max_supplier_extension_days": None}
    return out


def monotonicity_notes(case: dict) -> list[str]:
    """Reasons monotonicity in the advance is NOT established (empty: established)."""
    notes = []
    if any(x.get("target_scope") == "order" for _, _, x in all_dishonours(case)):
        notes.append("ORDER_RECEIPT_DISHONOUR")
    if any(x["target_scope"] == "order" for _, _, x in all_cancellations(case)):
        notes.append("CANCELLATION_SCENARIO")
    return notes


def display(amount: int, net: int) -> tuple[int, int]:
    """(percentage in bps rounded up, the amount that percentage gives with the half-up rule)."""
    bps = -(-amount * 10000 // net)
    return bps, apply_bps(net, bps)


def _result(status, reason=None, **fields):
    base = {
        "status": status,
        "reason": reason,
        "method": "none",
        "monotonic": False,
        "monotonicity_notes": [],
        "proven_minimum": False,
        "target_scenario": "downside",
        "net_value_minor": 0,
        "advance_date": None,
        "advance_date_source": None,
        "policy_limit_minor": None,
        "policy_blockers": [],
        "financial_minimum": None,
        "policy_minimum": None,
        "one_unit_below_feasible": None,
        "policy_one_unit_below_ok": None,
        "evaluations": 0,
        "amounts_evaluated": [],
        "data_completeness": "complete",
        "missing_inputs": [],
        "minimum_is_lower_bound": False,
    }
    base.update(fields)
    return base


def minimum_advance_case(case: dict, strategy: Strategy | None = None, requested_date=None,
                         extra: dict | None = None) -> dict:
    """Minimum advance for ``case`` (a validated, admitted input dict) under ``strategy`` (its
    extension and financing; the advance lever must be 0). Returns a ``MinimumAdvance`` dict."""
    strategy = strategy or Strategy("plan")
    target = case["owner"].get("target_scenario", "downside")
    missing = missing_costs(case)
    common = {
        "target_scenario": target,
        "data_completeness": "incomplete" if missing else "complete",
        "missing_inputs": missing,
    }
    if strategy.deposit_pct:
        return _result("not_applicable", "ADVANCE_LEVER_IN_STRATEGY", **common)
    try:
        plan_case = as_plan_case(case)
    except NotApplicable as exc:
        return _result("not_applicable", exc.reason, **common)
    plan = payment_plan(plan_case)
    if plan["advance"].get("status") == "received":
        return _result("not_applicable", "ADVANCE_ALREADY_RECEIVED", **common)
    net = plan_case["order"]["revenue"] - plan.get("discount_minor", 0)
    received = received_total(plan_case)
    open_net = net - received  # what is still to be paid: advance + remaining
    when, source = advance_date(plan_case, requested_date)
    common.update(net_value_minor=net, advance_date=when, advance_date_source=source,
                  received_minor=received)
    if open_net == 0:
        return _result("not_applicable", "NOTHING_LEFT_TO_PAY", **common)
    if when is None:
        return _result("review", "E-MISSING-ADVANCE-DATE", **common)
    probe = with_advance(plan_case, 1, when)
    problems = plan_date_problems(probe, final_receipt_date(probe), d(case["as_of"]))
    if problems:
        return _result("review", problems[0]["code"], **common)

    sim = relaxed(plan_case)
    horizon = horizon_end(with_advance(sim, 1, when))
    cache: dict = {}
    rows: dict[int, dict | None] = {}

    def variant(amount):
        out = with_advance(sim, amount, when)
        out["_horizon"] = horizon
        return out

    baseline_row = evaluate(variant(0), Strategy(kind="decline"), cache, False)

    def row_for(amount):
        if amount not in rows:
            rows[amount] = evaluate(variant(amount), strategy, cache, False)
        return rows[amount]

    need = target_level(case)
    policy_case_of = lambda amount: with_advance(plan_case, amount, when)  # noqa: E731

    def financial_ok(amount):
        row = row_for(amount)
        return row is not None and row["resilience"] >= need

    def buffer_ok(amount):
        return buffer_breach(policy_case_of(amount), row_for(amount), baseline_row) is None

    def lowest(predicate, lo, hi):
        while lo < hi:
            mid = (lo + hi) // 2
            if predicate(mid):
                hi = mid
            else:
                lo = mid + 1
        return lo

    max_bps = (case.get("policy") or {}).get("max_advance_bps")
    limit = None if max_bps is None else max_bps * net // 10000
    notes = monotonicity_notes(case)
    monotonic = not notes
    fin_min = pol_min = None
    if monotonic:
        method = "monotone_bisection"
        if financial_ok(0):
            fin_min = 0
        elif financial_ok(open_net):
            fin_min = lowest(financial_ok, 1, open_net)
        if fin_min is not None:
            both = lambda a: financial_ok(a) and buffer_ok(a)  # noqa: E731
            if both(fin_min):
                pol_min = fin_min
            elif both(open_net):
                pol_min = lowest(both, fin_min + 1, open_net)
        evaluated = []
    else:
        method = "bounded_scan"
        evaluated = sorted(
            {a for a in (apply_bps(net, pct * 100) for pct in BOUNDED_SCAN_PCTS) if a <= open_net}
            | {open_net}
        )
        feasible = [a for a in evaluated if financial_ok(a)]
        fin_min = feasible[0] if feasible else None
        pol_min = next((a for a in feasible if buffer_ok(a)), None)

    blockers = []
    if fin_min is None:
        status = "proven_infeasible" if monotonic else "not_found_in_search_space"
    else:
        static = [
            v["rule"]
            for v in policy_violations(policy_case_of(fin_min), row_for(fin_min), baseline_row)
            if v["rule"] in STATIC_RULES
        ]
        blockers += static
        if pol_min is None:
            blockers.append("RESERVE_BUFFER")
        elif limit is not None and pol_min > limit:
            blockers.append("MAX_ADVANCE")
        status = "feasible_outside_policy" if blockers else "feasible_within_policy"

    def option(amount):
        row = row_for(amount)
        policy_case = policy_case_of(amount)
        saved = plan["advance"]
        saved_amount = saved.get("amount_minor")
        if saved_amount is None:
            saved_amount = apply_bps(net, saved.get("bps") or 0)
        changed = amount != saved_amount or (amount and saved.get("date") != when.isoformat())
        more = extra or {}
        assessed = plan_assessment(
            policy_case,
            row,
            baseline_row,
            {
                # A scanned amount is not called exact (engine-0.8.0).
                "plan_id": f"{'exact' if monotonic else 'scanned'}_advance_{amount}",
                "requires": (["CUSTOMER_TERMS_CHANGE"] if changed else [])
                + list(more.get("requires", [])),
                "blockers": list(more.get("blockers", [])),
                "changed": ({"order_deposit", "order_receipt_1"} if changed else set())
                | set(more.get("changed", ())),
                "saved_cost_dates": more.get("saved_cost_dates"),
            },
        )
        bps, bps_amount = display(amount, net)
        return {
            "amount_minor": amount,
            "display_bps": bps,
            "display_bps_amount_minor": bps_amount,
            "date": when if amount else None,
            "remaining_minor": open_net - amount,
            "remaining_date": final_receipt_date(policy_case) if open_net - amount else None,
            "plan": assessed,
        }

    below_fin = below_pol = None
    proven = False
    if monotonic and fin_min is not None:
        below_fin = verify_feasible(sim, when, fin_min - 1, strategy, need) if fin_min else None
        if not verify_feasible(sim, when, fin_min, strategy, need):
            raise RuntimeError("the minimum advance was not reproduced by an independent run")
        if below_fin:
            raise RuntimeError("an advance one unit below the bisected minimum is feasible")
        proven = fin_min == 0 or below_fin is False
        if pol_min is not None and pol_min > 0:
            below_pol = financial_ok(pol_min - 1) and buffer_ok(pol_min - 1)
    return _result(
        status,
        None,
        method=method,
        monotonic=monotonic,
        monotonicity_notes=notes,
        proven_minimum=proven,
        result_kind=(
            "none" if fin_min is None
            else "exact_minimum" if proven
            else "smallest_found_in_scan"
        ),
        policy_limit_minor=limit,
        policy_blockers=blockers,
        financial_minimum=option(fin_min) if fin_min is not None else None,
        policy_minimum=option(pol_min) if status == "feasible_within_policy" else None,
        one_unit_below_feasible=below_fin,
        policy_one_unit_below_ok=below_pol,
        evaluations=len(rows) + 1,
        amounts_evaluated=evaluated,
        minimum_is_lower_bound=bool(missing),
        **common,
    )


def verify_feasible(sim: dict, when, amount: int, strategy: Strategy, need: int) -> bool:
    """Independent re-evaluation: fresh caches and the variant's own complete horizon."""
    case = with_advance(sim, amount, when)
    case.pop("_horizon", None)
    row = evaluate(case, strategy, {}, False)
    return row is not None and row["resilience"] >= need
