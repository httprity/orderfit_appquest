"""engine-0.7.0 (Phase 2): exact minimum advance, policy-aware recommendations, supplier
adjustments, P-08, hypothetical financing, combined plans and the exact cash schedule.

Every expected figure is worked out by hand in the comment next to it. The daily trough counts a
receipt from the day after it arrives (outflows come first within a day).
"""

import time
from copy import deepcopy

import pytest

from orderfit_mobile.engine import (
    Installment,
    PlanAdjustments,
    PlanInputError,
    SupplierCharge,
    analyse,
    evaluate_plan,
    minimum_advance,
)
from orderfit_mobile.engine.models import (
    AdvanceTerm,
    EngineInput,
    Extension,
    HypotheticalFinancing,
    RemainingTerm,
)

from .test_payment_plan import DAY, START, plan, raw_input

# Reference case MA1: opening 10, reserve 0, order 100, a 20 supplier cost on day 1, the rest on
# delivery (day 2), advance date = order date (day 0). Day-1 trough = 10 + A - 20 >= 0, so the
# exact minimum advance is 10, and 9 fails.


def ma1(**top):
    raw = raw_input(opening=10, cost=20, plan=plan(), **top)
    return raw


def inp(raw):
    return EngineInput.model_validate(raw)


def downside_target(raw, **stress):
    raw["owner"]["target_scenario"] = "downside"
    raw["scenarios"]["downside"] = stress
    return raw


def advance_at(amount, day=0):
    return PlanAdjustments(advance=AdvanceTerm(amount_minor=amount, date=START + day * DAY))


# --- Exact minimum advance --------------------------------------------------------------


def test_minimum_advance_boundary_is_exact_and_proven():
    m = minimum_advance(inp(ma1()))
    assert (m.status, m.method, m.monotonic, m.proven_minimum) == (
        "feasible_within_policy", "monotone_bisection", True, True,
    )
    fin = m.financial_minimum
    assert (fin.amount_minor, fin.display_bps, fin.display_bps_amount_minor) == (10, 1000, 10)
    assert (fin.date, fin.remaining_minor, fin.remaining_date) == (START, 90, START + 2 * DAY)
    assert m.one_unit_below_feasible is False
    assert (m.advance_date, m.advance_date_source) == (START, "strategy_space_lead_days")
    assert m.policy_minimum.amount_minor == 10 and m.policy_limit_minor is None
    # Zero headroom at the exact minimum: the lowest balance is the reserve.
    normal = fin.plan.scenarios[0]
    assert (normal.lowest_balance_minor, normal.headroom_minor) == (0, 0)


def test_minimum_advance_is_not_limited_to_whole_percentages():
    # 100 + A - 517 >= 0 -> A = 417 of 1003 (41.575...%). Shown as 41.58 % (rounded up), which
    # the half-up rule turns back into 417.
    raw = raw_input(opening=100, revenue=1003, cost=517, plan=plan())
    m = minimum_advance(inp(raw))
    fin = m.financial_minimum
    assert (fin.amount_minor, fin.display_bps, fin.display_bps_amount_minor) == (417, 4158, 417)
    assert m.proven_minimum
    assert evaluate_plan(inp(raw), advance_at(417)).plan_verdict == "safe"
    assert evaluate_plan(inp(raw), advance_at(416)).plan_verdict == "not_safe"


def test_minimum_advance_targets_downside_with_its_stress():
    # Downside cost overrun 10 %: the cost is 22, so A >= 12 (the advance is not delayed).
    raw = downside_target(ma1(), cost_overrun_bps=1000, deposit_follows_customer_delay=False)
    m = minimum_advance(inp(raw))
    assert (m.target_scenario, m.financial_minimum.amount_minor) == ("downside", 12)
    assert m.one_unit_below_feasible is False
    base = deepcopy(raw)
    base["owner"]["target_scenario"] = "base"
    assert minimum_advance(inp(base)).financial_minimum.amount_minor == 10


def test_minimum_advance_through_a_haircut_on_the_remaining_payment():
    # A second cost of 70 on day 3. Downside: half of the remaining payment is lost (5000 bps,
    # half up). Day-3 trough = (A - 10) + received(100 - A) - 70 = 20 - round(0.5 x (100 - A)),
    # so 100 - A <= 40: A = 60. At 59 the haircut on 41 is 21 and the trough is -1.
    raw = downside_target(ma1(), order_receipt_haircut_bps=5000)
    raw["order"]["costs"].append(
        {"id": "cost2", "date": START + 3 * DAY, "amount": 70, "kind": "production",
         "incremental": True, "deferrable": False}
    )
    m = minimum_advance(inp(raw))
    assert (m.financial_minimum.amount_minor, m.one_unit_below_feasible) == (60, False)
    assert m.proven_minimum


