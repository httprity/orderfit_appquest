"""Separated financial status (engine-0.6.0).

The cash simulation, its metrics and the legacy ``decision`` are unchanged. This module reads
them and reports, separately:

- financial risk of a plan in the target scenario (and every scenario up to it);
- policy compliance (each violated rule named, with its limit and the actual value);
- financial eligibility to apply, with reason codes;
- evaluation status, data completeness and coverage status;
- the product state Safe / Adjust / Review / Unsafe and why.

Rules (approved product decisions Q1-Q4):

- Safe: complete information, a verdict that is not withheld, the current plan financially
  feasible in every scenario up to the target scenario, and every configured policy met. If the
  business is already below its reserve without the order (and the order does not deepen it), or
  the coverage gap was acknowledged, Safe is qualified and the conditions are listed.
- Adjust: the current plan is not Safe and a concrete alternative from the evaluated search space
  is feasible up to the target scenario and meets every policy.
- Review: missing inputs, a withheld or unresolved verdict, a data conflict, an unsupported input
  or an analysis limit. A shortfall already established is still reported (``known_shortfall``);
  with a missing cost it is a lower bound (costs only take cash away).
- Unsafe: the current plan cannot be recommended and no acceptable alternative was found in the
  evaluated search space. ``alternatives_status`` says whether alternatives exist outside policy.
  Infeasibility is proven only within ``search_space``.
"""

from __future__ import annotations

from orderfit_mobile.engine.exposure import assumed_exposure_costs
from orderfit_mobile.engine.rank import priority_key
from orderfit_mobile.engine.terms import (
    deposit_levers,
    net_value,
    payment_plan,
    saved_advance,
)
from orderfit_mobile.engine.utilities import d

SCENARIOS = ("base", "downside", "severe")
LABELS = {"base": "Normal", "downside": "Downside", "severe": "Severe"}
LEVEL = {"base": 1, "downside": 2, "severe": 3}
STRESS_DEFAULTS = {
    "order_receipt_delay_days": 0,
    "ar_delay_days": 0,
    "cost_overrun_bps": 0,
    "order_receipt_haircut_bps": 0,
    "deposit_follows_customer_delay": True,
}
VERDICTS = {"accept_as_is", "accept_with_changes", "decline_or_renegotiate"}
NON_VERDICT = {
    "needs_input": ("needs_input", "unresolved_input"),
    "blocked_data_conflict": ("blocked_data_conflict", "data_conflict"),
    "unsupported_escalate": ("unsupported", "unsupported"),
    "analysis_limit": ("analysis_limit", "analysis_limit"),
}


def missing_costs(case: dict) -> list[str]:
    return [
        f"cost:{c['id']}"
        for c in case["order"]["costs"]
        if c.get("incremental", True) and c.get("amount") is None
    ]


def buffer_of(case: dict) -> int | None:
    return (case.get("policy") or {}).get("reserve_buffer_minor")


def target_scenarios(case: dict) -> list[str]:
    need = LEVEL[case["owner"].get("target_scenario", "downside")]
    return [s for s in SCENARIOS if LEVEL[s] <= need]


def scenario_views(case: dict, row: dict, baseline_row: dict) -> list[dict]:
    buffer = buffer_of(case)
    views = []
    for name in SCENARIOS:
        m, b = row["scen"][name], baseline_row["scen"][name]
        sc = case["scenarios"].get(name, {}) if name != "base" else {}
        views.append(
            {
                "scenario": name,
                "label": LABELS[name],
                "stress": {k: sc.get(k, v) for k, v in STRESS_DEFAULTS.items()},
                "stress_source": sc.get("source") if name != "base" else "no stress applied",
                "order_feasible": m["feasible"],
                "reserve_protected": m["absolute_gap_vs_reserve"] == 0,
                "pre_existing_shortfall": b["absolute_gap_vs_reserve"] > 0,
                "lowest_balance_minor": m["lowest_balance"],
                "lowest_date": m["lowest_date"],
                "headroom_minor": m["headroom"],
                "buffer_minor": buffer,
                "headroom_above_buffer_minor": m["headroom"] - buffer
                if buffer is not None
                else None,
                "first_shortfall_date": m["first_shortfall_date"],
                "first_order_caused_shortfall_date": m["first_violation_date"],
                "order_caused_shortfall_days": m["order_caused_violation_days"],
                "max_funding_gap_minor": m["max_funding_gap"],
                "absolute_gap_minor": m["absolute_gap_vs_reserve"],
                "final_balance_minor": m["final_balance"],
            }
        )
    return views


