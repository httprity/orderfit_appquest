"""engine-0.6.0 (Phase 1): explicit payment terms, missing vs zero costs, business policy,
separated status outputs and the exact-plan evaluator.

Independent expected values: every figure below is worked out by hand from the stated input,
not read back from the engine.
"""

from copy import deepcopy
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import (
    ENGINE_VERSION,
    PlanAdjustments,
    PlanFinancing,
    PlanInputError,
    analyse,
    evaluate_plan,
)
from orderfit_mobile.engine.models import AdvanceTerm, EngineInput, Extension

from .coverage_assumption import RECORDS_CONFIRMED
from .reference_adapter import fixture_input, load

START = date(2026, 11, 2)
DAY = timedelta(days=1)


def raw_input(*, opening=100, reserve=0, revenue=100, cost=20, plan=None, terms=None, **top):
    """One order: a cost on day 1, delivery on day 2. ``plan`` replaces the legacy terms."""
    order = {
        "revenue": revenue,
        "anchor_dates": {"order": START, "invoice": START, "delivery": START + 2 * DAY},
        "costs": [
            {
                "id": "cost",
                "date": START + DAY,
                "amount": cost,
                "kind": "supplier_payment",
                "incremental": True,
                "deferrable": True,
            }
        ],
    }
    if plan is not None:
        order["payment_plan"] = plan
    else:
        order["terms"] = terms or {"anchor": "delivery", "days": 0}
    raw = {
        "as_of": START,
        "currency": "BDT",
        "opening_balance": opening,
        "reserve": reserve,
        "baseline_events": [],
        "baseline_coverage": dict(RECORDS_CONFIRMED),  # P-06 test assumption
        "order": order,
        "owner": {
            "priorities": ["profit", "independence_any", "simplicity"],
            "min_order_profit": 0,
            "max_financing_cost": None,
            "target_scenario": "base",
            "close_call_bps": 200,
        },
        "financing_offers": [],
        "strategy_space": {
            "deposit_pcts": [0],
            "deposit_lead_days": 0,
            "extensions": [{"days": 0, "surcharge_bps": 0}],
            "offer_ids": [],
        },
        "scenarios": {"downside": {}, "severe": {}},
        "scan_days": 2,
    }
    raw.update(top)
    return raw


def plan(advance=None, remaining=None, discount=0):
    out = {
        "advance": advance if advance is not None else {"bps": 0},
        "remaining": remaining if remaining is not None else {"anchor": "delivery", "days": 0},
    }
    if discount:
        out["discount_minor"] = discount
    return out


def run(raw):
    return analyse(EngineInput.model_validate(raw))


def schedule(result):
    """[(id, date, amount, direction)] of the current plan's order receipts and costs."""
    return [
        (e.id, e.date, e.amount_minor, e.direction)
        for e in result.assessment.current_plan.cash_schedule
    ]


# --- Explicit payment terms -------------------------------------------------------------


def test_explicit_amount_advance_and_remaining_on_delivery():
    r = run(raw_input(plan=plan({"amount_minor": 30, "date": START})))
    assert r.calculator_version == ENGINE_VERSION == "engine-0.8.0"
    assert schedule(r) == [
        ("order_deposit", START, 30, "in"),
        ("cost", START + DAY, 20, "out"),
        ("order_receipt_1", START + 2 * DAY, 70, "in"),
    ]
    terms = r.assessment.current_plan.terms
    assert (terms.advance_minor, terms.remaining_minor, terms.net_value_minor) == (30, 70, 100)
    assert terms.advance_status == "planned" and terms.advance_bps is None


@pytest.mark.parametrize(
    ("revenue", "bps", "advance"),
    [
        (1001, 1250, 125),  # 125.125 -> 125
        (1004, 1250, 126),  # 125.5 -> 126 (half up)
        (1003, 1250, 125),  # 125.375 -> 125
        (999, 3333, 333),  # 332.9667 -> 333
        (7, 5000, 4),  # 3.5 -> 4
    ],
)
def test_percentage_advance_rounds_half_up_and_reconciles_exactly(revenue, bps, advance):
    r = run(raw_input(revenue=revenue, plan=plan({"bps": bps, "date": START})))
    terms = r.assessment.current_plan.terms
    assert terms.advance_minor == advance
    assert terms.remaining_minor == revenue - advance
    assert terms.advance_minor + terms.remaining_minor == revenue
    assert terms.advance_bps == bps


