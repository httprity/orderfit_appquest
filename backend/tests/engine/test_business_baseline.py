"""engine-0.8.0: business-wide baseline, proposed orders counted once, confirmed-order
re-evaluation after partial settlement, and the EN-06/EN-07 interactions with the ledger.
Expected figures are worked out by hand."""

from datetime import timedelta

import pytest

from orderfit_mobile.engine import (
    BusinessLedger,
    CompositionError,
    analyse,
    evaluate_plan,
    reevaluation_input,
    with_business_baseline,
)
from orderfit_mobile.engine.models import EngineInput

from .test_ledger import AS_OF, BAL, obl, settle, txn

DAY = timedelta(days=1)
CONFIRMED = {"complete_through": "2100-12-31"}


def order_input(*, revenue=300_000, costs=None, plan=None, reserve=0, **top):
    order = {
        "revenue": revenue,
        "anchor_dates": {"order": AS_OF, "invoice": AS_OF + 10 * DAY,
                         "delivery": AS_OF + 10 * DAY},
        "costs": costs if costs is not None else [
            {"id": "mat", "date": AS_OF + 3 * DAY, "amount": 100_000,
             "kind": "supplier_payment", "incremental": True, "deferrable": True}
        ],
    }
    if plan is None:
        order["terms"] = {"anchor": "delivery", "days": 0}
    else:
        order["payment_plan"] = plan
    raw = {
        "as_of": AS_OF,
        "currency": "BDT",
        "opening_balance": 0,
        "reserve": reserve,
        "baseline_events": [],
        "baseline_coverage": CONFIRMED,
        "order": order,
        "owner": {"priorities": ["profit", "independence_any", "simplicity"],
                  "min_order_profit": 0, "max_financing_cost": None,
                  "target_scenario": "base", "close_call_bps": 200},
        "financing_offers": [],
        "strategy_space": {"deposit_pcts": [0], "deposit_lead_days": 0,
                           "extensions": [{"days": 0, "surcharge_bps": 0}], "offer_ids": []},
        "scenarios": {"downside": {}, "severe": {}},
        "scan_days": 2,
    }
    raw.update(top)
    return EngineInput.model_validate(raw)


def business(**parts):
    raw = {
        "currency": "BDT",
        "as_of": AS_OF,
        "opening": {"amount_minor": 200_000, "balance_date": BAL},
        "baseline_coverage": CONFIRMED,
        "orders": [{"id": "o1", "status": "confirmed"}, {"id": "o2", "status": "confirmed"},
                   {"id": "d1", "status": "draft"}],
        "transactions": [],
        "obligations": [],
        "settlements": [],
    }
    raw.update(parts)
    return BusinessLedger.model_validate(raw)


def multi_order_ledger():
    return business(
        transactions=[txn("t1", BAL - DAY, 50_000, order_id="o1")],
        obligations=[
            obl("o1_rem", 150_000, AS_OF + 6 * DAY, order_id="o1"),
            obl("o1_dep", 50_000, BAL - 5 * DAY, order_id="o1"),
            obl("o1_sup", 80_000, AS_OF + 2 * DAY, "out", "supplier_payment", "confirmed",
                order_id="o1"),
            obl("o2_sup", 60_000, AS_OF + 4 * DAY, "out", "supplier_payment", "confirmed",
                order_id="o2"),
            obl("d1_rec", 999_000, AS_OF + DAY, order_id="d1"),
            obl("rent", 30_000, AS_OF + 5 * DAY, "out", "rent", "confirmed"),
        ],
        settlements=[settle("s1", "t1", "o1_dep", 50_000)],
    )


def base_points(result, plan_id="accept_as_is"):
    cand = next(c for c in result.catalogue if c.strategy.id == plan_id)
    return {p.date: p for p in cand.series["base"]}