def test_proven_infeasible_when_the_advance_follows_the_customer_delay():
    # Downside delays the customer 5 days and the advance follows: the day-1 cost comes before
    # any advance, whatever its size (10 - 20 < 0).
    raw = downside_target(ma1(), order_receipt_delay_days=5)
    m = minimum_advance(inp(raw))
    assert (m.status, m.financial_minimum, m.proven_minimum) == ("proven_infeasible", None, False)


def test_a_later_advance_date_can_make_any_amount_insufficient():
    m = minimum_advance(inp(ma1()), advance_date=START + DAY)
    assert (m.status, m.advance_date_source) == ("proven_infeasible", "requested")
    # A larger advance is not better when it arrives later.
    assert evaluate_plan(inp(ma1()), advance_at(10)).plan_verdict == "safe"
    assert evaluate_plan(inp(ma1()), advance_at(50, day=1)).plan_verdict == "not_safe"


def test_minimum_advance_keeps_saved_terms_and_uses_the_saved_date():
    raw = raw_input(opening=10, cost=20,
                    plan=plan({"amount_minor": 5, "date": START},
                              remaining={"anchor": "delivery", "days": 3}, discount=4))
    m = minimum_advance(inp(raw))
    fin = m.financial_minimum
    # Net 96; A >= 10; the remaining 86 is still paid 3 days after delivery (day 5).
    assert (m.net_value_minor, fin.amount_minor, fin.remaining_minor) == (96, 10, 86)
    assert (fin.remaining_date, m.advance_date_source) == (START + 5 * DAY, "saved_plan")
    assert fin.plan.terms.discount_minor == 4


def test_minimum_advance_with_a_missing_cost_is_a_lower_bound():
    raw = ma1()
    raw["order"]["costs"].append(
        {"id": "freight", "date": START + DAY, "amount": None, "kind": "freight",
         "incremental": True, "deferrable": False}
    )
    m = minimum_advance(inp(raw))
    assert m.financial_minimum.amount_minor == 10
    assert (m.data_completeness, m.missing_inputs, m.minimum_is_lower_bound) == (
        "incomplete", ["cost:freight"], True,
    )


def test_minimum_advance_not_applicable_cases():
    received = raw_input(opening=10, cost=20,
                         plan=plan({"amount_minor": 5, "date": START, "status": "received"}))
    assert minimum_advance(inp(received)).reason == "ADVANCE_ALREADY_RECEIVED"
    legacy = raw_input(opening=10, cost=20)
    legacy["order"]["deposit_discount_bps_per_10pct"] = 50
    assert minimum_advance(inp(legacy)).reason == "IMPLICIT_ADVANCE_DISCOUNT"
    with pytest.raises(PlanInputError) as caught:
        minimum_advance(inp(ma1()), advance_at(10))
    assert caught.value.code == "E-ADVANCE-IS-SOLVED"


def test_legacy_terms_without_discount_are_solved_exactly():
    m = minimum_advance(inp(raw_input(opening=10, cost=20)))
    assert (m.status, m.financial_minimum.amount_minor) == ("feasible_within_policy", 10)


def test_exact_plan_and_optimizer_give_identical_figures():
    m = minimum_advance(inp(ma1()))
    exact = evaluate_plan(inp(ma1()), advance_at(m.financial_minimum.amount_minor))
    found = m.financial_minimum.plan
    assert exact.plan.scenarios == found.scenarios
    assert exact.plan.terms == found.terms
    assert exact.plan.cash_schedule == found.cash_schedule
    assert exact.plan.net_profit_minor == found.net_profit_minor


# --- Policy -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("max_bps", "limit", "status", "blockers"),
    [
        (None, None, "feasible_within_policy", []),  # no policy configured
        (0, 0, "feasible_outside_policy", ["MAX_ADVANCE"]),  # explicit 0 %
        (500, 5, "feasible_outside_policy", ["MAX_ADVANCE"]),  # below the required 10
        (1000, 10, "feasible_within_policy", []),  # equal to the required 10
    ],
)
def test_maximum_advance_policy(max_bps, limit, status, blockers):
    raw = ma1(policy={"max_advance_bps": max_bps})
    m = minimum_advance(inp(raw))
    assert (m.status, m.policy_limit_minor, m.policy_blockers) == (status, limit, blockers)
    assert m.financial_minimum.amount_minor == 10
    assert (m.policy_minimum is not None) == (status == "feasible_within_policy")