def test_zero_percent_advance_creates_no_zero_event():
    r = run(raw_input(plan=plan({"bps": 0})))
    ids = [event[0] for event in schedule(r)]
    assert "order_deposit" not in ids
    assert r.assessment.current_plan.terms.advance_status == "none"
    assert r.assessment.current_plan.terms.advance_date is None


def test_hundred_percent_advance_creates_no_zero_remaining_event():
    r = run(raw_input(plan=plan({"bps": 10000, "date": START})))
    assert schedule(r) == [
        ("order_deposit", START, 100, "in"),
        ("cost", START + DAY, 20, "out"),
    ]
    assert r.assessment.current_plan.terms.remaining_minor == 0
    assert r.assessment.current_plan.terms.remaining_date is None


def test_exact_full_amount_advance_equals_hundred_percent():
    by_amount = run(raw_input(plan=plan({"amount_minor": 100, "date": START})))
    by_bps = run(raw_input(plan=plan({"bps": 10000, "date": START})))
    assert schedule(by_amount) == schedule(by_bps)


def test_agreed_discount_reduces_net_value_and_percentage_base():
    r = run(raw_input(plan=plan({"bps": 5000, "date": START}, discount=10)))
    terms = r.assessment.current_plan.terms
    assert (terms.net_value_minor, terms.discount_minor) == (90, 10)
    assert (terms.advance_minor, terms.remaining_minor) == (45, 45)
    assert r.assessment.current_plan.revenue_net_minor == 90


def test_remaining_on_an_explicit_date():
    r = run(raw_input(plan=plan(remaining={"date": START + 10 * DAY})))
    assert schedule(r)[-1] == ("order_receipt_1", START + 10 * DAY, 100, "in")


def test_remaining_n_days_after_delivery():
    r = run(raw_input(plan=plan(remaining={"anchor": "delivery", "days": 30})))
    assert schedule(r)[-1] == ("order_receipt_1", START + 32 * DAY, 100, "in")
    # The complete horizon reaches the last order event; nothing is truncated.
    assert r.horizon_end >= START + 32 * DAY


def test_received_advance_adds_no_cash_event_and_cannot_be_renegotiated():
    raw = raw_input(plan=plan({"amount_minor": 40, "date": START, "status": "received"}))
    raw["strategy_space"]["deposit_pcts"] = [0, 50]
    r = run(raw)
    assert schedule(r) == [
        ("cost", START + DAY, 20, "out"),
        ("order_receipt_1", START + 2 * DAY, 60, "in"),
    ]
    terms = r.assessment.current_plan.terms
    assert (terms.advance_minor, terms.advance_status, terms.advance_date) == (40, "received", START)
    assert r.assessment.search_space.advance_pcts == [0]
    assert r.assessment.current_plan.net_profit_minor == 80


@pytest.mark.parametrize(
    "advance",
    [
        {"amount_minor": 10, "bps": 1000, "date": START},  # both forms
        {"date": START},  # neither
        {"amount_minor": 10},  # non-zero advance without a date
        {"amount_minor": 0, "status": "received"},  # received without a date
    ],
)
def test_invalid_advance_is_rejected(advance):
    with pytest.raises(ValidationError):
        EngineInput.model_validate(raw_input(plan=plan(advance)))


@pytest.mark.parametrize(
    "remaining",
    [
        {"date": START, "anchor": "delivery", "days": 0},  # both forms
        {"anchor": "delivery"},  # anchor without days
        {"days": 7},  # days without anchor: never assumed
    ],
)
def test_invalid_remaining_is_rejected(remaining):
    with pytest.raises(ValidationError):
        EngineInput.model_validate(raw_input(plan=plan(remaining=remaining)))


def test_advance_above_net_value_is_rejected():
    with pytest.raises(ValidationError):
        EngineInput.model_validate(raw_input(plan=plan({"amount_minor": 91, "date": START}, discount=10)))


def test_terms_and_payment_plan_are_exclusive():
    both = raw_input(plan=plan())
    both["order"]["terms"] = {"anchor": "delivery", "days": 0}
    neither = raw_input()
    del neither["order"]["terms"]
    for raw in (both, neither):
        with pytest.raises(ValidationError):
            EngineInput.model_validate(raw)


