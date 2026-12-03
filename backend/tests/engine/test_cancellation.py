"""EN-06 order cancellation: reference fixtures C1-C6 and focused engine tests.

Fixtures live in docs/architecture/orderfit/fixtures/cancellation/. Their expected values are
the hand calculations in docs/architecture/orderfit/EN-06-RESEARCH.md section 7; the tests
below check the engine against them and never regenerate them. Amounts are minor units.
"""

import copy
import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import ENGINE_VERSION, analyse
from orderfit_mobile.engine.models import EngineInput

from .coverage_assumption import confirmed

FIXTURES = (
    Path(__file__).resolve().parents[3] / "docs/architecture/orderfit/fixtures/cancellation"
)
T = 100
CASES = sorted(p.stem for p in FIXTURES.glob("*.json"))


def load(case_id):
    return json.loads((FIXTURES / f"{case_id}.json").read_text(encoding="utf-8"))


def run(raw):
    # P-06 test assumption: records confirmed unless the input states coverage itself.
    return analyse(EngineInput.model_validate(confirmed(raw)))


def candidate(result, key):
    return next(c for c in result.catalogue if c.strategy.id == key)


def plain():
    """C-base: the fixture input without any cancellation."""
    raw = copy.deepcopy(load("C1")["input"])
    raw["scenarios"]["downside"].pop("cancellations")
    return raw


def cancel(**kw):
    c = {"id": "X", "target_scope": "order", "cancellation_date": "2026-12-11",
         "kept_receipt_bps": 0, "advance_outcome": "retained",
         "statuses": [{"event_id": "lab1", "status": "avoided"}], "flows": [],
         "unrecovered_spend": "open"}
    return c | kw


def with_downside(*cancellations, raw=None, **stress):
    raw = copy.deepcopy(raw or plain())
    raw["scenarios"]["downside"] = stress | {"cancellations": list(cancellations)}
    return raw


def effect(result, key="accept_as_is", scenario="downside", index=0):
    return candidate(result, key).scenarios[scenario].cancellations[index]


def events_of(option, scenario):
    return {f"{e.scope}:{e.id}": (e.date, e.amount) for e in option.events[scenario]}


def codes(result):
    return {e["code"] for e in result.diagnostics["escalations"]}


# ---------- reference fixtures (C1-C6) ----------


def test_all_fourteen_reference_fixtures_are_present():
    assert CASES == ["C1", "C2", "C3", "C4", "C5", "C6a", "C6b", "C6c", "C6d", "C6e", "C6f",
                     "C6g", "C6h", "C6i"]


@pytest.mark.parametrize("case_id", CASES)
def test_reference_fixture(case_id):
    fixture = load(case_id)
    expect = fixture["expect"]
    if expect.get("model_error"):
        with pytest.raises(ValidationError):
            EngineInput.model_validate(fixture["input"])
        return
    result = run(fixture["input"])
    if "decision" in expect:
        assert result.decision == expect["decision"]
    if "escalation_codes" in expect:
        assert codes(result) == set(expect["escalation_codes"])
    if "horizon_end" in expect:
        assert result.horizon_end.isoformat() == expect["horizon_end"]
    for key, scenarios in expect.get("candidates", {}).items():
        option = candidate(result, key)
        for name, wanted in scenarios.items():
            if name == "net_profit":
                assert option.net_profit == wanted, key
                continue
            metrics = option.scenarios[name].model_dump(mode="json")
            for field, value in wanted.items():
                if field == "cancellations" and value is not None:
                    got = metrics["cancellations"]
                    assert len(got) == len(value), (key, name)
                    for row, want in zip(got, value, strict=True):
                        assert {k: row[k] for k in want} == want, (key, name)
                else:
                    assert metrics[field] == value, (key, name, field)
    for key, scenarios in expect.get("series", {}).items():
        option = candidate(result, key)
        for name, closes in scenarios.items():
            points = {p.date.isoformat(): p.candidate_close for p in option.series[name]}
            assert {day: points[day] for day in closes} == closes
    for key, scenarios in expect.get("events", {}).items():
        option = candidate(result, key)
        for name, rules in scenarios.items():
            events = events_of(option, name)
            for absent in rules.get("absent", []):
                assert absent not in events
            for event_key, day, amount in rules.get("present", []):
                assert events[event_key] == (date.fromisoformat(day), amount)


# ---------- no cancellation: unchanged inputs, hashes and outputs ----------


def test_version_is_engine_0_5_0():
    assert ENGINE_VERSION == "engine-0.7.0"


def test_empty_cancellation_lists_keep_the_input_hash():
    raw = plain()
    empty = copy.deepcopy(raw)
    empty["known_cancellations"] = []
    empty["scenarios"]["downside"]["cancellations"] = []
    assert run(raw).input_hash == run(empty).input_hash