def test_reserve_buffer_raises_the_policy_minimum_only():
    # Buffer 3: floor min(0 + 3, baseline 10) = 3 -> A >= 13 within policy; 10 financially.
    m = minimum_advance(inp(ma1(policy={"reserve_buffer_minor": 3})))
    assert (m.financial_minimum.amount_minor, m.policy_minimum.amount_minor) == (10, 13)
    assert m.policy_one_unit_below_ok is False


def test_a_profit_floor_cannot_be_fixed_by_the_advance():
    raw = ma1()
    raw["owner"]["min_order_profit"] = 80  # net profit 80 is not above 80
    m = minimum_advance(inp(raw))
    assert (m.status, m.policy_blockers) == ("feasible_outside_policy", ["MIN_ORDER_PROFIT"])


def negotiable(raw, pcts=(0, 50)):
    raw["strategy_space"]["deposit_pcts"] = list(pcts)
    return raw


def test_existing_terms_violating_policy_get_an_in_policy_exact_alternative():
    # The saved 30 advance breaks a 20 % limit; 10 is enough and within it.
    raw = negotiable(raw_input(opening=10, cost=20, plan=plan({"amount_minor": 30, "date": START}),
                               policy={"max_advance_bps": 2000}))
    a = analyse(inp(raw)).assessment
    assert a.current_plan_issue == "policy_prohibited"
    assert (a.product_state, a.alternative_source) == ("Adjust", "exact_minimum_advance")
    assert a.alternative.terms.advance_minor == 10
    assert a.alternative.requires == ["CUSTOMER_TERMS_CHANGE"]
    assert a.minimum_advance.advance_date_source == "saved_plan"


def extension_case(agreed):
    raw = ma1()
    raw["strategy_space"]["extensions"] = [
        {"days": 0, "surcharge_bps": 0},
        {"days": 5, "surcharge_bps": 0, **({"agreed": True} if agreed else {})},
    ]
    return raw


def test_agreed_supplier_extension_is_an_in_policy_alternative_when_no_advance_is_offered():
    a = analyse(inp(extension_case(agreed=True))).assessment
    assert (a.product_state, a.alternative_source) == ("Adjust", "search_space")
    assert a.alternative.terms.supplier_extension_days == 5
    assert a.alternative.requires == ["SUPPLIER_AGREEMENT"] and a.alternative.eligible_to_accept
    assert not a.qualified
    # The advance is not a lever here, so the exact minimum is information only.
    assert a.minimum_advance.reason == "ADVANCE_NOT_IN_SEARCH_SPACE"


def test_unagreed_extension_is_never_a_guaranteed_solution():
    a = analyse(inp(extension_case(agreed=False))).assessment
    assert a.product_state == "Adjust" and a.qualified
    assert "SUPPLIER_AGREEMENT_NOT_CONFIRMED" in a.conditions
    assert not a.alternative.eligible_to_accept
    assert a.alternative.acceptance_blockers == ["SUPPLIER_AGREEMENT_NOT_CONFIRMED"]


def test_no_feasible_plan_within_the_supported_alternatives():
    raw = negotiable(downside_target(ma1(), order_receipt_delay_days=5))
    a = analyse(inp(raw)).assessment
    assert a.product_state == "Unsafe" and a.alternative is None
    assert a.minimum_advance.status == "proven_infeasible"


def test_existing_reserve_breach_alternative_is_qualified():
    # Reserve 50, opening 40: floor min(50, 40) = 40; 40 + A - 20 >= 40 -> A = 20.
    raw = negotiable(raw_input(opening=40, reserve=50, cost=20, plan=plan()))
    a = analyse(inp(raw)).assessment
    assert a.product_state == "Adjust" and a.alternative.terms.advance_minor == 20
    assert a.alternative.financial_risk == "existing_shortfall"
    assert a.qualified and "PRE_EXISTING_RESERVE_SHORTFALL" in a.conditions