def advance_of(case: dict, row: dict) -> tuple[int, int | None, str]:
    """(amount, bps as supplied or None, status) of the plan's customer advance."""
    st = row["strategy"]
    deposit = next(
        (e for e in row["scen"]["base"]["_events"] if e.kind == "order_deposit" and e.scope == "order"),
        None,
    )
    if payment_plan(case) is None:
        return (deposit.amount if deposit else 0), st.deposit_pct * 100, (
            "planned" if st.deposit_pct else "none"
        )
    if st.deposit_pct:
        return deposit.amount, st.deposit_pct * 100, "planned"
    amount, _, status = saved_advance(case)
    if amount == 0:
        return 0, payment_plan(case)["advance"].get("bps"), "none"
    return amount, payment_plan(case)["advance"].get("bps"), status


def buffer_breach(case: dict, row: dict, baseline_row: dict) -> int | None:
    """Lowest trough that falls into the configured buffer in a target scenario, or None.
    Baseline-relative like the reserve rule: an order is not blamed for a buffer the business
    is already below without it."""
    buffer = buffer_of(case)
    if not buffer:
        return None
    floor_hit = None
    for name in target_scenarios(case):
        series = row["scen"][name]["_series"]
        base_series = baseline_row["scen"][name]["_series"]
        for day, (trough, _) in series.items():
            floor = min(case["reserve"] + buffer, base_series[day][0])
            if trough < floor and (floor_hit is None or trough < floor_hit):
                floor_hit = trough
    return floor_hit


def funding_status(case: dict, st) -> str:
    """none, hypothetical or confirmed: whether a plan's financing has confirmed funds."""
    if st.kind == "decline":
        return "none"
    if st.offer_id:
        offer = next(o for o in case["financing_offers"] if o["offer_id"] == st.offer_id)
        return "confirmed" if offer.get("funding_confirmed") else "hypothetical"
    hyp = case.get("hypothetical_financing")
    if hyp:
        return hyp.get("funding_status", "hypothetical")
    return "none"


def strategy_requirements(case: dict, row: dict) -> tuple[list[str], list[str], set[str]]:
    """(requires, acceptance blockers, changed source ids) of a search plan."""
    st = row["strategy"]
    requires, blockers, changed = [], [], set()
    if st.deposit_pct:
        requires.append("CUSTOMER_TERMS_CHANGE")
        changed |= {"order_deposit", "order_receipt_1"}
    if st.ext_days:
        requires.append("SUPPLIER_AGREEMENT")
        ext = next(
            (e for e in case["strategy_space"]["extensions"] if e["days"] == st.ext_days), {}
        )
        if not ext.get("agreed"):
            blockers.append("SUPPLIER_AGREEMENT_NOT_CONFIRMED")
        changed |= {c["id"] for c in case["order"]["costs"] if c.get("deferrable")}
    if funding_status(case, st) == "hypothetical":
        requires.append("FUNDING_CONFIRMATION")
        blockers.append("FUNDING_NOT_CONFIRMED")
    return requires, blockers, changed


REQUIREMENTS = ["CUSTOMER_TERMS_CHANGE", "SUPPLIER_AGREEMENT", "FUNDING_CONFIRMATION"]
BLOCKERS = ["SUPPLIER_AGREEMENT_NOT_CONFIRMED", "FUNDING_NOT_CONFIRMED"]


