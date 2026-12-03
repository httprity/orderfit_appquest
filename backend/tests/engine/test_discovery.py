"""engine-0.8.0: bounded combined-plan discovery, exact-plan consistency and the audited
monotonicity rules of the exact minimum advance. Expected values are worked out by hand.

Order used throughout: opening 100, reserve 0, revenue 1,000, one supplier cost of 600 on
day 1, remaining payment on day 10. Without an advance day 1 ends its trough at
100 - 600 = -500, so the order is unsafe. An advance A received on day 0 counts from day 1:
100 + A - 600 >= 0 needs A >= 500.
"""

from datetime import timedelta

from orderfit_mobile.engine import (
    FinancingOption,
    PlanAdjustments,
    PlanAlternatives,
    SupplierOption,
    evaluate_plan,
    minimum_advance,
    recommend_plans,
)
from orderfit_mobile.engine.models import AdvanceTerm, EngineInput, Extension

from .test_payment_plan import START, raw_input

DAY = timedelta(days=1)


def order(cost=600, revenue=1000, **top):
    raw = raw_input(opening=100, revenue=revenue, cost=cost,
                    plan={"advance": {"amount_minor": 0},
                          "remaining": {"date": START + 10 * DAY}}, **top)
    raw["strategy_space"]["deposit_pcts"] = [0, 50]  # the advance is negotiable
    return raw


def engine(raw):
    return EngineInput.model_validate(raw)


EXT_AGREED = SupplierOption(id="ext_agreed", extension=Extension(days=12, surcharge_bps=100),
                            agreed=True)
EXT_PROPOSED = SupplierOption(id="ext_proposed", extension=Extension(days=12, surcharge_bps=0))


def test_ranking_prefers_fewer_unconfirmed_assumptions_then_profit():
    alts = PlanAlternatives(supplier_options=[EXT_PROPOSED, EXT_AGREED],
                            advance_dates=[START])
    d = recommend_plans(engine(order()), alts)
    assert d.status == "found" and d.search_complete
    assert d.combinations_total == d.combinations_evaluated == 2 * 3  # 2 dates x 3 suppliers
    assert d.optimality == "proven_within_supplied_alternatives"
    top = d.plans[0]
    # Customer advance 500: one required change, no blocker, profit 1,000 - 600 = 400.
    # The agreed extension needs no advance but costs a 6 surcharge (profit 394), and the
    # proposed extension still needs the supplier's agreement (a blocker): both rank lower.
    assert (top.supplier_option_id, top.plan.terms.advance_minor) == ("no_change", 500)
    assert top.advance_result_kind == "exact_minimum"
    assert top.plan.requires == ["CUSTOMER_TERMS_CHANGE"]
    order_of = [(p.supplier_option_id, p.plan.terms.advance_minor) for p in d.plans]
    assert order_of.index(("ext_agreed", 0)) < order_of.index(("ext_proposed", 0))
    proposed = next(p for p in d.plans if p.supplier_option_id == "ext_proposed")
    assert proposed.plan.acceptance_blockers == ["SUPPLIER_AGREEMENT_NOT_CONFIRMED"]
    agreed = next(p for p in d.plans if p.supplier_option_id == "ext_agreed")
    assert agreed.plan.net_profit_minor == 394


def test_discovered_plan_equals_the_exact_plan_evaluation():
    d = recommend_plans(engine(order()), PlanAlternatives(supplier_options=[EXT_AGREED]))
    for found in d.plans:
        terms = found.plan.terms
        adj = PlanAdjustments(
            # The saved advance is 0: only a different amount is a customer-terms change.
            advance=AdvanceTerm(amount_minor=terms.advance_minor, date=terms.advance_date)
            if terms.advance_minor else None,
            supplier_extension=EXT_AGREED.extension if found.supplier_option_id != "no_change"
            else None,
            supplier_agreed=found.supplier_option_id != "no_change",
        )
        exact = evaluate_plan(engine(order()), adj).plan
        assert exact.cash_schedule == found.plan.cash_schedule
        assert exact.scenarios == found.plan.scenarios
        assert exact.net_profit_minor == found.plan.net_profit_minor
        assert exact.financially_eligible == found.plan.financially_eligible