def test_incomplete_coverage_gives_review_and_no_alternative():
    raw = negotiable(ma1())
    del raw["baseline_coverage"]
    a = analyse(inp(raw)).assessment
    assert (a.product_state, a.state_reason) == ("Review", "coverage_withheld")
    assert a.alternative is None and a.minimum_advance is None
    exact = evaluate_plan(inp(raw), advance_at(10))
    assert (exact.plan_verdict, exact.evaluation_status) == ("review", "withheld")


# --- Supplier adjustments and P-08 ------------------------------------------------------


def costs_of(evaluation, scenario="base"):
    return [(e.id, e.date, e.amount) for e in evaluation.candidate.events[scenario]
            if e.scope == "order" and e.direction == "out"]


def test_paying_a_supplier_earlier_needs_no_agreement():
    exact = evaluate_plan(inp(raw_input()), PlanAdjustments(cost_dates={"cost": START}))
    assert costs_of(exact) == [("cost", START, 20)]
    assert exact.requires == [] and exact.eligible_to_apply
    cost = exact.plan.terms.costs[0]
    assert (cost.date, cost.saved_date, cost.source_id) == (START, START + DAY, "cost")


def test_paying_a_supplier_later_needs_the_suppliers_agreement():
    # Opening 10: the cost moves after the day-2 receipt, so the plan is financially safe.
    later = PlanAdjustments(cost_dates={"cost": START + 5 * DAY})
    exact = evaluate_plan(inp(ma1()), later)
    assert exact.plan_verdict == "safe" and not exact.eligible_to_apply
    assert exact.requires == ["SUPPLIER_AGREEMENT"]
    assert "SUPPLIER_AGREEMENT_NOT_CONFIRMED" in exact.conditions
    agreed = evaluate_plan(inp(ma1()), later.model_copy(update={"supplier_agreed": True}))
    assert agreed.eligible_to_apply and agreed.acceptance_blockers == []


def test_supplier_cost_in_installments():
    # 8 on day 1 (10 - 8 = 2 >= 0) and 12 on day 4 (after the day-2 receipt).
    schedule = PlanAdjustments(cost_schedule={"cost": [
        Installment(date=START + DAY, amount_minor=8),
        Installment(date=START + 4 * DAY, amount_minor=12),
    ]}, supplier_agreed=True)
    exact = evaluate_plan(inp(ma1()), schedule)
    assert costs_of(exact) == [("cost#1", START + DAY, 8), ("cost#2", START + 4 * DAY, 12)]
    assert [c.source_id for c in exact.plan.terms.costs] == ["cost", "cost"]
    assert exact.plan_verdict == "safe" and exact.plan.net_profit_minor == 80
    with pytest.raises(PlanInputError) as caught:
        evaluate_plan(inp(ma1()), PlanAdjustments(cost_schedule={"cost": [
            Installment(date=START + DAY, amount_minor=8)]}))
    assert caught.value.code == "E-SCHEDULE-MISMATCH"


def test_explicit_supplier_charge_is_a_fixed_cost_never_overrun():
    raw = raw_input(scenarios={"downside": {"cost_overrun_bps": 1000}, "severe": {}})
    exact = evaluate_plan(inp(raw), PlanAdjustments(
        supplier_charges=[SupplierCharge(id="ext_fee", date=START + 3 * DAY, amount_minor=5)]))
    assert exact.plan.net_profit_minor == 75  # 100 - 20 - 5
    assert ("ext_fee", START + 3 * DAY, 5) in costs_of(exact, "downside")
    assert ("cost", START + DAY, 22) in costs_of(exact, "downside")  # 20 + 10 %
    assert exact.requires == ["SUPPLIER_AGREEMENT"]


def test_p08_extension_surcharge_is_not_inflated_by_a_cost_overrun():
    # Extension 3 days at 5 %: cost 20 and surcharge 1 on day 4. Downside overrun 10 %: the cost
    # is 22; the agreed surcharge stays 1 (before P-08 the merged 21 became 23).
    raw = raw_input(scenarios={"downside": {"cost_overrun_bps": 1000}, "severe": {}})
    exact = evaluate_plan(inp(raw), PlanAdjustments(
        supplier_extension=Extension(days=3, surcharge_bps=500)))
    assert costs_of(exact, "downside") == [
        ("cost", START + 4 * DAY, 22), ("cost:surcharge", START + 4 * DAY, 1),
    ]
    assert costs_of(exact, "base") == [
        ("cost", START + 4 * DAY, 20), ("cost:surcharge", START + 4 * DAY, 1),
    ]
    assert exact.plan.surcharge_minor == 1 and exact.plan.net_profit_minor == 79