def policy_violations(case: dict, row: dict, baseline_row: dict) -> list[dict]:
    out = []
    owner = case["owner"]
    policy = case.get("policy") or {}
    st = row["strategy"]
    max_bps = policy.get("max_advance_bps")
    if max_bps is not None:
        amount, bps, status = advance_of(case, row)
        if status == "planned":
            if payment_plan(case) is None:
                net = row["revenue_net"]
                exceeds = bps > max_bps
            else:
                net, _ = net_value(case)
                exceeds = amount * 10000 > max_bps * net  # exact: no rounded percentage
            if exceeds:
                out.append(
                    {
                        "rule": "MAX_ADVANCE",
                        "message": f"The advance is above the business limit of {max_bps / 100:g}% "
                        "of the order value.",
                        "limit": (max_bps * net) // 10000,
                        "actual": amount,
                        "unit": "minor",
                    }
                )
    buffer = policy.get("reserve_buffer_minor")
    if buffer:
        floor_hit = buffer_breach(case, row, baseline_row)
        if floor_hit is not None:
            out.append(
                {
                    "rule": "RESERVE_BUFFER",
                    "message": "Cash falls into the extra buffer the business keeps above its reserve.",
                    "limit": case["reserve"] + buffer,
                    "actual": floor_hit,
                    "unit": "minor",
                }
            )
    if st.kind != "decline" and row["net_profit"] <= owner.get("min_order_profit", 0):
        out.append(
            {
                "rule": "MIN_ORDER_PROFIT",
                "message": "The order's net profit is not above the business minimum.",
                "limit": owner.get("min_order_profit", 0),
                "actual": row["net_profit"],
                "unit": "minor",
            }
        )
    cap = owner.get("max_financing_cost")
    if cap is not None:
        cost = max(m["financing_cost"] for m in row["scen"].values())
        if cost > cap:
            out.append(
                {
                    "rule": "MAX_FINANCING_COST",
                    "message": "The financing cost is above the business limit.",
                    "limit": cap,
                    "actual": cost,
                    "unit": "minor",
                }
            )
    ext_cap = owner.get("max_supplier_extension_days")
    if ext_cap is not None and st.ext_days > ext_cap:
        out.append(
            {
                "rule": "MAX_SUPPLIER_EXTENSION",
                "message": "The supplier payment is later than the business allows.",
                "limit": ext_cap,
                "actual": st.ext_days,
                "unit": "days",
            }
        )
    return out


def financing_terms(case: dict, row: dict) -> dict:
    st = row["strategy"]
    events = [e for e in row["scen"]["base"]["_events"] if e.scope == "financing"]
    kind = "offer" if st.offer_id else (
        "hypothetical" if case.get("hypothetical_financing") and st.kind != "decline" else "none"
    )
    draw = next((e for e in events if e.kind == "loan_draw"), None)
    repay = next((e for e in events if e.kind == "loan_repayment"), None)
    deducted = row["scen"]["base"]["_meta"].get("deducted_fee", 0)
    fees = sum(e.amount for e in events if e.kind == "loan_fee") + deducted
    interest = sum(e.amount for e in events if e.kind == "loan_interest")
    paid_at_draw = sum(
        e.amount for e in events if draw and e.direction == "out" and e.date == draw.date
    )
    return {
        "financing_kind": kind,
        "funding_status": funding_status(case, st) if kind != "none" else "none",
        "disbursement_date": draw.date if draw else None,
        "net_disbursement_minor": draw.amount - paid_at_draw if draw else 0,
        "financing_fee_minor": fees,
        "financing_interest_minor": interest,
        "total_repayment_minor": sum(
            e.amount for e in events if repay and e.direction == "out" and e.date == repay.date
        ),
        "repayment_date": repay.date if repay else None,
    }


def cost_source(cost_id: str) -> str:
    """The saved cost a plan line comes from: an installment ``id#k`` comes from ``id``."""
    return cost_id.split("#", 1)[0]


def plan_terms(case: dict, row: dict, saved_cost_dates: dict | None = None) -> dict:
    st = row["strategy"]
    events = [e for e in row["scen"]["base"]["_events"] if e.scope == "order"]
    receipt = next((e for e in events if e.id == "order_receipt_1"), None)
    amount, bps, status = advance_of(case, row)
    if payment_plan(case) is None:
        discount = row["concession"]
        advance_date = next((e.date for e in events if e.kind == "order_deposit"), None)
    else:
        _, discount = net_value(case)
        advance_date = (
            next((e.date for e in events if e.kind == "order_deposit"), None)
            if status == "planned"
            else saved_advance(case)[1]
        )
    by_id = {e.id: e for e in events}
    costs = []
    for c in case["order"]["costs"]:
        event = by_id.get(c["id"])
        source = cost_source(c["id"])
        if saved_cost_dates is None:
            saved = d(c["date"])
        else:
            saved = saved_cost_dates.get(source)
            saved = d(saved) if saved else None
        costs.append(
            {
                "id": c["id"],
                "kind": c["kind"],
                "status": "missing"
                if c.get("amount") is None
                else ("zero" if c["amount"] == 0 else "known"),
                "amount_minor": event.amount if event else c.get("amount"),
                "date": event.date if event else d(c["date"]),
                "incremental": c.get("incremental", True),
                "source_id": source,
                "saved_date": saved,
            }
        )
    return {
        "order_value_minor": case["order"]["revenue"],
        "discount_minor": discount,
        "net_value_minor": case["order"]["revenue"] - discount,
        "advance_minor": amount,
        "advance_bps": bps,
        "advance_date": advance_date if status != "none" else None,
        "advance_status": status,
        "remaining_minor": receipt.amount if receipt else 0,
        "remaining_date": receipt.date if receipt else None,
        "supplier_extension_days": st.ext_days,
        "supplier_surcharge_bps": st.ext_surcharge_bps,
        "financing_offer_id": st.offer_id,
        "financing_minor": st.loan_minor,
        "costs": costs,
        **financing_terms(case, row),
    }


