"""EN-07 cheque dishonour: reference fixtures D1-D6 and focused engine tests.

Fixtures live in docs/architecture/orderfit/fixtures/dishonour/. Their expected values are
the hand calculations in docs/architecture/orderfit/EN-07-RESEARCH.md section 7; the tests
below check the engine against them and never regenerate them. Amounts are minor units.
"""

import copy
import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import analyse
from orderfit_mobile.engine.dishonour import add_months, recovery_amounts
from orderfit_mobile.engine.models import EngineInput, Stress

from .coverage_assumption import confirmed
from .test_audit_hand_cases import BASE

FIXTURES = (
    Path(__file__).resolve().parents[3] / "docs/architecture/orderfit/fixtures/dishonour"
)
T = 100


def load(case_id):
    return json.loads((FIXTURES / f"{case_id}.json").read_text(encoding="utf-8"))


def run(raw):
    # P-06 test assumption: records confirmed unless the input states coverage itself.
    return analyse(EngineInput.model_validate(confirmed(raw)))


def candidate(result, key):
    return next(c for c in result.catalogue if c.strategy.id == key)


def d_base():
    case = copy.deepcopy(BASE)
    case["opening_balance"] = 800_000 * T
    return case


def ar1_dishonour(**extra):
    return {"id": "X", "mode": "not_cleared", "target_scope": "baseline",
            "target_event_id": "ar1", "recoveries": [], "charges": [],
            "remainder": "outstanding"} | extra


def events_of(option, scenario):
    return {f"{e.scope}:{e.id}": (e.date, e.amount) for e in option.events[scenario]}


# ---------- reference fixtures (D1-D6) ----------

CASES = sorted(p.stem for p in FIXTURES.glob("*.json"))


def test_all_fourteen_reference_fixtures_are_present():
    assert CASES == ["D1", "D2", "D3", "D4", "D5", "D6a", "D6b", "D6c", "D6d", "D6e", "D6f",
                     "D6g", "D6h", "D6i"]


@pytest.mark.parametrize("case_id", CASES)
def test_reference_fixture(case_id):
    fixture = load(case_id)
    expect = fixture["expect"]
    result = run(fixture["input"])
    if "decision" in expect:
        assert result.decision == expect["decision"]
    if "escalation_codes" in expect:
        codes = {e["code"] for e in result.diagnostics["escalations"]}
        assert codes == set(expect["escalation_codes"])
    if "flag_codes" in expect:
        flags = {f["code"] for f in result.diagnostics.get("flags", [])
                 if f["code"].startswith("W-REPRESENTMENT")}
        assert flags == set(expect["flag_codes"])
    for key, scenarios in expect.get("candidates", {}).items():
        option = candidate(result, key)
        for name, wanted in scenarios.items():
            if name == "net_profit":
                assert option.net_profit == wanted, key
                continue
            metrics = option.scenarios[name].model_dump(mode="json")
            for field, value in wanted.items():
                if field == "dishonours" and value is not None:
                    got = metrics["dishonours"]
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


# ---------- no dishonour: identical inputs and hashes ----------

def test_no_dishonour_input_hash_is_unchanged_by_empty_lists():
    plain = run(d_base())
    empty = copy.deepcopy(d_base())
    empty["known_dishonours"] = []
    empty["scenarios"]["downside"]["dishonours"] = []
    assert run(empty).input_hash == plain.input_hash
    assert Stress(dishonours=[]).dishonours is None


def test_no_dishonour_results_carry_no_dishonour_reporting():
    result = run(d_base())
    for option in result.catalogue:
        assert all(m.dishonours is None for m in option.scenarios.values())
    assert "dishonours" not in json.dumps(result.diagnostics)


def test_dishonour_results_are_deterministic():
    raw = load("D3")["input"]
    first, second = run(raw), run(raw)
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.calculator_version == "engine-0.7.0"


# ---------- model-level input rules ----------