def test_extension_without_charge_has_no_surcharge_event():
    exact = evaluate_plan(inp(raw_input()), PlanAdjustments(
        supplier_extension=Extension(days=3, surcharge_bps=0)))
    assert costs_of(exact) == [("cost", START + 4 * DAY, 20)]


@pytest.mark.parametrize(
    ("adjustments", "code"),
    [
        (PlanAdjustments(cost_dates={"cost": START}, cost_schedule={"cost": [
            Installment(date=START, amount_minor=20)]}), "E-AMBIGUOUS-SUPPLIER-DATE"),
        (PlanAdjustments(cost_dates={"cost": START + 3 * DAY},
                         supplier_extension=Extension(days=3, surcharge_bps=0)),
         "E-AMBIGUOUS-SUPPLIER-DATE"),
        (PlanAdjustments(supplier_charges=[SupplierCharge(id="cost", date=START,
                                                          amount_minor=1)]), "E-DUPLICATE-ID"),
        (PlanAdjustments(cost_schedule={"nope": [Installment(date=START, amount_minor=1)]}),
         "E-UNKNOWN-COST"),
    ],
)
def test_invalid_supplier_adjustments_are_rejected_not_dropped(adjustments, code):
    with pytest.raises(PlanInputError) as caught:
        evaluate_plan(inp(raw_input()), adjustments)
    assert caught.value.code == code


def test_supplier_dates_before_the_opening_balance_are_conflicts():
    # A paid or partly paid cost is not settled silently: until settlement events exist
    # (Phase 3) a payment dated before as_of is a data conflict.
    for adjustments in (
        PlanAdjustments(cost_dates={"cost": START - DAY}),
        PlanAdjustments(cost_schedule={"cost": [Installment(date=START - DAY, amount_minor=5),
                                                Installment(date=START, amount_minor=15)]}),
        PlanAdjustments(supplier_charges=[SupplierCharge(id="fee", date=START - DAY,
                                                         amount_minor=1)]),
    ):
        exact = evaluate_plan(inp(raw_input()), adjustments)
        assert exact.evaluation_status == "blocked_data_conflict"
        assert exact.findings[0]["code"] == "E-DATE-IN-PAST"


def test_p08_surcharge_follows_its_cost_through_an_order_cancellation():
    # Downside cancels the order on day 3, before the extended cost (day 4), which is avoided;
    # its surcharge shares the cost's status instead of becoming an unclassified cost.
    raw = raw_input(scenarios={"downside": {"cancellations": [{
        "id": "X", "target_scope": "order", "cancellation_date": (START + 3 * DAY).isoformat(),
        "kept_receipt_bps": 0, "advance_outcome": "retained",
        "statuses": [{"event_id": "cost", "status": "avoided"}], "flows": [],
        "unrecovered_spend": "open"}]}, "severe": {}})
    exact = evaluate_plan(inp(raw), PlanAdjustments(
        supplier_extension=Extension(days=3, surcharge_bps=500)))
    assert exact.evaluation_status == "verdict"
    assert costs_of(exact, "downside") == []


# --- Hypothetical financing -------------------------------------------------------------


def hyp(**kw):
    terms = {"principal_minor": 15, "disbursement_date": START, "repayment_date": START + 3 * DAY,
             "fee_minor": 0, "fee_timing": "paid_at_repayment", "interest_basis": "none"}
    return HypotheticalFinancing(**(terms | kw))


def financing_flows(exact):
    return [(e.kind, e.date, e.amount_minor, e.direction) for e in exact.plan.cash_schedule
            if e.provenance == "financing"]


def test_upfront_deducted_fee():
    # 15 principal, 5 fee deducted: 10 arrives on day 0 (day-1 trough 10 + 10 - 20 = 0), 15 is
    # repaid on day 3. Financing cost 5 -> net profit 80 - 5 = 75.
    exact = evaluate_plan(inp(ma1()), PlanAdjustments(hypothetical_financing=hyp(
        fee_minor=5, fee_timing="deducted_at_disbursement")))
    assert financing_flows(exact) == [
        ("loan_draw", START, 10, "in"), ("loan_repayment", START + 3 * DAY, 15, "out"),
    ]
    terms = exact.plan.terms
    assert (terms.net_disbursement_minor, terms.financing_fee_minor,
            terms.total_repayment_minor) == (10, 5, 15)
    assert (exact.plan.financing_cost_minor, exact.plan.net_profit_minor) == (5, 75)
    assert exact.plan.financial_risk == "safe"