def test_multiple_confirmed_orders_form_the_baseline_and_the_proposal_counts_once():
    comp = with_business_baseline(order_input(order_id="new1"), multi_order_ledger())
    ids = [e.id for e in comp.engine_input.baseline_events]
    assert ids == ["obl:o1_sup", "obl:o2_sup", "obl:rent", "obl:o1_rem"]  # d1 draft excluded
    result = analyse(comp.engine_input)
    points = base_points(result)
    # Baseline (no order): 200,000 -80,000 (day 2) -60,000 (day 4) -30,000 (day 5) +150,000 (6)
    assert points[AS_OF + 2 * DAY].baseline_trough == 120_000
    assert points[AS_OF + 5 * DAY].baseline_close == 30_000
    assert points[AS_OF + 6 * DAY].baseline_close == 180_000
    # With the order: material 100,000 on day 3, receipt 300,000 on day 10 (once).
    assert points[AS_OF + 3 * DAY].candidate_close == 20_000
    assert points[AS_OF + 5 * DAY].candidate_trough == -70_000
    assert points[AS_OF + 10 * DAY].candidate_close == 180_000 - 100_000 + 300_000
    assert comp.engine_input.source_revisions["ledger_hash"] == comp.reconciliation.ledger_hash
    assert comp.engine_input.order_id == "new1"


def test_a_confirmed_order_cannot_be_proposed_again():
    with pytest.raises(CompositionError) as err:
        with_business_baseline(order_input(order_id="o1"), multi_order_ledger())
    assert err.value.code == "E-ORDER-ALREADY-CONFIRMED"


def test_draft_order_is_excluded_and_may_be_evaluated_as_the_proposal():
    comp = with_business_baseline(order_input(order_id="d1"), multi_order_ledger())
    assert not any(e.order_id == "d1" for e in comp.engine_input.baseline_events)


def test_order_events_in_the_baseline_block_double_counting():
    raw = order_input(order_id="o1").model_dump(mode="python")
    raw["baseline_events"] = [{"id": "obl:x", "date": AS_OF + DAY, "amount": 5,
                               "direction": "out", "kind": "supplier_payment",
                               "origin": "order_commitment", "source_id": "x",
                               "order_id": "o1"}]
    result = analyse(EngineInput.model_validate(raw))
    assert result.decision == "blocked_data_conflict"
    assert result.diagnostics["escalations"][0]["code"] == "E-ORDER-COUNTED-TWICE"


def test_ledger_conflicts_stop_composition():
    bad = business(transactions=[txn("t1", BAL, 1), txn("t1", BAL, 2)])
    with pytest.raises(CompositionError) as err:
        with_business_baseline(order_input(), bad)
    assert err.value.code == "E-DUPLICATE-TRANSACTION"


# ---------- confirmed-order re-evaluation ----------


def reeval_ledger():
    """Order o1: net 500,000. Advance 150,000 received (in opening cash). Remaining 350,000 due
    day 20. Supplier 200,000 due day 5, 50,000 of it paid on day 1 (after as_of)."""
    return business(
        orders=[{"id": "o1", "status": "confirmed"}],
        transactions=[
            txn("t1", BAL - 2 * DAY, 150_000, order_id="o1"),
            txn("t2", AS_OF + DAY, 50_000, "out", "supplier_payment", order_id="o1"),
        ],
        obligations=[
            obl("o1_adv", 150_000, BAL - 2 * DAY, order_id="o1"),
            obl("o1_rem", 350_000, AS_OF + 20 * DAY, order_id="o1"),
            obl("o1_sup", 200_000, AS_OF + 5 * DAY, "out", "supplier_payment", "confirmed",
                order_id="o1"),
            obl("rent", 30_000, AS_OF + 7 * DAY, "out", "rent", "confirmed"),
        ],
        settlements=[settle("s1", "t1", "o1_adv", 150_000), settle("s2", "t2", "o1_sup", 50_000)],
    )


def revised(remaining_day=30, supplier_day=10, supplier_amount=200_000, **plan_more):
    plan = {"advance": {"amount_minor": 0}, "remaining": {"date": AS_OF + remaining_day * DAY}}
    plan.update(plan_more)
    return order_input(
        revenue=500_000,
        plan=plan,
        costs=[{"id": "o1_sup", "date": AS_OF + supplier_day * DAY, "amount": supplier_amount,
                "kind": "supplier_payment", "incremental": True, "deferrable": True}],
    )