def test_none_found_is_complete_only_when_every_combination_is_proven():
    d = recommend_plans(engine(order(cost=2000)), PlanAlternatives())
    # Even a full advance of 1,000: 100 + 1,000 - 2,000 < 0, proven by monotonicity.
    assert d.status == "none_found_complete" and d.plans == []
    assert d.outcomes[0].outcome == "infeasible_proven"
    assert d.optimality == "not_proven"


def test_unproven_scan_reports_incomplete_not_infeasible():
    raw = order(cost=2000)
    raw["scenarios"]["downside"]["cancellations"] = [{
        "id": "x", "target_scope": "order", "cancellation_date": START + 5 * DAY,
        "kept_receipt_bps": 0, "advance_outcome": "retained",
        "statuses": [{"event_id": "cost", "status": "settled"}],
        "unrecovered_spend": "open",
    }]
    d = recommend_plans(engine(raw), PlanAlternatives())
    assert d.status == "none_found_incomplete"
    assert d.outcomes[0].outcome == "not_found_in_scan"


def test_combination_limit_is_reported():
    alts = PlanAlternatives(supplier_options=[EXT_PROPOSED, EXT_AGREED], max_combinations=2)
    d = recommend_plans(engine(order()), alts)
    assert not d.search_complete and d.combinations_evaluated == 2
    assert d.optimality == "not_proven"
    assert any(x.startswith("COMBINATION_LIMIT") for x in d.limitations)


def test_saved_advance_is_kept_when_not_negotiable():
    raw = order()
    raw["strategy_space"]["deposit_pcts"] = [0]
    d = recommend_plans(engine(raw), PlanAlternatives(supplier_options=[EXT_AGREED]))
    assert not d.advance_negotiable
    assert [p.supplier_option_id for p in d.plans] == ["ext_agreed"]
    assert d.plans[0].advance_result_kind == "saved"
    assert d.outcomes[0].outcome == "not_safe"
    assert any(x.startswith("ADVANCE_NOT_NEGOTIABLE") for x in d.limitations)


def test_invalid_combination_is_recorded_not_dropped():
    bad = SupplierOption(id="bad", cost_dates={"nope": START + 3 * DAY})
    d = recommend_plans(engine(order()), PlanAlternatives(supplier_options=[bad]))
    outcome = next(o for o in d.outcomes if o.combination_id.endswith(":bad:none"))
    assert (outcome.outcome, outcome.reason) == ("invalid", "E-UNKNOWN-COST")


def test_hypothetical_financing_option_is_never_eligible_to_accept_unconfirmed():
    loan = {"principal_minor": 600, "disbursement_date": START, "repayment_date": START + 11 * DAY,
            "fee_minor": 0, "fee_timing": "paid_at_repayment", "interest_basis": "none"}
    d = recommend_plans(engine(order()), PlanAlternatives(
        financing_options=[FinancingOption(id="loan", hypothetical=loan)]))
    with_loan = next(p for p in d.plans if p.financing_option_id == "loan")
    assert with_loan.plan.terms.advance_minor == 0
    assert "FUNDING_NOT_CONFIRMED" in with_loan.plan.acceptance_blockers
    assert d.plans[0].financing_option_id == "none"  # fewer unconfirmed assumptions first


def test_remaining_date_alternative_is_used_only_when_supplied():
    early = {"date": START}  # the customer pays everything on day 0
    d = recommend_plans(engine(order()), PlanAlternatives(remaining_terms=[early]))
    remaining = next(p for p in d.plans if p.remaining is not None)
    assert remaining.plan.terms.advance_minor == 0  # the full payment on day 0 covers day 1
    assert remaining.plan.terms.remaining_date == START


# ---------- monotonicity audit ----------


def brute_minimum(raw, net):
    for amount in range(0, net + 1):
        adj = PlanAdjustments(advance=AdvanceTerm(amount_minor=amount, date=START)
                              if amount else AdvanceTerm(amount_minor=0))
        plan = evaluate_plan(engine(raw), adj).plan
        if plan.resilience >= 1 and plan.financial_risk != "unsafe":
            return amount
    return None