def test_no_cancellation_results_carry_no_cancellation_reporting():
    result = run(plain())
    for option in result.catalogue:
        assert all(m.cancellations is None for m in option.scenarios.values())
    assert "cancellation" not in json.dumps(result.diagnostics)


def test_cancellation_results_are_deterministic():
    raw = load("C2")["input"]
    first, second = run(raw), run(raw)
    assert first.model_dump(mode="json") == second.model_dump(mode="json")


# ---------- the cash identity and separate figures ----------


@pytest.mark.parametrize("case_id", ["C1", "C2", "C3"])
def test_final_balance_moves_by_exactly_the_cash_effect(case_id):
    raw = load(case_id)["input"]
    cancelled, uncancelled = run(raw), run(plain())
    for option in cancelled.catalogue:
        if option.strategy.kind == "decline":
            continue
        e = option.scenarios["downside"].cancellations[0]
        before = candidate(uncancelled, option.strategy.id).scenarios["downside"].final_balance
        assert option.scenarios["downside"].final_balance == before + e.cash_effect_minor


def test_projected_profit_is_never_changed_by_a_cancellation():
    cancelled, uncancelled = run(load("C2")["input"]), run(plain())
    for option in cancelled.catalogue:
        assert option.net_profit == candidate(uncancelled, option.strategy.id).net_profit


# ---------- U4 refinement: payments that already happened are kept ----------


def test_cost_due_on_the_cancellation_date_without_a_status_needs_input():
    result = run(with_downside(cancel(cancellation_date="2026-12-12", statuses=[])))
    assert result.decision == "needs_input"
    assert codes(result) == {"E-CANCELLATION-STATUS-UNKNOWN"}


def test_cost_settled_on_the_cancellation_date_is_kept_as_paid():
    result = run(with_downside(cancel(
        cancellation_date="2026-12-12", statuses=[{"event_id": "lab1", "status": "settled"}])))
    e = effect(result)
    assert (e.costs_paid_minor, e.costs_avoided_minor) == (400000 * T, 0)
    assert events_of(candidate(result, "accept_as_is"), "downside")["order:lab1"] == (
        date(2026, 12, 12), 50000 * T)


def test_cost_on_the_cancellation_date_may_still_be_avoided_if_not_yet_paid():
    result = run(with_downside(cancel(cancellation_date="2026-12-12")))
    assert effect(result).costs_avoided_minor == 50000 * T


def test_receipt_due_on_the_cancellation_date_needs_a_status():
    result = run(with_downside(cancel(cancellation_date="2026-12-08")))
    assert result.decision == "needs_input"
    assert codes(result) == {"E-CANCELLATION-STATUS-UNKNOWN"}


def test_receipt_settled_on_the_cancellation_date_is_kept_and_counts_as_received():
    statuses = [{"event_id": "order_deposit", "status": "settled"},
                {"event_id": "lab1", "status": "avoided"}]
    result = run(with_downside(cancel(cancellation_date="2026-12-08", statuses=statuses)))
    e = effect(result, "dep30")
    assert (e.received_minor, e.retained_minor) == (177300 * T, 177300 * T)
    assert "order:order_deposit" in events_of(candidate(result, "dep30"), "downside")


def test_receipt_unpaid_on_the_cancellation_date_is_removed():
    statuses = [{"event_id": "order_deposit", "status": "unpaid"},
                {"event_id": "lab1", "status": "avoided"}]
    result = run(with_downside(cancel(cancellation_date="2026-12-08", statuses=statuses)))
    e = effect(result, "dep30")
    assert e.received_minor == 0
    assert e.receipts_removed_minor == (177300 + 413700) * T
    assert "order:order_deposit" not in events_of(candidate(result, "dep30"), "downside")


def test_settled_cannot_be_claimed_for_a_payment_due_after_the_cancellation():
    result = run(with_downside(cancel(statuses=[{"event_id": "lab1", "status": "settled"}])))
    assert result.decision == "blocked_data_conflict"
    assert codes(result) == {"E-CANCELLATION-STATUS"}


def test_a_deferred_cost_that_may_fall_after_the_cancellation_needs_a_status():
    raw = plain()
    raw["strategy_space"]["extensions"] = [{"days": 0, "surcharge_bps": 0},
                                           {"days": 30, "surcharge_bps": 0}]
    result = run(with_downside(cancel(), raw=raw))
    assert result.decision == "needs_input"
    assert codes(result) == {"E-CANCELLATION-UNCLASSIFIED-COST"}


# ---------- U8 refinement: write-offs kept apart from damage ----------