def test_reevaluation_after_partial_settlement_replaces_only_unsettled_events():
    comp = reevaluation_input(revised(), reeval_ledger(), "o1")
    engine_input = comp.engine_input
    assert comp.replaced_event_ids == ["obl:o1_sup", "obl:o1_rem"]
    assert [e.id for e in engine_input.baseline_events] == ["txn:t2", "obl:rent"]
    assert comp.received_minor == 150_000 and comp.paid_minor == {"o1_sup": 50_000}
    plan = engine_input.order.payment_plan
    assert [(p.transaction_id, p.amount_minor) for p in plan.received] == [("t1", 150_000)]
    result = evaluate_plan(engine_input)
    order_events = sorted(
        (e.id, e.date, e.amount, e.direction) for e in result.candidate.events["base"]
        if e.scope == "order"
    )
    # Remaining = 500,000 - 150,000 received = 350,000; supplier = 200,000 - 50,000 paid.
    assert order_events == [("o1_sup", AS_OF + 10 * DAY, 150_000, "out"),
                            ("order_receipt_1", AS_OF + 30 * DAY, 350_000, "in")]
    assert result.plan.profit_before_financing_minor == 300_000
    closing = result.candidate.series["base"][-1].candidate_close
    assert closing == 200_000 - 50_000 - 30_000 - 150_000 + 350_000
    assert "RECEIVED_ADVANCE_IN_OPENING_BALANCE" not in result.conditions


def test_original_and_revised_schedules_are_never_counted_together():
    comp = reevaluation_input(revised(), reeval_ledger(), "o1")
    result = evaluate_plan(comp.engine_input)
    events = result.candidate.events["base"]
    receipts = sum(e.amount for e in events if e.direction == "in")
    supplier = sum(e.amount for e in events if e.kind in ("supplier_payment", "ap_payment"))
    assert receipts == 350_000  # not 350,000 twice, and not the 150,000 already received
    assert supplier == 150_000 + 50_000  # unpaid part + the posted payment, once each


def test_revision_cannot_undo_money_already_paid_or_received():
    with pytest.raises(CompositionError) as err:
        reevaluation_input(revised(supplier_amount=40_000), reeval_ledger(), "o1")
    assert err.value.code == "E-COST-BELOW-PAID"
    small = order_input(
        revenue=100_000,
        plan={"advance": {"amount_minor": 0}, "remaining": {"date": AS_OF + 30 * DAY}},
        costs=[{"id": "o1_sup", "date": AS_OF + 10 * DAY, "amount": 200_000,
                "kind": "supplier_payment", "incremental": True, "deferrable": True}],
    )
    with pytest.raises(CompositionError) as err:
        reevaluation_input(small, reeval_ledger(), "o1")
    assert err.value.code == "E-INVALID-COMPOSITION"  # received 150,000 > net 100,000


def test_unaddressed_commitment_must_be_replaced_or_retained():
    no_cost = order_input(
        revenue=500_000,
        plan={"advance": {"amount_minor": 0}, "remaining": {"date": AS_OF + 30 * DAY}},
        costs=[],
    )
    with pytest.raises(CompositionError) as err:
        reevaluation_input(no_cost, reeval_ledger(), "o1")
    assert err.value.code == "E-UNADDRESSED-COMMITMENT"
    comp = reevaluation_input(no_cost, reeval_ledger(), "o1", retain_obligation_ids=["o1_sup"])
    kept = next(e for e in comp.engine_input.baseline_events if e.id == "obl:o1_sup")
    assert (kept.amount, kept.order_id) == (150_000, None)
    assert comp.retained_event_ids == ["obl:o1_sup"]


def test_fully_paid_cost_must_stay_in_the_revision():
    raw = reeval_ledger().model_dump(mode="python")
    raw["transactions"].append(txn("t3", BAL - DAY, 150_000, "out", "supplier_payment",
                                   order_id="o1"))
    raw["settlements"].append(settle("s3", "t3", "o1_sup", 150_000))
    ledger = BusinessLedger.model_validate(raw)
    no_cost = order_input(
        revenue=500_000,
        plan={"advance": {"amount_minor": 0}, "remaining": {"date": AS_OF + 30 * DAY}},
        costs=[],
    )
    with pytest.raises(CompositionError) as err:
        reevaluation_input(no_cost, ledger, "o1")
    assert err.value.code == "E-PAID-COST-OMITTED"
    comp = reevaluation_input(revised(), ledger, "o1")
    result = evaluate_plan(comp.engine_input)
    assert not [e for e in result.candidate.events["base"] if e.id == "o1_sup"]  # fully paid
    assert result.plan.profit_before_financing_minor == 300_000


def test_unallocated_order_money_blocks_reevaluation():
    ledger = reeval_ledger()
    raw = ledger.model_dump(mode="python")
    raw["transactions"].append(txn("t9", BAL - DAY, 10_000, order_id="o1"))
    with pytest.raises(CompositionError) as err:
        reevaluation_input(revised(), BusinessLedger.model_validate(raw), "o1")
    assert err.value.code == "E-UNALLOCATED-ORDER-TRANSACTION"