def test_baseline_cancellation_keeps_bisection_and_matches_a_dense_scan():
    raw = order(cost=60, revenue=100)
    raw["opening_balance"] = 10
    raw["baseline_events"] = [{"id": "b1", "date": START + 3 * DAY, "amount": 5,
                               "direction": "in", "kind": "ar_collection",
                               "certainty": "expected"}]
    raw["known_cancellations"] = [{
        "id": "bx", "target_scope": "baseline", "cancellation_date": START + 2 * DAY,
        "baseline_event_ids": ["b1"], "kept_receipt_bps": 0, "advance_outcome": "retained",
        "unrecovered_spend": "open",
    }]
    m = minimum_advance(engine(raw), advance_date=START)
    assert m.method == "monotone_bisection" and m.monotonicity_notes == []
    assert m.result_kind == "exact_minimum" and m.proven_minimum
    assert m.financial_minimum.amount_minor == brute_minimum(raw, 100) == 50


def test_order_cancellation_is_scanned_and_never_called_exact():
    raw = order()
    raw["scenarios"]["downside"]["cancellations"] = [{
        "id": "x", "target_scope": "order", "cancellation_date": START + 5 * DAY,
        "kept_receipt_bps": 0, "advance_outcome": "retained",
        "statuses": [{"event_id": "cost", "status": "settled"}],
        "unrecovered_spend": "open",
    }]
    m = minimum_advance(engine(raw), advance_date=START)
    assert m.method == "bounded_scan" and m.monotonicity_notes == ["CANCELLATION_SCENARIO"]
    assert m.result_kind == "smallest_found_in_scan" and not m.proven_minimum
    assert m.financial_minimum.amount_minor == 500  # 50 % is on the scan grid


def test_minimum_after_partial_settlement_is_solved_on_the_open_amount():
    raw = order(cost=600, revenue=1000)
    raw["order"]["payment_plan"]["received"] = [
        {"transaction_id": "t0", "amount_minor": 300, "posted_date": START - DAY}]
    # 300 already in the opening cash would make it 400; the test keeps opening at 100 to
    # isolate the open amount: A in [0, 700], day 1 needs 100 + A - 600 >= 0.
    m = minimum_advance(engine(raw), advance_date=START)
    assert (m.received_minor, m.financial_minimum.amount_minor) == (300, 500)
    assert m.financial_minimum.remaining_minor == 1000 - 300 - 500
    assert m.result_kind == "exact_minimum"
    tight = order(cost=900, revenue=1000)
    tight["order"]["payment_plan"]["received"] = raw["order"]["payment_plan"]["received"]
    m = minimum_advance(engine(tight), advance_date=START)
    # Needs 800 but only 700 is still to be paid: proven infeasible on [0, 700].
    assert m.status == "proven_infeasible" and m.result_kind == "none"


def test_nothing_left_to_pay():
    raw = order()
    raw["order"]["payment_plan"]["received"] = [
        {"transaction_id": "t0", "amount_minor": 1000, "posted_date": START - DAY}]
    m = minimum_advance(engine(raw), advance_date=START)
    assert (m.status, m.reason) == ("not_applicable", "NOTHING_LEFT_TO_PAY")


def test_analyse_labels_the_alternative_by_how_it_was_found():
    from orderfit_mobile.engine import analyse

    exact = analyse(engine(order()))
    assert exact.assessment.alternative_source == "exact_minimum_advance"
    raw = order()
    raw["scenarios"]["downside"]["cancellations"] = [{
        "id": "x", "target_scope": "order", "cancellation_date": START + 5 * DAY,
        "kept_receipt_bps": 0, "advance_outcome": "retained",
        "statuses": [{"event_id": "cost", "status": "settled"}],
        "unrecovered_spend": "open",
    }]
    scanned = analyse(engine(raw)).assessment
    assert scanned.product_state == "Adjust"
    assert scanned.alternative_source == "advance_scan"
    assert scanned.alternative.plan_id == "scanned_advance_500"
    assert scanned.minimum_advance.result_kind == "smallest_found_in_scan"