def event_source(case: dict, row: dict, e, changed: set[str]) -> tuple[str, str]:
    """(source id, basis) of one plan cash event."""
    st = row["strategy"]
    if e.scope == "financing":
        if st.offer_id:
            return st.offer_id, "financing_terms"
        return case["hypothetical_financing"]["id"], "hypothetical_financing"
    explicit = payment_plan(case) is not None
    if e.id == "order_deposit":
        source = "payment_plan.advance" if explicit else "strategy.advance"
    elif e.id.startswith("order_receipt"):
        source = "payment_plan.remaining" if explicit else "order.terms"
    else:
        source = cost_source(e.id.removesuffix(":surcharge"))
    changed_here = e.id in changed or source in changed or e.id.endswith(":surcharge")
    return source, "plan_change" if changed_here else "saved_terms"


def cash_schedule(case: dict, row: dict, changed: set[str] | None = None) -> list[dict]:
    """The plan's dated cash movements in the Normal scenario. Opening balance + baseline +
    this schedule reproduces the plan's daily balances exactly."""
    events = [e for e in row["scen"]["base"]["_events"] if e.scope in ("order", "financing")]
    events.sort(key=lambda e: (e.date, 0 if e.direction == "out" else 1, e.id))
    out = []
    for e in events:
        if e.amount <= 0:
            continue
        source, basis = event_source(case, row, e, changed or set())
        out.append(
            {
                "id": e.id,
                "date": e.date,
                "amount_minor": e.amount,
                "direction": e.direction,
                "kind": e.kind,
                "certainty": e.certainty,
                "provenance": "order_plan" if e.scope == "order" else "financing",
                "source_id": source,
                "basis": basis,
            }
        )
    return out


def plan_assessment(case: dict, row: dict, baseline_row: dict, extra: dict | None = None) -> dict:
    """``extra`` (exact plans): ``plan_id``, ``requires``, ``blockers``, ``changed`` source ids
    and ``saved_cost_dates`` (the saved order's cost dates)."""
    extra = extra or {}
    requires, blockers, changed = strategy_requirements(case, row)
    requires = sorted(set(requires) | set(extra.get("requires", [])), key=REQUIREMENTS.index)
    blockers = sorted(set(blockers) | set(extra.get("blockers", [])), key=BLOCKERS.index)
    changed = changed | set(extra.get("changed", ()))
    views = scenario_views(case, row, baseline_row)
    target = case["owner"].get("target_scenario", "downside")
    checked = [v for v in views if v["scenario"] in target_scenarios(case)]
    meets = row["resilience"] >= LEVEL[target]
    if not meets:
        risk = "unsafe"
    elif not all(v["reserve_protected"] for v in checked):
        risk = "existing_shortfall"
    else:
        risk = "safe"
    violations = policy_violations(case, row, baseline_row)
    reasons = ([] if meets else ["FINANCIALLY_INFEASIBLE"]) + [
        f"POLICY_{v['rule']}" for v in violations
    ]
    return {
        "plan_id": extra.get("plan_id", row["strategy"].id),
        "terms": plan_terms(case, row, extra.get("saved_cost_dates")),
        "target_scenario": target,
        "financial_risk": risk,
        "resilience": row["resilience"],
        "scenarios": views,
        "net_profit_minor": row["net_profit"],
        "profit_before_financing_minor": row["profit_before_financing"],
        "financing_cost_minor": row["financing_cost"],
        "concession_minor": row["concession"],
        "surcharge_minor": row["surcharge"],
        "revenue_net_minor": row["revenue_net"],
        "policy_compliant": not violations,
        "policy_violations": violations,
        "financially_eligible": not reasons,
        "eligibility_reasons": reasons,
        "cash_schedule": cash_schedule(case, row, changed),
        "requires": requires,
        "acceptance_blockers": blockers,
        "eligible_to_accept": not reasons and not blockers,
    }