@pytest.mark.parametrize(
    "patch,message",
    [
        ({"target_scope": "order", "target_event_id": "order_receipt_1",
          "recoveries": [{"date": "2027-02-01", "amount": 1, "via": "other",
                          "certainty": "assumed"}]}, "bps_of_target"),
        ({"recoveries": [{"date": "2027-01-01", "bps_of_target": 6000, "via": "other",
                          "certainty": "assumed"},
                         {"date": "2027-01-02", "bps_of_target": 5000, "via": "other",
                          "certainty": "assumed"}]}, "exceed"),
        ({"reversal_date": "2026-12-25"}, "no reversal fields"),
        ({"mode": "reversed"}, "reversal_date"),
        ({"mode": "reversed", "target_scope": None, "target_event_id": None,
          "reversal_date": "2026-12-03"}, "either a target or a reversed_amount"),
        ({"target_scope": "order", "target_event_id": "ar1"}, "order target"),
        ({"recoveries": [{"date": "2027-01-01", "via": "other", "certainty": "assumed"}]},
         "exactly one"),
        ({"remainder": None}, "remainder"),
    ],
)
def test_invalid_dishonour_shapes_are_rejected(patch, message):
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(**patch)]
    with pytest.raises(ValidationError, match=message):
        EngineInput.model_validate(case)


def test_recovery_and_charge_amounts_must_be_positive():
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(
        charges=[{"date": "2026-12-20", "amount": 0, "certainty": "confirmed"}])]
    with pytest.raises(ValidationError):
        EngineInput.model_validate(case)


# ---------- engine-level validation not covered by fixtures ----------

@pytest.mark.parametrize(
    "dishonour,code",
    [
        (ar1_dishonour(charges=[{"date": "2026-11-30", "amount": 1, "certainty": "confirmed"}]),
         "E-DATE-IN-PAST"),
        (ar1_dishonour(mode="reversed", reversal_date="2026-12-19"), "E-DATE-ORDER"),
        (ar1_dishonour(recoveries=[
            {"date": "2026-12-22", "amount": 100, "via": "other", "certainty": "assumed"},
            {"date": "2026-12-23", "bps_of_target": 100, "via": "other",
             "certainty": "assumed"}]), "E-INVALID-RECOVERY"),
        (ar1_dishonour(target_event_id="nope"), "E-INVALID-TARGET"),
    ],
)
def test_engine_validation_blocks(dishonour, code):
    case = d_base()
    case["known_dishonours"] = [dishonour]
    result = run(case)
    assert result.decision == "blocked_data_conflict"
    assert code in {e["code"] for e in result.diagnostics["escalations"]}


def test_recovery_reference_already_in_baseline_is_a_duplicate():
    case = d_base()
    case["baseline_events"].append({"id": "later", "date": "2026-12-30", "amount": 15_000_000,
                                    "direction": "in", "kind": "ar_collection",
                                    "certainty": "expected", "invoice_ref": "CHQ-501"})
    case["known_dishonours"] = [ar1_dishonour(recoveries=[
        {"date": "2026-12-30", "amount": 15_000_000, "via": "direct_payment",
         "certainty": "expected", "recovery_ref": "CHQ-501"}])]
    codes = {e["code"] for e in run(case).diagnostics["escalations"]}
    assert codes == {"E-DUPLICATE-RECOVERY"}


def test_recorded_and_what_if_on_the_same_receipt_is_a_duplicate():
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(id="known")]
    case["scenarios"]["downside"] = {"dishonours": [ar1_dishonour(id="what-if")]}
    codes = {e["code"] for e in run(case).diagnostics["escalations"]}
    assert codes == {"E-DUPLICATE-DISHONOUR"}


def test_the_same_what_if_may_appear_in_downside_and_severe():
    case = d_base()
    what_if = ar1_dishonour(id="W", recoveries=[
        {"date": "2026-12-30", "amount": 15_000_000, "via": "direct_payment",
         "certainty": "expected"}])
    case["scenarios"] = {"downside": {"dishonours": [what_if]},
                         "severe": {"dishonours": [what_if]}}
    result = run(case)
    assert result.decision != "blocked_data_conflict"
    option = candidate(result, "accept_as_is")
    assert option.scenarios["base"].dishonours is None
    assert option.scenarios["severe"].dishonours[0].source == "what_if"


# ---------- reversal, rounding and stress interactions ----------