def test_payment_plan_never_derives_a_discount_from_the_advance():
    raw = raw_input(plan=plan({"bps": 3000, "date": START}))
    raw["order"]["deposit_discount_bps_per_10pct"] = 50
    with pytest.raises(ValidationError):
        EngineInput.model_validate(raw)


@pytest.mark.parametrize(
    ("advance", "remaining", "code"),
    [
        ({"amount_minor": 10, "date": START - DAY}, None, "E-DATE-IN-PAST"),
        ({"amount_minor": 10, "date": START + 5 * DAY}, {"date": START + 3 * DAY},
         "E-ADVANCE-AFTER-REMAINING"),
        ({"amount_minor": 10, "date": START + 3 * DAY}, {"date": START + 9 * DAY},
         "E-ADVANCE-AFTER-DELIVERY"),
        ({"amount_minor": 10, "date": START + DAY, "status": "received"}, None,
         "E-ADVANCE-RECEIVED-IN-FUTURE"),
        (None, {"date": START - DAY}, "E-DATE-IN-PAST"),
    ],
)
def test_conflicting_plan_dates_block_the_verdict(advance, remaining, code):
    r = run(raw_input(plan=plan(advance, remaining)))
    assert r.decision == "blocked_data_conflict"
    assert code in [e["code"] for e in r.diagnostics["escalations"]]
    assert r.assessment.product_state == "Review"
    assert r.assessment.state_reason == "data_conflict"


def test_missing_remaining_anchor_date_needs_input_and_is_never_assumed():
    raw = raw_input(plan=plan(remaining={"anchor": "delivery", "days": 7}))
    raw["order"]["anchor_dates"]["delivery"] = None
    r = run(raw)
    assert r.decision == "needs_input"
    assert r.assessment.product_state == "Review"


def test_advance_lever_uses_the_saved_advance_date():
    raw = raw_input(opening=10, plan=plan({"amount_minor": 0}, remaining={"anchor": "delivery", "days": 0}))
    raw["order"]["payment_plan"]["advance"] = {"bps": 1000, "date": START}
    raw["strategy_space"]["deposit_pcts"] = [0, 50]
    r = run(raw)
    dep50 = next(c for c in r.catalogue if c.strategy.deposit_pct == 50)
    deposit = next(e for e in dep50.events["base"] if e.kind == "order_deposit")
    assert (deposit.date, deposit.amount) == (START, 50)


# --- Missing versus zero costs ----------------------------------------------------------


def test_zero_cost_is_known_and_adds_no_event():
    r = run(raw_input(cost=0))
    cost = r.assessment.current_plan.terms.costs[0]
    assert (cost.status, cost.amount_minor) == ("zero", 0)
    assert "cost" not in [event[0] for event in schedule(r)]
    assert r.assessment.data_completeness == "complete"
    assert r.assessment.product_state == "Safe"


def test_missing_cost_withholds_the_verdict_and_is_listed():
    r = run(raw_input(cost=None))
    a = r.assessment
    assert r.decision == "needs_input"
    assert r.diagnostics["escalations"][0]["code"] == "E-MISSING-COST"
    assert (a.product_state, a.state_reason) == ("Review", "missing_input")
    assert (a.data_completeness, a.missing_inputs) == ("incomplete", ["cost:cost"])
    assert a.current_plan.terms.costs[0].status == "missing"
    assert not a.eligible_to_apply and "DATA_INCOMPLETE" in a.eligibility_reasons


def test_missing_cost_keeps_a_known_shortfall_as_a_lower_bound():
    raw = raw_input(opening=10, cost=20)
    raw["order"]["costs"].append(
        {"id": "freight", "date": START + DAY, "amount": None, "kind": "freight",
         "incremental": True, "deferrable": False}
    )
    a = run(raw).assessment
    assert a.product_state == "Review"
    assert a.known_shortfall and a.shortfall_is_lower_bound


# --- Business policy --------------------------------------------------------------------


def test_no_policy_is_not_a_zero_limit():
    advance = {"amount_minor": 30, "date": START}
    unset = run(raw_input(plan=plan(advance))).assessment
    zero = run(raw_input(plan=plan(advance), policy={"max_advance_bps": 0})).assessment
    assert unset.product_state == "Safe" and unset.current_plan.policy_compliant
    assert [v.rule for v in zero.current_plan.policy_violations] == ["MAX_ADVANCE"]
    assert zero.current_plan_issue == "policy_prohibited"
    assert not zero.eligible_to_apply and "POLICY_MAX_ADVANCE" in zero.eligibility_reasons
    assert zero.product_state == "Unsafe"
    assert zero.state_reason == "policy_prohibited_no_alternative"