def search_space(case: dict, plans_evaluated: int) -> dict:
    space = case["strategy_space"]
    return {
        "advance_pcts": deposit_levers(case),
        "supplier_extension_days": [e["days"] for e in space["extensions"]],
        "offer_ids": list(space.get("offer_ids", [])),
        "plans_evaluated": plans_evaluated,
    }


def without_plan(case: dict, decision: str) -> dict:
    """Assessment for an analysis that stopped before any plan was evaluated."""
    evaluation, reason = NON_VERDICT[decision]
    missing = missing_costs(case) if "order" in case else []
    if missing and decision == "needs_input":
        reason = "missing_input"
    return {
        "product_state": "Review",
        "state_reason": reason,
        "qualified": False,
        "conditions": [],
        "evaluation_status": evaluation,
        "data_completeness": "incomplete" if missing else "complete",
        "missing_inputs": missing,
        "coverage_status": None,
        "current_plan_issue": None,
        "alternatives_status": "not_searched",
        "known_shortfall": False,
        "shortfall_is_lower_bound": False,
        "eligible_to_apply": False,
        "eligibility_reasons": ["EVALUATION_NOT_FINAL"],
        "current_plan": None,
        "alternative": None,
        "outside_policy_plan_ids": [],
        "below_target_plan_ids": [],
        "search_space": None,
    }


def gate_state(case: dict, out: dict) -> tuple[str, str | None, list[str]]:
    """(evaluation status, review reason or None, gate eligibility reasons)."""
    missing = missing_costs(case)
    withheld = out.get("decision_status") == "withheld"
    reasons = []
    if missing:
        reasons.append("DATA_INCOMPLETE")
    if out.get("coverage", {}).get("blocking"):
        reasons.append("COVERAGE_WITHHELD")
    if withheld:
        reason = "missing_input" if missing else "coverage_withheld"
        return "withheld", reason, reasons + ["EVALUATION_NOT_FINAL"]
    if out["decision"] not in VERDICTS:
        evaluation, reason = NON_VERDICT[out["decision"]]
        return evaluation, reason, reasons + ["EVALUATION_NOT_FINAL"]
    return "verdict", None, reasons


def base_conditions(case: dict, coverage: dict) -> list[str]:
    """Conditions every verdict on this input carries."""
    conditions = []
    if coverage.get("status") == "acknowledged_gap":
        conditions.append("COVERAGE_GAP_ACKNOWLEDGED")
    plan = payment_plan(case)
    if plan is not None and plan["advance"].get("status") == "received":
        # The legacy received-advance shorthand is taken as already in the opening balance; no
        # transaction confirms it. engine-0.8.0: linked ``received`` payments are reconciled
        # (opening balance or a baseline posted transaction) and carry no such condition.
        conditions.append("RECEIVED_ADVANCE_IN_OPENING_BALANCE")
    if assumed_exposure_costs(case):
        # engine-0.8.0: a cost whose overrun exposure is unknown was stressed as variable.
        conditions.append("COST_OVERRUN_EXPOSURE_ASSUMED")
    return conditions


def plan_conditions(plan: dict) -> list[str]:
    out = []
    if plan["financial_risk"] == "existing_shortfall":
        out.append("PRE_EXISTING_RESERVE_SHORTFALL")
    return out + list(plan["acceptance_blockers"])