@pytest.mark.parametrize("declared, amount, confirmed, still, capped", [
    ("open", None, 0, 350000, False),
    ("partly_written_off", 100000, 100000, 250000, False),
    ("partly_written_off", 400000, 350000, 0, True),
    ("written_off", None, 350000, 0, False),
])
def test_write_offs_are_owner_declared_and_separate(declared, amount, confirmed, still, capped):
    extra = {"unrecovered_spend": declared}
    if amount is not None:
        extra["written_off_amount"] = amount * T
    result = run(with_downside(cancel(**extra)))
    e = effect(result)
    assert e.unrecovered_spend_minor == 350000 * T
    assert e.confirmed_loss_minor == confirmed * T
    assert e.still_unrecovered_minor == still * T
    assert e.write_off_capped is capped
    assert e.cash_effect_minor == -550000 * T
    assert candidate(result, "accept_as_is").net_profit == 200000 * T


def test_zero_confirmed_loss_does_not_mean_zero_damage():
    e = effect(run(with_downside(cancel())))
    assert e.confirmed_loss_minor == 0
    assert e.unrecovered_spend_minor > 0 and e.cash_effect_minor < 0


def test_written_off_amount_needs_partly_written_off():
    with pytest.raises(ValidationError):
        EngineInput.model_validate(with_downside(cancel(written_off_amount=100 * T)))
    with pytest.raises(ValidationError):
        EngineInput.model_validate(with_downside(cancel(unrecovered_spend="partly_written_off")))


# ---------- U9 refinement: refunds against what was actually received ----------


def refund_cancel(bps):
    return cancel(cancellation_date="2026-12-09", advance_outcome="refunded", flows=[
        {"kind": "advance_refund", "date": "2026-12-15", "bps_of_received": bps,
         "certainty": "confirmed"}])


def deposit_dishonour(bps, certainty):
    return {"id": "DD", "mode": "not_cleared", "target_scope": "order",
            "target_event_id": "order_deposit",
            "recoveries": [{"date": "2026-12-12", "bps_of_target": bps, "via": "direct_payment",
                            "certainty": certainty}],
            "charges": [], "remainder": "outstanding"}


def test_full_refund_of_a_cleared_deposit_is_allowed():
    e = effect(run(with_downside(refund_cancel(10000))), "dep30")
    assert (e.refunded_minor, e.retained_minor) == (177300 * T, 0)


def test_unconfirmed_recovery_does_not_make_a_refund_eligible():
    raw = with_downside(refund_cancel(1000))
    raw["scenarios"]["downside"]["dishonours"] = [deposit_dishonour(10000, "expected")]
    result = run(raw)
    assert result.decision == "blocked_data_conflict"
    assert codes(result) == {"E-CANCELLATION-REFUND-EXCEEDS"}


def test_refund_within_a_confirmed_recovery_is_allowed_after_a_dishonour():
    raw = with_downside(refund_cancel(3000))
    raw["scenarios"]["downside"]["dishonours"] = [deposit_dishonour(4000, "confirmed")]
    e = effect(run(raw), "dep30")
    assert (e.refundable_received_minor, e.refunded_minor) == (70920 * T, 53190 * T)
    assert e.retained_minor == 17730 * T


def test_refund_entered_for_a_plan_without_a_deposit_is_not_applicable():
    e = effect(run(with_downside(refund_cancel(5000))), "accept_as_is")
    assert (e.refund_applicable, e.refunded_minor) == (False, 0)


def baseline_refund(amount, received_before):
    raw = plain()
    raw["known_cancellations"] = [cancel(
        target_scope="baseline", cancellation_date="2026-12-15", baseline_event_ids=["ar1"],
        statuses=[], advance_outcome="refunded", received_before_as_of=received_before,
        flows=[{"kind": "advance_refund", "date": "2026-12-16", "amount": amount,
                "certainty": "confirmed"}])]
    return run(raw)


def test_baseline_refund_up_to_money_already_received_is_allowed():
    e = effect(baseline_refund(30000 * T, 30000 * T), "accept_as_is", "base")
    assert (e.received_minor, e.refunded_minor, e.retained_minor) == (30000 * T, 30000 * T, 0)


def test_baseline_refund_above_money_received_is_blocked():
    result = baseline_refund(30001 * T, 30000 * T)
    assert result.decision == "blocked_data_conflict"
    assert codes(result) == {"E-CANCELLATION-REFUND-EXCEEDS"}


# ---------- partial cancellation, stresses (U6) and dishonour interaction ----------


def test_partial_cancellation_keeps_the_delivered_share_of_the_receipt():
    result = run(with_downside(cancel(kept_receipt_bps=4000)))
    e = effect(result)
    assert (e.receipts_removed_minor, e.receipts_kept_partial_minor) == (600000 * T, 240000 * T)
    option = candidate(result, "accept_as_is")
    assert events_of(option, "downside")["order:order_receipt_1"] == (date(2027, 1, 14), 240000 * T)
    assert option.scenarios["downside"].final_balance == 640000 * T