def test_fee_rate_paid_at_disbursement():
    # 2.5 % of 1000 = 25, paid on the disbursement day: net disbursement 975.
    exact = evaluate_plan(inp(raw_input(opening=100)), PlanAdjustments(hypothetical_financing=hyp(
        principal_minor=1000, fee_minor=None, fee_bps=250, fee_timing="paid_at_disbursement")))
    assert ("loan_fee", START, 25, "out") in financing_flows(exact)
    assert exact.plan.terms.net_disbursement_minor == 975


@pytest.mark.parametrize(
    ("principal", "rate", "days", "interest"),
    [(365000, 1000, 73, 7300), (1000, 1234, 30, 10)],  # 10.142 -> 10 (half up once)
)
def test_simple_act_365_interest(principal, rate, days, interest):
    exact = evaluate_plan(inp(raw_input(opening=100)), PlanAdjustments(hypothetical_financing=hyp(
        principal_minor=principal, repayment_date=START + days * DAY,
        interest_basis="simple_act_365", interest_rate_bps=rate)))
    assert exact.plan.terms.financing_interest_minor == interest
    assert exact.plan.terms.total_repayment_minor == principal + interest
    assert exact.plan.net_profit_minor == 80 - interest


def test_repayment_shortfall_on_the_receipt_day():
    # Repaying 15 on day 2: the repayment goes out before the day-2 receipt arrives
    # (10 + 15 - 20 - 15 = -10). One day later it is safe.
    on_receipt_day = evaluate_plan(inp(ma1()), PlanAdjustments(
        hypothetical_financing=hyp(repayment_date=START + 2 * DAY, funding_status="confirmed")))
    assert on_receipt_day.plan_verdict == "not_safe"
    assert on_receipt_day.plan.scenarios[0].lowest_balance_minor == -10
    later = evaluate_plan(inp(ma1()), PlanAdjustments(
        hypothetical_financing=hyp(funding_status="confirmed")))
    assert later.plan_verdict == "safe" and later.eligible_to_apply


def test_repayment_beyond_the_original_horizon_is_included():
    exact = evaluate_plan(inp(raw_input(opening=100)), PlanAdjustments(
        hypothetical_financing=hyp(repayment_date=START + 400 * DAY)))
    assert exact.horizon_end >= START + 400 * DAY
    assert ("loan_repayment", START + 400 * DAY, 15, "out") in financing_flows(exact)


def test_hypothetical_funding_is_feasible_but_not_eligible_to_accept():
    exact = evaluate_plan(inp(ma1()), PlanAdjustments(hypothetical_financing=hyp()))
    assert exact.plan.financially_eligible and exact.plan_verdict == "safe"
    assert exact.requires == ["FUNDING_CONFIRMATION"]
    assert exact.acceptance_blockers == ["FUNDING_NOT_CONFIRMED"]
    assert not exact.eligible_to_apply and "FUNDING_NOT_CONFIRMED" in exact.conditions
    raw = ma1()
    raw["hypothetical_financing"] = hyp().model_dump(mode="json")
    a = analyse(inp(raw)).assessment
    assert a.product_state == "Safe" and a.qualified and not a.eligible_to_apply
    assert a.current_plan.terms.funding_status == "hypothetical"


def test_invalid_hypothetical_financing():
    with pytest.raises(ValueError):
        hyp(fee_minor=None)  # no fee stated
    with pytest.raises(ValueError):
        hyp(repayment_date=START)  # not after disbursement
    deducted_all = evaluate_plan(inp(ma1()), PlanAdjustments(hypothetical_financing=hyp(
        fee_minor=15, fee_timing="deducted_at_disbursement")))
    assert deducted_all.evaluation_status == "unsupported"
    early = evaluate_plan(inp(ma1()), PlanAdjustments(
        hypothetical_financing=hyp(disbursement_date=START - DAY)))
    assert early.evaluation_status == "blocked_data_conflict"
    raw = ma1(financing_offers=[{
        "offer_id": "L", "name": "L", "shape": "term_loan", "interest_bps": 0, "fee_bps": 0,
        "fee_flat": 0, "fee_at": "repayment", "lead_days": 0, "min": 10, "max": 10, "step": 1,
        "term_days": 5}])
    from orderfit_mobile.engine import PlanFinancing

    with pytest.raises(PlanInputError) as caught:
        evaluate_plan(inp(raw), PlanAdjustments(
            financing=PlanFinancing(offer_id="L", amount_minor=10), hypothetical_financing=hyp()))
    assert caught.value.code == "E-FINANCING-CONFLICT"