def test_stated_received_payments_must_match_the_ledger():
    wrong = revised(received=[{"transaction_id": "t1", "amount_minor": 100_000,
                               "posted_date": BAL - 2 * DAY}])
    with pytest.raises(CompositionError) as err:
        reevaluation_input(wrong, reeval_ledger(), "o1")
    assert err.value.code == "E-RECEIVED-MISMATCH"


def test_only_confirmed_orders_are_reevaluated():
    with pytest.raises(CompositionError) as err:
        reevaluation_input(revised(), reeval_ledger(), "nope")
    assert err.value.code == "E-NOT-CONFIRMED"


# ---------- linked payments on a directly built input ----------


def linked(received, events=()):
    raw = order_input(
        revenue=500_000,
        plan={"advance": {"amount_minor": 0}, "remaining": {"date": AS_OF + 30 * DAY},
              "received": received},
    ).model_dump(mode="python")
    raw["baseline_events"] = list(events)
    return EngineInput.model_validate(raw)


def first_code(engine_input):
    result = analyse(engine_input)
    return result.decision, result.diagnostics["escalations"][0]["code"]


def test_linked_payment_after_as_of_must_be_a_baseline_transaction():
    received = [{"transaction_id": "t5", "amount_minor": 100, "posted_date": AS_OF + DAY}]
    assert first_code(linked(received)) == ("blocked_data_conflict",
                                            "E-LINKED-PAYMENT-NOT-IN-BASELINE")
    event = {"id": "txn:t5", "date": AS_OF + DAY, "amount": 100, "direction": "in",
             "kind": "ar_collection", "origin": "actual_transaction", "source_id": "t5"}
    result = analyse(linked(received, [event]))
    assert result.decision != "blocked_data_conflict"


def test_linked_payment_in_opening_cash_cannot_also_be_an_event():
    received = [{"transaction_id": "t5", "amount_minor": 100, "posted_date": BAL}]
    event = {"id": "txn:t5", "date": AS_OF, "amount": 100, "direction": "in",
             "kind": "ar_collection", "origin": "actual_transaction", "source_id": "t5"}
    assert first_code(linked(received, [event])) == ("blocked_data_conflict",
                                                     "E-CONFLICTING-LINK")


def test_linked_amount_cannot_exceed_its_transaction():
    received = [{"transaction_id": "t5", "amount_minor": 101, "posted_date": AS_OF + DAY}]
    event = {"id": "txn:t5", "date": AS_OF + DAY, "amount": 100, "direction": "in",
             "kind": "ar_collection", "origin": "actual_transaction", "source_id": "t5"}
    assert first_code(linked(received, [event])) == ("blocked_data_conflict",
                                                     "E-OVERALLOCATED-TRANSACTION")


def test_legacy_received_status_keeps_its_conditional_warning():
    engine_input = order_input(
        revenue=500_000,
        plan={"advance": {"amount_minor": 100_000, "date": BAL, "status": "received"},
              "remaining": {"date": AS_OF + 30 * DAY}},
    )
    result = evaluate_plan(engine_input)
    assert "RECEIVED_ADVANCE_IN_OPENING_BALANCE" in result.conditions


# ---------- EN-06 and EN-07 with ledger identities ----------


def test_cancellation_of_a_ledger_order_must_state_the_ledger_money():
    ledger = reeval_ledger()
    cancellation = {
        "id": "x1", "target_scope": "baseline", "cancellation_date": AS_OF + 8 * DAY,
        "baseline_event_ids": ["obl:o1_rem", "obl:o1_sup"], "kept_receipt_bps": 0,
        "advance_outcome": "refunded",
        "flows": [{"kind": "advance_refund", "date": AS_OF + 9 * DAY, "amount": 150_000,
                   "certainty": "confirmed"}],
        "statuses": [{"event_id": "obl:o1_sup", "status": "settled"}],
        "received_before_as_of": 0, "paid_before_as_of": 0,
        "unrecovered_spend": "open",
    }
    proposal = order_input(order_id="new1", known_cancellations=[cancellation])
    with pytest.raises(CompositionError) as err:
        with_business_baseline(proposal, ledger)
    assert err.value.code == "E-CANCELLATION-LEDGER-MISMATCH"
    fixed = dict(cancellation, received_before_as_of=150_000, paid_before_as_of=50_000)
    comp = with_business_baseline(order_input(order_id="new1", known_cancellations=[fixed]),
                                  ledger)
    result = analyse(comp.engine_input)
    effect = next(c for c in result.catalogue if c.strategy.id == "accept_as_is")
    cancelled = effect.scenarios["base"].cancellations[0]
    # The 350,000 still due is removed once; the 150,000 in opening cash is refunded once and
    # is not counted again as a receipt; the supplier payment (day 5) is already paid.
    assert cancelled.receipts_removed_minor == 350_000
    assert cancelled.received_minor == 150_000
    assert cancelled.refunded_minor == 150_000
    baseline_events = {e.id: e.amount for e in effect.events["base"] if e.scope == "baseline"}
    assert "obl:o1_rem" not in baseline_events
    assert baseline_events["x1:cancellation_refund:1"] == 150_000
    assert baseline_events["obl:o1_sup"] == 150_000