def test_reversal_of_a_receipt_inside_the_horizon_keeps_the_credit():
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(mode="reversed", reversal_date="2026-12-27")]
    option = candidate(run(case), "accept_as_is")
    events = events_of(option, "base")
    assert events["baseline:ar1"] == (date(2026, 12, 20), 15_000_000)
    assert events["baseline:X:return"] == (date(2026, 12, 27), 15_000_000)
    base = option.scenarios["base"]
    # 20 Dec close 350,000; 27 Dec 200,000; 14 Jan +600,000 = 800,000
    assert (base.final_balance, base.lowest_balance) == (80_000_000, 20_000_000)
    assert base.lowest_date == date(2026, 12, 12)


def test_bps_recoveries_that_sum_to_one_hundred_percent_are_exact():
    # 100,001 minor split 33.33 % / 33.33 % / 33.34 %: half-up gives 33,330 + 33,330, and
    # the last share takes the exact remainder 33,341 (half-up alone would give 33,340).
    shares = [{"bps_of_target": 3333}, {"bps_of_target": 3333}, {"bps_of_target": 3334}]
    assert recovery_amounts(100_001, shares) == [33_330, 33_330, 33_341]
    assert sum(recovery_amounts(100_001, shares)) == 100_001


def test_partial_bps_recoveries_use_half_up_and_leave_the_rest_outstanding():
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(recoveries=[
        {"date": "2026-12-22", "bps_of_target": 3333, "via": "direct_payment",
         "certainty": "expected"},
        {"date": "2026-12-23", "bps_of_target": 3333, "via": "direct_payment",
         "certainty": "expected"}])]
    effect = candidate(run(case), "accept_as_is").scenarios["base"].dishonours[0]
    # 15,000,000 x 33.33 % = 4,999,500 exactly, twice; the shares do not sum to 100 %, so
    # no remainder rule applies and 5,001,000 stays outstanding.
    assert effect.recovered_minor == 2 * 4_999_500
    assert effect.unrecovered_minor == effect.outstanding_receivable_minor == 5_001_000


def test_order_receipt_dishonour_is_excluded_from_delay_and_haircut():
    case = d_base()
    case["scenarios"]["downside"] = {
        "order_receipt_delay_days": 10, "order_receipt_haircut_bps": 2000,
        "dishonours": [{"id": "OR", "mode": "not_cleared", "target_scope": "order",
                        "target_event_id": "order_receipt_1",
                        "recoveries": [{"date": "2027-02-01", "bps_of_target": 10000,
                                        "via": "direct_payment", "certainty": "expected"}],
                        "charges": [], "remainder": "outstanding"}]}
    option = candidate(run(case), "accept_as_is")
    events = events_of(option, "downside")
    assert "order:order_receipt_1" not in events
    assert events["order:OR:recovery:1"] == (date(2027, 2, 1), 60_000_000)  # no 20 % haircut
    assert option.scenarios["downside"].final_balance == 95_000_000
    assert option.net_profit == 20_000_000  # base profit semantics unchanged


def test_dishonour_does_not_change_base_profit_or_order_attribution():
    plain = candidate(run(d_base()), "accept_as_is")
    d2 = candidate(run(load("D2")["input"]), "accept_as_is")
    assert d2.net_profit == plain.net_profit
    assert d2.profit_before_financing == plain.profit_before_financing
    assert d2.scenarios["base"].dishonours[0].attributed_to == "order"


def test_legal_deadlines_never_create_recovery_events():
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(return_reason_code=1,
                                              cheque_issue_date="2026-11-20")]
    option = candidate(run(case), "accept_as_is")
    kinds = {e.kind for e in option.events["base"]}
    assert "cheque_recovery" not in kinds
    assert option.scenarios["base"].dishonours[0].unrecovered_minor == 15_000_000


def test_recovery_dates_extend_the_horizon():
    case = d_base()
    case["known_dishonours"] = [ar1_dishonour(recoveries=[
        {"date": "2027-06-30", "amount": 15_000_000, "via": "legal_recovery",
         "certainty": "assumed"}])]
    result = run(case)
    assert result.horizon_end >= date(2027, 6, 30)
    assert candidate(result, "accept_as_is").scenarios["base"].final_balance == 95_000_000


def test_add_months_clamps_to_the_last_day_of_the_month():
    assert add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)
    assert add_months(date(2026, 7, 15), 6) == date(2027, 1, 15)
    assert add_months(date(2027, 8, 31), 6) == date(2028, 2, 29)