def test_zero_advance_meets_an_explicit_zero_limit():
    a = run(raw_input(plan=plan(), policy={"max_advance_bps": 0})).assessment
    assert a.current_plan.policy_compliant and a.product_state == "Safe"


@pytest.mark.parametrize(("amount", "compliant"), [(125, True), (126, False)])
def test_max_advance_is_compared_exactly(amount, compliant):
    raw = raw_input(revenue=1000, plan=plan({"amount_minor": amount, "date": START}),
                    policy={"max_advance_bps": 1250})
    current = run(raw).assessment.current_plan
    assert current.policy_compliant is compliant
    if not compliant:
        violation = current.policy_violations[0]
        assert (violation.limit, violation.actual, violation.unit) == (125, 126, "minor")


def test_zero_headroom_is_protected_and_reported_exactly():
    a = run(raw_input(opening=20, cost=20)).assessment
    normal = a.current_plan.scenarios[0]
    assert (normal.label, normal.headroom_minor, normal.reserve_protected) == ("Normal", 0, True)
    assert normal.buffer_minor is None and normal.headroom_above_buffer_minor is None
    assert a.product_state == "Safe"


def test_reserve_buffer_is_an_explicit_policy_not_a_default():
    a = run(raw_input(opening=20, cost=20, policy={"reserve_buffer_minor": 5})).assessment
    normal = a.current_plan.scenarios[0]
    assert (normal.buffer_minor, normal.headroom_above_buffer_minor) == (5, -5)
    violation = a.current_plan.policy_violations[0]
    assert (violation.rule, violation.limit, violation.actual) == ("RESERVE_BUFFER", 5, 0)
    assert a.current_plan.financial_risk == "safe"  # the reserve itself is protected
    assert a.product_state == "Unsafe" and a.current_plan_issue == "policy_prohibited"


def test_stress_assumptions_and_source_are_reported():
    raw = raw_input(scenarios={
        "downside": {"order_receipt_delay_days": 5, "source": "business setting v1"},
        "severe": {"cost_overrun_bps": 1000},
    })
    views = {v.scenario: v for v in run(raw).assessment.current_plan.scenarios}
    assert views["downside"].stress["order_receipt_delay_days"] == 5
    assert views["downside"].stress_source == "business setting v1"
    assert views["severe"].stress["cost_overrun_bps"] == 1000
    assert views["severe"].stress_source is None
    assert views["base"].stress_source == "no stress applied"


# --- Product states ---------------------------------------------------------------------


def shortfall_case(**policy):
    """Opening 10 and a cost of 20 before the receipt: as offered the order breaches the
    reserve; a 50% advance on the order date covers it."""
    raw = raw_input(opening=10, cost=20, plan=plan())
    raw["strategy_space"]["deposit_pcts"] = [0, 50]
    if policy:
        raw["policy"] = policy
    return raw


def test_adjust_needs_a_concrete_feasible_alternative_in_policy():
    a = run(shortfall_case()).assessment
    assert a.current_plan.financial_risk == "unsafe"
    assert a.current_plan_issue == "financially_unsafe"
    assert (a.product_state, a.state_reason) == ("Adjust", "feasible_alternative_in_policy")
    # engine-0.7.0: the exact minimum advance (10 = 10 - 20 + A >= 0 on day 1), not the 50 % grid
    # point, is the alternative.
    assert a.alternative_source == "exact_minimum_advance"
    assert a.alternative.plan_id == "exact_advance_10"
    assert a.alternative.terms.advance_minor == 10
    assert a.known_shortfall and not a.eligible_to_apply


def test_only_solution_outside_policy_is_unsafe_and_named():
    # A 5 % limit allows 5; the exact minimum is 10 and the grid offers 50 %.
    a = run(shortfall_case(max_advance_bps=500)).assessment
    assert (a.product_state, a.state_reason) == ("Unsafe", "solution_outside_policy")
    assert a.alternatives_status == "outside_policy_only"
    assert a.alternative is None
    assert a.outside_policy_plan_ids[:2] == ["exact_advance_10", "dep50"]
    assert a.minimum_advance.policy_blockers == ["MAX_ADVANCE"]


