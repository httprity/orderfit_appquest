"""Integration helpers: required coverage, explicit terms, the result summary and the
order-fitting adapter. Expected values are worked out by hand.

Order used throughout (as in test_discovery): opening 100, reserve 0, revenue 1,000, one supplier
cost of 600 on day 1, the remaining payment on day 10. Without an advance day 1 ends at
100 - 600 = -500. An advance A paid on day 0 counts from day 1: 100 + A - 600 >= 0 needs
A >= 500.
"""

from copy import deepcopy
from datetime import timedelta

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import analyse, evaluate_plan
from orderfit_mobile.engine.fitting import FitRequest, fit_order
from orderfit_mobile.engine.integration import explicit_terms, required_coverage, summarize
from orderfit_mobile.engine.models import BusinessPolicy, EngineInput
from orderfit_mobile.engine.plan import PlanAdjustments, PlanInputError

from .test_payment_plan import START, raw_input

DAY = timedelta(days=1)


def order(cost=600, revenue=1000, **top):
    raw = raw_input(opening=100, revenue=revenue, cost=cost,
                    plan={"advance": {"amount_minor": 0},
                          "remaining": {"date": START + 10 * DAY}}, **top)
    raw["strategy_space"]["deposit_pcts"] = [0, 50]
    return raw


def engine(raw):
    return EngineInput.model_validate(raw)


# ---------------------------------------------------------------- A. required coverage


def test_required_coverage_is_the_last_order_date_and_never_set():
    raw = order()
    raw.pop("baseline_coverage")
    before = deepcopy(raw)
    req = required_coverage(engine(raw))
    # The remaining payment on day 10 is the latest date the verdict depends on.
    assert req.required_through == START + 10 * DAY
    assert req.blocking and req.status == "missing" and req.covered_through is None
    assert raw == before  # nothing was stated or acknowledged for the owner


def test_stated_coverage_does_not_move_the_requirement():
    for through, status, gap in ((START + 10 * DAY, "complete", 0),
                                 (START + 9 * DAY, "incomplete", 1)):
        raw = order(baseline_coverage={"complete_through": through})
        req = required_coverage(engine(raw))
        assert (req.required_through, req.status, req.gap_days) == (START + 10 * DAY, status, gap)
        assert req.blocking == (status != "complete")


def test_required_coverage_of_an_exact_plan_follows_its_dates():
    from orderfit_mobile.engine.models import RemainingTerm

    adj = PlanAdjustments(remaining=RemainingTerm(date=START + 20 * DAY))
    req = required_coverage(engine(order()), adj)
    assert req.scope == "plan" and req.required_through == START + 20 * DAY


def test_required_coverage_reports_a_stop_before_coverage():
    raw = order()
    raw["order"]["costs"][0]["date"] = START - 5 * DAY  # a cost before as_of is rejected
    req = required_coverage(engine(raw))
    assert req.status == "not_determined" and req.required_through is None and req.reason


# ---------------------------------------------------------------- explicit terms


def legacy(discount_rule=50):
    raw = raw_input(opening=100, revenue=1000, cost=600,
                    terms={"anchor": "order", "days": 10})
    raw["order"]["deposit_discount_bps_per_10pct"] = discount_rule
    raw["strategy_space"]["deposit_pcts"] = [0, 50]
    return raw


def test_legacy_terms_become_an_exact_plan_with_identical_saved_figures():
    converted = explicit_terms(engine(legacy()))
    assert converted.converted
    assert [n.code for n in converted.notices] == ["LEGACY_ADVANCE_DISCOUNT_RULE_NOT_APPLIED"]
    plan = converted.engine_input.order.payment_plan
    assert plan.advance.bps == 0 and (plan.remaining.anchor, plan.remaining.days) == ("order", 10)
    saved = evaluate_plan(converted.engine_input).plan
    current = analyse(engine(legacy())).assessment.current_plan
    assert saved.scenarios == current.scenarios
    assert saved.net_profit_minor == current.net_profit_minor == 400
    # Same events; only the source label differs (order.terms -> payment_plan.remaining).
    def flows(plan):
        return [(e.id, e.date, e.amount_minor, e.direction) for e in plan.cash_schedule]

    assert flows(saved) == flows(current)


def test_exact_plan_on_legacy_input_needs_explicit_terms():
    from orderfit_mobile.engine.models import AdvanceTerm

    adj = PlanAdjustments(advance=AdvanceTerm(amount_minor=500, date=START))
    with pytest.raises(PlanInputError) as exc:
        evaluate_plan(engine(legacy()), adj)
    assert exc.value.code == "E-IMPLICIT-DISCOUNT"
    plan = evaluate_plan(explicit_terms(engine(legacy())).engine_input, adj).plan
    assert plan.terms.discount_minor == 0 and plan.terms.advance_minor == 500