# --- Combined plan and exact cash schedule ----------------------------------------------


def combined():
    return PlanAdjustments(
        advance=AdvanceTerm(amount_minor=30, date=START),
        remaining=RemainingTerm(date=START + 10 * DAY),
        cost_schedule={"cost": [Installment(date=START + DAY, amount_minor=8),
                                Installment(date=START + 12 * DAY, amount_minor=12)]},
        supplier_charges=[SupplierCharge(id="fee", date=START + 12 * DAY, amount_minor=3)],
        hypothetical_financing=hyp(principal_minor=20, disbursement_date=START + DAY,
                                   repayment_date=START + 11 * DAY, fee_minor=2,
                                   fee_timing="deducted_at_disbursement",
                                   interest_basis="flat_amount", interest_minor=1),
    )


def test_combined_plan_is_evaluated_as_one_exact_plan():
    raw = ma1()
    saved = deepcopy(raw)
    exact = evaluate_plan(inp(raw), combined())
    # day 0: +30 advance; day 1: -8, +18 (20 - 2 deducted); day 10: +70; day 11: -21;
    # day 12: -15. Lowest trough 10 (day 0), final 84. Profit 100 - 23 - 3 = 74.
    assert [(e.id, e.date, e.amount_minor, e.direction, e.source_id)
            for e in exact.plan.cash_schedule] == [
        ("order_deposit", START, 30, "in", "payment_plan.advance"),
        ("cost#1", START + DAY, 8, "out", "cost"),
        ("hypothetical_financing:disbursement", START + DAY, 18, "in", "hypothetical_financing"),
        ("order_receipt_1", START + 10 * DAY, 70, "in", "payment_plan.remaining"),
        ("hypothetical_financing:interest", START + 11 * DAY, 1, "out", "hypothetical_financing"),
        ("hypothetical_financing:repayment", START + 11 * DAY, 20, "out",
         "hypothetical_financing"),
        ("cost#2", START + 12 * DAY, 12, "out", "cost"),
        ("fee", START + 12 * DAY, 3, "out", "fee"),
    ]
    normal = exact.plan.scenarios[0]
    assert (normal.lowest_balance_minor, normal.final_balance_minor) == (10, 84)
    assert exact.plan.net_profit_minor == 74
    assert exact.requires == ["CUSTOMER_TERMS_CHANGE", "SUPPLIER_AGREEMENT", "FUNDING_CONFIRMATION"]
    assert set(exact.acceptance_blockers) == {
        "SUPPLIER_AGREEMENT_NOT_CONFIRMED", "FUNDING_NOT_CONFIRMED",
    }
    assert {e.basis for e in exact.plan.cash_schedule if e.provenance == "order_plan"} == {
        "plan_change"
    }
    assert raw == saved  # the saved order is never modified


def test_cash_schedule_reconciles_with_the_daily_balances():
    raw = ma1()
    raw["baseline_events"] = [
        {"id": "rent", "date": START + 4 * DAY, "amount": 7, "direction": "out", "kind": "rent"},
    ]
    exact = evaluate_plan(inp(raw), combined())
    flows = {}
    for e in exact.plan.cash_schedule:
        flows.setdefault(e.date, []).append(e.amount_minor * (1 if e.direction == "in" else -1))
    flows.setdefault(START + 4 * DAY, []).append(-7)
    balance = raw["opening_balance"]
    for point in exact.candidate.series["base"]:
        day = flows.get(point.date, [])
        trough = balance + sum(x for x in day if x < 0)
        balance += sum(day)
        assert (point.candidate_trough, point.candidate_close) == (trough, balance), point.date
    assert exact.plan.scenarios[0].final_balance_minor == balance


def test_unsupported_combination_is_rejected_whole():
    adjustments = combined().model_copy(update={"cost_dates": {"cost": START}})
    with pytest.raises(PlanInputError):
        evaluate_plan(inp(ma1()), adjustments)


# --- Dishonour and cancellation interactions --------------------------------------------


def deposit_dishonour():
    return {"id": "DD", "mode": "not_cleared", "target_scope": "order",
            "target_event_id": "order_deposit",
            "recoveries": [{"date": (START + 30 * DAY).isoformat(), "bps_of_target": 10000,
                            "via": "direct_payment", "certainty": "expected"}],
            "charges": [], "remainder": "outstanding"}