def test_no_alternative_in_the_search_space_is_unsafe_within_that_space():
    raw = shortfall_case()
    raw["strategy_space"]["deposit_pcts"] = [0]
    a = run(raw).assessment
    assert (a.product_state, a.state_reason) == ("Unsafe", "financially_unsafe_no_alternative")
    assert a.alternatives_status == "none_found"
    assert a.search_space.advance_pcts == [0] and a.search_space.plans_evaluated == 1


def test_existing_reserve_breach_is_never_an_unconditional_safe():
    # Reserve 50, opening 40: below the reserve without the order. A 20 advance keeps the
    # order from deepening it (lowest 40 = baseline), but the reserve is not protected.
    a = run(raw_input(opening=40, reserve=50, cost=20,
                      plan=plan({"amount_minor": 20, "date": START}))).assessment
    assert a.current_plan.financial_risk == "existing_shortfall"
    assert a.product_state == "Safe" and a.qualified
    assert "PRE_EXISTING_RESERVE_SHORTFALL" in a.conditions
    assert a.current_plan.scenarios[0].pre_existing_shortfall


def test_profitable_but_unsafe_and_feasible_but_loss_making_are_distinct():
    unsafe = run(raw_input(opening=10, cost=20)).assessment
    assert unsafe.current_plan.net_profit_minor == 80
    assert unsafe.current_plan.financial_risk == "unsafe"
    loss = run(raw_input(opening=200, cost=120)).assessment
    assert loss.current_plan.financial_risk == "safe"
    assert [v.rule for v in loss.current_plan.policy_violations] == ["MIN_ORDER_PROFIT"]
    assert loss.product_state == "Unsafe"


# --- Exact-plan evaluator ---------------------------------------------------------------


def test_evaluate_plan_without_changes_matches_the_search_as_offered():
    inp = EngineInput.model_validate(shortfall_case())
    result, exact = analyse(inp), evaluate_plan(inp)
    as_offered = next(c for c in result.catalogue if c.strategy.id == exact.candidate.strategy.id)
    assert exact.candidate.model_dump(exclude={"rank"}) == as_offered.model_dump(exclude={"rank"})
    assert exact.input_hash == exact.base_input_hash == result.input_hash
    assert exact.plan_verdict == "not_safe" and not exact.eligible_to_apply
    assert exact.plan.model_dump() == result.assessment.current_plan.model_dump()


def test_evaluate_plan_does_not_optimise_the_requested_terms():
    inp = EngineInput.model_validate(shortfall_case(max_advance_bps=3000))
    adj = PlanAdjustments(advance=AdvanceTerm(bps=5000, date=START))
    exact = evaluate_plan(inp, adj)
    assert exact.plan.terms.advance_minor == 50  # exactly as requested, outside policy
    assert exact.plan.financial_risk == "safe"
    assert [v.rule for v in exact.plan.policy_violations] == ["MAX_ADVANCE"]
    assert exact.plan_verdict == "not_safe" and not exact.eligible_to_apply
    assert exact.evaluated_input.order.payment_plan.advance.bps == 5000
    assert exact.input_hash != exact.base_input_hash


@pytest.mark.parametrize("label", ["OF-04", "OF-05", "PX-01", "RINA"])
def test_same_plan_has_identical_metrics_from_either_entry_point(label):
    inp = fixture_input(load(label))
    assert not inp.order.deposit_discount_bps and not inp.order.deposit_discount_bps_per_10pct
    order_date = inp.order.anchor_dates["order"]
    lead = inp.strategy_space.deposit_lead_days
    checked = 0
    for c in analyse(inp).catalogue:
        st = c.strategy
        if st.kind == "decline":
            continue
        adj = PlanAdjustments(
            advance=AdvanceTerm(bps=st.deposit_pct * 100, date=order_date + timedelta(days=lead))
            if st.deposit_pct
            else AdvanceTerm(bps=0),
            supplier_extension=Extension(days=st.ext_days, surcharge_bps=st.ext_surcharge_bps)
            if st.ext_days
            else None,
            financing=PlanFinancing(offer_id=st.offer_id, amount_minor=st.loan_minor)
            if st.offer_id
            else None,
        )
        exact = evaluate_plan(inp, adj)
        assert exact.candidate.model_dump(exclude={"rank", "strategy"}) == c.model_dump(
            exclude={"rank", "strategy"}
        ), st.id
        checked += 1
    assert checked > 0