def test_explicit_input_is_unchanged_and_unknown_anchor_is_refused():
    same = explicit_terms(engine(order()))
    assert not same.converted and same.notices == []
    assert same.engine_input == engine(order())
    raw = legacy(0)
    raw["order"]["terms"] = {"anchor": "unknown", "days": 10}
    with pytest.raises(PlanInputError):
        explicit_terms(engine(raw))


# ---------------------------------------------------------------- B. summary


def test_safe_summary():
    s = summarize(analyse(engine(order(cost=50))))
    assert (s.status, s.status_reason, s.verdict) == ("safe", "current_plan_safe", "final")
    assert s.legacy.consistent and s.legacy.decision == "accept_as_is"
    head = s.current_plan.headline
    # 100 - 50 on day 1 is the lowest point; the floor is min(reserve 0, baseline 100) = 0.
    assert (head.lowest_cash_minor, head.above_reserve_minor, head.days_below_reserve) == (50, 50, 0)


def test_adjust_summary_recommends_the_exact_minimum_advance():
    s = summarize(analyse(engine(order())))
    assert (s.status, s.recommendation_source) == ("adjust", "exact_minimum_advance")
    assert s.recommended_plan.advance_minor == 500 and s.recommended_plan.role == "recommended"
    assert s.minimum_advance.within_policy_minor == 500 and s.minimum_advance.proven_minimum
    cur = s.current_plan.headline
    assert (cur.lowest_cash_minor, cur.extra_cash_needed_minor) == (-500, 500)
    # The grid's 50% option is the same amount, so the legacy recommendation may differ only
    # by plan id; it is reported, never shown as a second conclusion.
    assert s.legacy.decision == "accept_with_changes"
    assert set(s.legacy.differences) <= {"LEGACY_RECOMMENDATION_DIFFERS"}


def test_legacy_fragile_recommendation_is_flagged_as_a_contradiction():
    """Legacy publishes accept_with_changes for a plan that holds only in the Normal scenario;
    the target is Downside, where the advance arrives 15 days late, after the day-1 cost, so
    no advance meets the target. The summary says unsafe and names the disagreement."""
    raw = order()
    raw["owner"]["target_scenario"] = "downside"
    raw["scenarios"]["downside"] = {"order_receipt_delay_days": 15,
                                    "deposit_follows_customer_delay": True}
    result = analyse(engine(raw))
    s = summarize(result)
    assert result.decision == "accept_with_changes"
    assert (s.status, s.status_reason) == ("unsafe", "alternative_below_target")
    assert not s.legacy.consistent
    assert {"LEGACY_DECISION_DIFFERS", "LEGACY_RECOMMENDATION_DIFFERS"} <= set(s.legacy.differences)


def test_withheld_and_qualified_summaries():
    raw = order()
    raw.pop("baseline_coverage")
    withheld = summarize(analyse(engine(raw)))
    assert (withheld.status, withheld.verdict) == ("review", "withheld")
    assert withheld.coverage.blocking and withheld.coverage.required_through == START + 10 * DAY
    assert withheld.current_plan is not None  # the calculated figures stay visible
    assert withheld.messages[0].code == "E-NO-BASELINE-DATA"
    raw["baseline_coverage"] = {"gap_acknowledged_through": START + 30 * DAY}
    qualified = summarize(analyse(engine(order(cost=50) | {"baseline_coverage": {
        "gap_acknowledged_through": START + 30 * DAY}})))
    assert (qualified.status, qualified.verdict, qualified.qualified) == ("safe", "qualified", True)
    assert "COVERAGE_GAP_ACKNOWLEDGED" in qualified.conditions


def test_plan_summary_reasons():
    from orderfit_mobile.engine.models import AdvanceTerm

    unsafe = summarize(evaluate_plan(engine(order())))
    assert (unsafe.kind, unsafe.status, unsafe.status_reason) == (
        "plan_evaluation", "not_safe", "financially_unsafe")
    raw = order(policy={"max_advance_bps": 4000})
    adj = PlanAdjustments(advance=AdvanceTerm(amount_minor=500, date=START))
    policy = summarize(evaluate_plan(engine(raw), adj))
    assert (policy.status, policy.status_reason) == ("not_safe", "policy_prohibited")
    assert policy.current_plan.policy_violations[0]["rule"] == "MAX_ADVANCE"
    assert policy.current_plan.headline.lowest_cash_minor == 0  # 100 + 500 - 600


# ---------------------------------------------------------------- C. fitting adapter