def test_dishonoured_advance_breaks_monotonicity_and_is_scanned():
    # The saved plan has an advance (5 on day 0), so the downside dishonour has a target.
    raw = raw_input(opening=10, cost=20, plan=plan({"amount_minor": 5, "date": START}),
                    scenarios={"downside": {"dishonours": [deposit_dishonour()]}, "severe": {}})
    m = minimum_advance(inp(raw))  # target base: the dishonour is a downside what-if
    assert (m.method, m.monotonic, m.monotonicity_notes) == (
        "bounded_scan", False, ["ORDER_RECEIPT_DISHONOUR"],
    )
    assert (m.financial_minimum.amount_minor, m.proven_minimum) == (10, False)
    assert len(m.amounts_evaluated) == 101
    raw["owner"]["target_scenario"] = "downside"
    m = minimum_advance(inp(raw))
    # Downside: the advance bounces until day 30, so no amount covers the day-1 cost.
    assert m.status == "not_found_in_search_space"


def test_cancellation_scenario_is_not_assumed_monotone():
    raw = ma1(scenarios={"downside": {"cancellations": [{
        "id": "X", "target_scope": "order", "cancellation_date": (START + 5 * DAY).isoformat(),
        "kept_receipt_bps": 0, "advance_outcome": "retained", "statuses": [], "flows": [],
        "unrecovered_spend": "open"}]}, "severe": {}})
    m = minimum_advance(inp(raw))
    assert (m.method, m.monotonicity_notes) == ("bounded_scan", ["CANCELLATION_SCENARIO"])
    assert m.financial_minimum.amount_minor == 10


# --- Performance ------------------------------------------------------------------------


def large_case():
    revenue = 900_000_000_000_00  # 900 billion in major units
    raw = raw_input(opening=10_000_000_000_00, revenue=revenue, cost=500_000_000_000_00,
                    plan=plan(remaining={"anchor": "delivery", "days": 60}))
    raw["order"]["costs"][0]["date"] = START + 30 * DAY
    raw["baseline_events"] = [
        {"id": f"b{i}", "date": START + (1 + i % 300) * DAY, "amount": 1_000_000 + i,
         "direction": "out" if i % 2 else "in", "kind": "other"}
        for i in range(1500)
    ]
    raw["owner"]["target_scenario"] = "downside"
    raw["scenarios"] = {
        "downside": {"order_receipt_delay_days": 15, "ar_delay_days": 5, "cost_overrun_bps": 500,
                     "deposit_follows_customer_delay": False},
        "severe": {"order_receipt_delay_days": 45, "cost_overrun_bps": 1000},
    }
    return raw


def test_performance_of_the_exact_minimum_advance():
    raw = large_case()
    started = time.perf_counter()
    m = minimum_advance(inp(raw))
    elapsed = time.perf_counter() - started
    assert m.status == "feasible_within_policy" and m.proven_minimum
    # Bisection over 9e13 minor units: at most ceil(log2(9e13)) = 47 steps, plus the bounds,
    # the baseline and the verification.
    assert m.evaluations <= 47 + 4
    assert elapsed < 60, elapsed
    amount = m.financial_minimum.amount_minor
    assert evaluate_plan(inp(raw), advance_at(amount)).plan_verdict == "safe"
    assert evaluate_plan(inp(raw), advance_at(amount - 1)).plan_verdict == "not_safe"


def test_analyse_with_the_exact_minimum_advance_stays_fast():
    raw = negotiable(large_case(), pcts=(0, 10, 20, 30, 40, 50))
    started = time.perf_counter()
    a = analyse(inp(raw)).assessment
    elapsed = time.perf_counter() - started
    assert a.minimum_advance is not None and a.minimum_advance.proven_minimum
    assert elapsed < 120, elapsed


# --- Phase 1 review ---------------------------------------------------------------------


def test_received_advance_qualifies_the_verdict_until_a_ledger_event_confirms_it():
    raw = raw_input(opening=100, cost=20,
                    plan=plan({"amount_minor": 30, "date": START, "status": "received"}))
    a = analyse(inp(raw)).assessment
    assert a.product_state == "Safe" and a.qualified
    assert a.conditions == ["RECEIVED_ADVANCE_IN_OPENING_BALANCE"]
    exact = evaluate_plan(inp(raw))
    assert "RECEIVED_ADVANCE_IN_OPENING_BALANCE" in exact.conditions