def test_evaluate_plan_keeps_every_unstated_saved_parameter():
    raw = raw_input(plan=plan({"amount_minor": 30, "date": START},
                              remaining={"anchor": "delivery", "days": 15}, discount=5))
    exact = evaluate_plan(EngineInput.model_validate(raw),
                          PlanAdjustments(advance=AdvanceTerm(amount_minor=40, date=START)))
    terms = exact.plan.terms
    assert (terms.advance_minor, terms.discount_minor, terms.remaining_minor) == (40, 5, 55)
    assert terms.remaining_date == START + 17 * DAY


def test_evaluate_plan_converts_legacy_terms_without_assuming_dates():
    exact = evaluate_plan(
        EngineInput.model_validate(raw_input(terms={"anchor": "delivery", "days": 30})),
        PlanAdjustments(advance=AdvanceTerm(amount_minor=25, date=START)),
    )
    assert exact.plan.terms.remaining_date == START + 32 * DAY
    assert exact.evaluated_input.order.payment_plan.remaining.days == 30


def test_supplier_extension_outside_the_owner_cap_is_simulated_and_reported():
    raw = raw_input()
    raw["owner"]["max_supplier_extension_days"] = 5
    exact = evaluate_plan(
        EngineInput.model_validate(raw),
        PlanAdjustments(supplier_extension=Extension(days=10, surcharge_bps=0)),
    )
    cost = next(c for c in exact.plan.terms.costs if c.id == "cost")
    assert cost.date == START + 11 * DAY
    assert [v.rule for v in exact.plan.policy_violations] == ["MAX_SUPPLIER_EXTENSION"]
    assert exact.plan_verdict == "not_safe"


@pytest.mark.parametrize(
    ("adjustments", "code"),
    [
        (PlanAdjustments(cost_dates={"nope": START}), "E-UNKNOWN-COST"),
        (PlanAdjustments(financing=PlanFinancing(offer_id="nope", amount_minor=10)),
         "E-UNKNOWN-OFFER"),
        (PlanAdjustments(advance=AdvanceTerm(amount_minor=101, date=START)), "E-INVALID-PLAN"),
    ],
)
def test_unrepresentable_adjustments_are_rejected(adjustments, code):
    with pytest.raises(PlanInputError) as caught:
        evaluate_plan(EngineInput.model_validate(raw_input()), adjustments)
    assert caught.value.code == code


def test_implicit_advance_discount_cannot_become_an_explicit_plan():
    raw = raw_input()
    raw["order"]["deposit_discount_bps_per_10pct"] = 50
    with pytest.raises(PlanInputError) as caught:
        evaluate_plan(EngineInput.model_validate(raw),
                      PlanAdjustments(advance=AdvanceTerm(bps=2000, date=START)))
    assert caught.value.code == "E-IMPLICIT-DISCOUNT"


def test_evaluate_plan_reviews_missing_and_conflicting_input():
    missing = evaluate_plan(EngineInput.model_validate(raw_input(cost=None)))
    assert (missing.plan_verdict, missing.evaluation_status) == ("review", "withheld")
    assert missing.missing_inputs == ["cost:cost"] and not missing.eligible_to_apply
    assert missing.plan is not None  # figures are still reported, without the missing cost
    conflict = evaluate_plan(
        EngineInput.model_validate(raw_input(plan=plan({"amount_minor": 10, "date": START - DAY})))
    )
    assert (conflict.plan_verdict, conflict.evaluation_status) == ("review", "blocked_data_conflict")
    assert conflict.plan is None and conflict.candidate is None


def test_evaluate_plan_does_not_mutate_its_input():
    inp = EngineInput.model_validate(shortfall_case())
    before = deepcopy(inp.model_dump(mode="json"))
    evaluate_plan(inp, PlanAdjustments(advance=AdvanceTerm(bps=5000, date=START)))
    assert inp.model_dump(mode="json") == before


def test_safe_exact_plan():
    exact = evaluate_plan(EngineInput.model_validate(raw_input()))
    assert (exact.plan_verdict, exact.decision_status, exact.eligible_to_apply) == (
        "safe", "final", True,
    )
    assert exact.eligibility_reasons == []