def test_preview_exact_amount_and_percentage():
    ei = engine(order())
    before = ei.model_dump()
    ok = fit_order(ei, FitRequest(advance={"amount_minor": 500, "date": START}))
    short = fit_order(ei, FitRequest(advance={"amount_minor": 499, "date": START}))
    pct = fit_order(ei, FitRequest(advance={"bps": 5000, "date": START}))
    assert ok.result.status == "safe" and short.result.status == "not_safe"
    assert pct.result.current_plan.advance_minor == 500  # 50% of 1,000
    assert pct.result.current_plan.remaining_minor == 500
    assert ok.saved.status == "not_safe"  # the saved terms, evaluated exactly
    base = next(c for c in ok.comparisons if c.scenario == "base")
    assert (base.saved_lowest_cash_minor, base.plan_lowest_cash_minor,
            base.lowest_cash_change_minor) == (-500, 0, 500)
    assert ok.discovery is None  # nothing is searched in a preview
    assert ei.model_dump() == before  # saved terms untouched


def test_preview_default_advance_date_is_reported():
    out = fit_order(engine(order()), FitRequest(advance={"bps": 5000}))
    # deposit_lead_days is 0 in this input: the order date.
    assert out.result.current_plan.advance_date == START
    assert "ADVANCE_DATE_ASSUMED" in [n.code for n in out.notices]


def test_minimum_advance_within_and_outside_policy():
    within = fit_order(engine(order()), FitRequest(mode="minimum_advance", advance_date=START))
    assert within.result_role == "minimum_within_policy"
    assert within.minimum_advance.within_policy_minor == 500
    assert within.result.status == "safe" and within.result.current_plan.advance_minor == 500
    outside = fit_order(engine(order()), FitRequest(mode="minimum_advance", advance_date=START),
                        policy=BusinessPolicy(max_advance_bps=4000))
    assert outside.result_role == "minimum_outside_policy"
    assert outside.minimum_advance.status == "feasible_outside_policy"
    assert outside.minimum_advance.financial_minor == 500
    assert outside.minimum_advance.within_policy_minor is None
    assert outside.result.status == "not_safe"
    assert "POLICY_MAX_ADVANCE" in outside.result.eligibility_reasons


def test_supplier_date_and_hypothetical_financing_preview():
    later = fit_order(engine(order()), FitRequest(cost_dates={"cost": START + 10 * DAY}))
    # The cost moves to day 10, the day the 1,000 arrives (outflows first): 100 - 600 = -500
    # intraday, so it is still unsafe; it needs the supplier's agreement.
    assert later.result.status == "not_safe"
    assert later.result.current_plan.requires == ["SUPPLIER_AGREEMENT"]
    loan = {"principal_minor": 600, "disbursement_date": START, "repayment_date": START + 11 * DAY,
            "fee_minor": 0, "fee_timing": "paid_at_repayment", "interest_basis": "none"}
    funded = fit_order(engine(order()), FitRequest(hypothetical_financing=loan))
    plan = funded.result.current_plan
    assert plan.financing_kind == "hypothetical" and plan.total_repayment_minor == 600
    assert "FUNDING_NOT_CONFIRMED" in plan.acceptance_blockers
    assert not funded.result.eligible_to_apply


def test_policy_conflict_and_request_validation():
    with pytest.raises(PlanInputError):
        fit_order(engine(order(policy={"max_advance_bps": 4000})), FitRequest(),
                  policy=BusinessPolicy(max_advance_bps=3000))
    with pytest.raises(ValidationError):
        FitRequest(mode="minimum_advance", advance={"amount_minor": 1})
    with pytest.raises(ValidationError):
        FitRequest(mode="recommend")
    with pytest.raises(ValidationError):
        FitRequest(advance={"amount_minor": 1, "bps": 1})


def test_recommend_is_bounded_and_only_on_request():
    from orderfit_mobile.engine.discover import PlanAlternatives, SupplierOption
    from orderfit_mobile.engine.models import Extension

    alts = PlanAlternatives(
        supplier_options=[
            SupplierOption(id="ext", extension=Extension(days=12, surcharge_bps=100), agreed=True),
            SupplierOption(id="ext2", extension=Extension(days=20, surcharge_bps=200)),
        ],
        max_combinations=2,  # 3 combinations: no change, ext, ext2
    )
    out = fit_order(engine(order()), FitRequest(mode="recommend", alternatives=alts))
    assert out.result is None and out.discovery is not None
    assert out.discovery.combinations_evaluated == 2 and not out.discovery.search_complete
    assert any(x.startswith("COMBINATION_LIMIT") for x in out.discovery.limitations)