def build_assessment(case: dict, out: dict, results: list[dict]) -> dict:
    """Assessment of a completed search (``results`` are every evaluated plan, ``decline`` first
    or anywhere). Uses the calculated rows; the published decision only decides Review.

    engine-0.7.0: when the current plan is not Safe, the exact minimum advance (``fit.py``) is
    computed. An in-policy minimum advance is the preferred alternative: it changes only the
    customer's advance and is not limited to the search grid. Otherwise search plans are taken in
    priority order, plans that need no unconfirmed supplier agreement or funding first."""
    baseline_row = next(r for r in results if r["strategy"].kind == "decline")
    current_row = next((r for r in results if r["strategy"].id == "accept_as_is"), None)
    plans = [r for r in results if r["strategy"].kind != "decline"]
    current = plan_assessment(case, current_row, baseline_row) if current_row else None
    evaluation, review_reason, gate_reasons = gate_state(case, out)
    missing = missing_costs(case)
    coverage = out.get("coverage") or {}
    conditions = base_conditions(case, coverage)
    result = {
        "qualified": False,
        "conditions": conditions,
        "evaluation_status": evaluation,
        "data_completeness": "incomplete" if missing else "complete",
        "missing_inputs": missing,
        "coverage_status": coverage.get("status"),
        "known_shortfall": bool(current and current["financial_risk"] == "unsafe"),
        "shortfall_is_lower_bound": bool(
            missing and current and current["financial_risk"] == "unsafe"
        ),
        "current_plan": current,
        "alternative": None,
        "outside_policy_plan_ids": [],
        "below_target_plan_ids": [],
        "search_space": search_space(case, len(plans)),
        "alternative_source": None,
        "minimum_advance": None,
    }
    current_ok = bool(current and current["financially_eligible"])
    if current is None:
        result["current_plan_issue"] = None
    elif current_ok:
        result["current_plan_issue"] = "none"
    elif current["financial_risk"] != "unsafe":
        result["current_plan_issue"] = "policy_prohibited"
    elif current["resilience"] >= 1:
        result["current_plan_issue"] = "below_target"  # holds in Normal, not in the target
    else:
        result["current_plan_issue"] = "financially_unsafe"
    blockers = current["acceptance_blockers"] if current else []
    result["eligible_to_apply"] = current_ok and not gate_reasons and not blockers
    result["eligibility_reasons"] = (
        gate_reasons + (current["eligibility_reasons"] if current else []) + list(blockers)
    )
    if review_reason is not None:
        result.update(
            product_state="Review", state_reason=review_reason, alternatives_status="not_searched"
        )
        return result
    if current_ok:
        conditions += plan_conditions(current)
        result.update(
            product_state="Safe",
            state_reason="current_plan_safe",
            alternatives_status="not_needed",
            qualified=bool(conditions),
        )
        return result
    from orderfit_mobile.engine.fit import minimum_advance_case  # noqa: PLC0415 (cycle)

    target_level = LEVEL[case["owner"].get("target_scenario", "downside")]
    fit = minimum_advance_case(case, current_row["strategy"] if current_row else None)
    # The advance is negotiable only when the search space offers an advance lever; otherwise
    # the minimum advance is information ("what would have to change"), not an alternative.
    negotiable = any(deposit_levers(case))
    if not negotiable and fit["reason"] is None:
        fit["reason"] = "ADVANCE_NOT_IN_SEARCH_SPACE"
    result["minimum_advance"] = fit
    outside, below = [], []
    if negotiable and fit["status"] == "feasible_within_policy" and fit["policy_minimum"]:
        result["alternative"] = fit["policy_minimum"]["plan"]
        # A scanned amount is the smallest found, not a proven minimum (engine-0.8.0).
        result["alternative_source"] = (
            "exact_minimum_advance" if fit["result_kind"] == "exact_minimum" else "advance_scan"
        )
    elif negotiable and fit["status"] == "feasible_outside_policy" and fit["financial_minimum"]:
        outside.append(fit["financial_minimum"]["plan"]["plan_id"])
    if result["alternative"] is None:
        ordered = sorted(
            (r for r in plans if r is not current_row),
            key=lambda r: (
                len(strategy_requirements(case, r)[1]),
                priority_key(r, case, r["resilience"] >= target_level),
            ),
        )
        for row in ordered:
            if row["resilience"] < target_level:
                if row["resilience"] >= 1 and not policy_violations(case, row, baseline_row):
                    below.append(row["strategy"].id)
                continue
            assessed = plan_assessment(case, row, baseline_row)
            if assessed["financially_eligible"]:
                result["alternative"] = assessed
                result["alternative_source"] = "search_space"
                break
            outside.append(row["strategy"].id)
    result["outside_policy_plan_ids"] = outside[:10]
    result["below_target_plan_ids"] = below[:10]
    if result["alternative"] is not None:
        conditions += plan_conditions(result["alternative"])
        result.update(
            product_state="Adjust",
            state_reason="feasible_alternative_in_policy",
            alternatives_status="in_policy_found",
            qualified=bool(conditions),
        )
        return result
    if outside:
        reason, status = "solution_outside_policy", "outside_policy_only"
    elif below:
        reason, status = "alternative_below_target", "below_target_only"
    elif result["current_plan_issue"] == "policy_prohibited":
        reason, status = "policy_prohibited_no_alternative", "none_found"
    else:
        reason, status = "financially_unsafe_no_alternative", "none_found"
    result.update(product_state="Unsafe", state_reason=reason, alternatives_status=status)
    return result