def test_returned_cheque_already_on_the_statement_cannot_be_debited_twice():
    ledger = business(transactions=[
        txn("t1", AS_OF + DAY, 40_000),
        txn("r1", AS_OF + 3 * DAY, 40_000, "out", "cheque_return", reverses_transaction_id="t1"),
    ])
    dishonour = {"id": "dh1", "mode": "reversed", "target_scope": "baseline",
                 "target_event_id": "txn:t1", "reversal_date": AS_OF + 3 * DAY,
                 "remainder": "outstanding"}
    comp = with_business_baseline(order_input(known_dishonours=[dishonour]), ledger)
    assert first_code(comp.engine_input) == ("blocked_data_conflict",
                                             "E-DISHONOUR-ALREADY-REVERSED")


def test_posted_cheque_cannot_be_not_cleared():
    ledger = business(transactions=[txn("t1", AS_OF + DAY, 40_000)])
    dishonour = {"id": "dh1", "mode": "not_cleared", "target_scope": "baseline",
                 "target_event_id": "txn:t1", "remainder": "outstanding"}
    comp = with_business_baseline(order_input(known_dishonours=[dishonour]), ledger)
    assert first_code(comp.engine_input) == ("blocked_data_conflict", "E-DISHONOUR-OF-POSTED")


def test_expected_receipt_dishonour_removes_the_outstanding_balance_once():
    ledger = business(
        transactions=[txn("t1", BAL - DAY, 30_000)],
        obligations=[obl("inv1", 100_000, AS_OF + 4 * DAY)],
        settlements=[settle("s1", "t1", "inv1", 30_000)],
    )
    dishonour = {"id": "dh1", "mode": "not_cleared", "target_scope": "baseline",
                 "target_event_id": "obl:inv1", "remainder": "outstanding",
                 "recoveries": [{"date": AS_OF + 9 * DAY, "amount": 70_000,
                                 "via": "re_presentment", "certainty": "expected"}]}
    comp = with_business_baseline(order_input(known_dishonours=[dishonour]), ledger)
    result = analyse(comp.engine_input)
    cand = next(c for c in result.catalogue if c.strategy.id == "accept_as_is")
    effect = cand.scenarios["base"].dishonours[0]
    assert (effect.dishonoured_minor, effect.recovered_minor) == (70_000, 70_000)
    ins = sorted((e.id, e.amount) for e in cand.events["base"]
                 if e.scope == "baseline" and e.direction == "in")
    assert ins == [("dh1:recovery:1", 70_000)]  # the settled 30,000 is not touched


def test_business_wide_reserve_breach_is_reported_as_pre_existing():
    ledger = business(obligations=[
        obl("payroll", 190_000, AS_OF + 2 * DAY, "out", "payroll", "confirmed"),
        obl("recv", 100_000, AS_OF + 4 * DAY),
    ])
    comp = with_business_baseline(order_input(reserve=50_000), ledger)
    result = analyse(comp.engine_input)
    codes = [e["code"] for e in result.diagnostics["escalations"]]
    assert "E-PRE-EXISTING-BREACH" in codes
    breach = next(c for c in result.catalogue if c.strategy.id == "accept_as_is")
    inherited = breach.scenarios["base"].inherited_baseline_breaches[0]
    # 200,000 - 190,000 = 10,000 from day 2. The 100,000 receipt on day 4 counts only after
    # that day's trough (outflows first), so days 2, 3 and 4 are 40,000 below the reserve.
    assert (inherited.start, inherited.end, inherited.max_gap) == (
        AS_OF + 2 * DAY, AS_OF + 4 * DAY, 40_000)