def test_remaining_events_keep_their_stress_and_new_flows_are_not_stressed():
    flows = [{"kind": "salvage_proceeds", "date": "2026-12-31", "amount": 1000 * T,
              "certainty": "expected"}]
    result = run(with_downside(
        cancel(kept_receipt_bps=5000, flows=flows,
               statuses=[{"event_id": "lab1", "status": "committed"}]),
        order_receipt_delay_days=10, cost_overrun_bps=1000))
    events = events_of(candidate(result, "accept_as_is"), "downside")
    assert events["order:order_receipt_1"] == (date(2027, 1, 24), 300000 * T)
    assert events["order:lab1"] == (date(2026, 12, 12), 55000 * T)
    assert events["order:X:salvage_proceeds:1"] == (date(2026, 12, 31), 1000 * T)


def test_a_dishonour_on_a_cancelled_receipt_is_not_applicable():
    raw = with_downside(cancel())
    raw["scenarios"]["downside"]["dishonours"] = [{
        "id": "DR", "mode": "not_cleared", "target_scope": "order",
        "target_event_id": "order_receipt_1", "recoveries": [], "charges": [],
        "remainder": "outstanding"}]
    option = candidate(run(raw), "accept_as_is")
    assert option.scenarios["downside"].dishonours[0].applicable is False


def test_recorded_cancellation_applies_in_every_scenario_and_the_delay_scan():
    result = run(load("C5")["input"])
    option = candidate(result, "accept_as_is")
    for metrics in option.scenarios.values():
        assert metrics.cancellations[0].source == "recorded"
        assert metrics.final_balance == 800000 * T
    assert option.tolerance is not None


def test_the_same_accepted_order_cannot_be_cancelled_twice():
    raw = load("C5")["input"]
    raw = copy.deepcopy(raw)
    raw["scenarios"]["downside"]["cancellations"] = [
        raw["known_cancellations"][0] | {"id": "C5b"}]
    result = run(raw)
    assert result.decision == "blocked_data_conflict"
    assert codes(result) == {"E-DUPLICATE-CANCELLATION"}


def test_a_what_if_cancellation_before_as_of_is_rejected():
    result = run(with_downside(cancel(cancellation_date="2026-11-30")))
    assert codes(result) >= {"E-DATE-IN-PAST"}


def test_cancellation_flow_dates_extend_the_horizon():
    flows = [{"kind": "salvage_proceeds", "date": "2027-06-30", "amount": 1000 * T,
              "certainty": "expected"}]
    result = run(with_downside(cancel(flows=flows)))
    assert result.horizon_end == date(2027, 6, 30)


def test_overdue_unpaid_receivable_does_not_infer_receipt_or_refundable_amount():
    raw = copy.deepcopy(load("C5")["input"])
    # Baseline event ar1 is due 2026-12-20 (150,000 BDT); cancel on 2026-12-25 with explicit unpaid status.
    raw["baseline_events"][2]["date"] = "2026-12-28"  # ap9 due after cancellation
    raw["known_cancellations"][0]["cancellation_date"] = "2026-12-25"
    raw["known_cancellations"][0]["statuses"] = [
        {"event_id": "ar1", "status": "unpaid"},
        {"event_id": "ap9", "status": "committed"},
    ]
    result = run(raw)
    assert result.decision != "blocked_data_conflict"
    e = effect(result, scenario="base")
    assert e.received_minor == 0
    assert e.refundable_received_minor == 0
    assert e.receipts_removed_minor == 150000 * T
    assert "baseline:ar1" not in events_of(candidate(result, "accept_as_is"), "base")

    # Attempting to refund against an overdue unpaid receivable must be rejected.
    raw_refund = copy.deepcopy(raw)
    raw_refund["known_cancellations"][0]["advance_outcome"] = "refunded"
    raw_refund["known_cancellations"][0]["flows"] = [
        {"kind": "advance_refund", "date": "2026-12-26", "amount": 1000 * T, "certainty": "confirmed"}
    ]
    refund_result = run(raw_refund)
    assert refund_result.decision == "blocked_data_conflict"
    assert codes(refund_result) == {"E-CANCELLATION-REFUND-EXCEEDS"}



def test_recorded_cancellation_flows_apply_without_forecastable_baseline_events():
    result = run(with_downside(cancel(
        target_scope="baseline",
        baseline_event_ids=[],
        statuses=[],
        flows=[{"kind": "salvage_proceeds", "date": "2026-12-11", "amount": 500,
                "certainty": "confirmed"}],
    )))

    cancellation = effect(result)
    assert cancellation.applicable
    assert cancellation.cash_effect_minor == 500
