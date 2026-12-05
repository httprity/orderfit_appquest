"""The integration reference fixtures (docs/appquest/integration/fixtures/) are what the engine
returns, and their key figures are right by hand.

Revised-product orders (as of 16 Dec 2026, opening 18,90,000, reserve 6,50,000, existing
payments 9,80,000 on 17 Dec; figures in taka, the fixtures are in paisa):

- Mitali: +1,20,000 advance on 16 Dec; 17 Dec 18,90,000 + 1,20,000 - 9,80,000 - 1,80,000 =
  8,50,000; 18 Dec - 1,00,000 - 20,000 = 7,30,000 (lowest): 80,000 above the reserve. Safe.
- Nahar: 17 Dec 9,10,000 - 2,00,000 = 7,10,000; 21 Dec - 1,00,000 - 28,000 = 5,82,000:
  68,000 below the reserve. An advance on the saved advance date (18 Dec) needs exactly
  68,000 (9.38% shown, rounded up). 10% upfront (72,500) leaves 4,500 above the reserve.
- Shapla: other costs not entered: Review (withheld). With 0 entered: 7,28,000, +78,000.
- Apon: 17 Dec 9,10,000 - 4,40,000 = 4,70,000 is already below the reserve before an advance
  on 18 Dec can arrive: no advance on that date works (proven). Paid on 16 Dec it needs
  4,40,000 (54.32%), outside the 30% policy. Supplier paid on 30 Jan: 28 Dec
  4,70,000 - 40,000 = 4,30,000, -2,20,000. Financing of 3,00,000 on 16 Dec: 5,10,000, -1,40,000.
"""

import json
from pathlib import Path

import pytest

from orderfit_mobile.engine import analyse, fit_order, required_coverage, summarize
from orderfit_mobile.engine.fitting import FitRequest
from orderfit_mobile.engine.models import EngineInput

from .generate_integration_fixtures import COVERAGE_STATES, FIT_EXAMPLES, OUT, with_coverage
from .integration_cases import SEEDS, T, seeded_input


def stored(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def order(order_id, **kw):
    return EngineInput.model_validate(seeded_input(order_id, **kw))


@pytest.mark.parametrize("order_id", list(SEEDS))
def test_revised_fixture_matches_engine(order_id):
    assert stored(f"revised/{order_id}.input.json") == json.loads(
        json.dumps(seeded_input(order_id)))
    assert stored(f"revised/{order_id}.summary.json") == summarize(
        analyse(order(order_id))).model_dump(mode="json")


def test_seeded_orders_by_hand():
    mitali = summarize(analyse(order("OF-2841")))
    assert (mitali.status, mitali.current_plan.headline.lowest_cash_minor,
            mitali.current_plan.headline.above_reserve_minor) == ("safe", 730000 * T, 80000 * T)
    nahar = summarize(analyse(order("OF-2839")))
    assert nahar.status == "adjust" and nahar.current_plan.headline.above_reserve_minor == -68000 * T
    assert nahar.recommended_plan.advance_minor == 68000 * T
    assert nahar.minimum_advance.within_policy_display_bps == 938
    assert str(nahar.recommended_plan.advance_date) == "2026-12-18"
    assert nahar.legacy.recommended_plan_id == "dep100"  # the grid's answer: a 100% advance
    assert "LEGACY_RECOMMENDATION_DIFFERS" in nahar.legacy.differences
    shapla = summarize(analyse(order("OF-2836")))
    assert (shapla.status, shapla.verdict, shapla.missing_inputs) == (
        "review", "withheld", ["cost:other"])
    zero = summarize(analyse(order("OF-2836", other=0)))
    assert (zero.status, zero.current_plan.headline.above_reserve_minor) == ("safe", 78000 * T)
    apon = summarize(analyse(order("OF-2832")))
    assert (apon.status, apon.minimum_advance.status) == ("unsafe", "proven_infeasible")


def test_fit_examples_match_engine_and_hand():
    fits = stored("revised/fit_examples.json")
    assert set(fits) == set(FIT_EXAMPLES)
    for name, (order_id, request) in FIT_EXAMPLES.items():
        response = fit_order(order(order_id), FitRequest.model_validate(request))
        assert fits[name]["response"] == response.model_dump(mode="json"), name
    r = {k: v["response"] for k, v in fits.items()}

    def head(name):
        return r[name]["result"]["current_plan"]["headline"]["above_reserve_minor"]

    assert head("nahar_10pct_upfront_saved_date") == head("nahar_advance_amount_72500") == 4500 * T
    assert r["nahar_minimum_advance"]["minimum_advance"]["within_policy_minor"] == 68000 * T
    assert r["apon_minimum_advance_saved_date"]["minimum_advance"]["status"] == "proven_infeasible"
    early = r["apon_minimum_advance_16_dec"]
    assert early["result_role"] == "minimum_outside_policy"
    assert early["minimum_advance"]["financial_minor"] == 440000 * T
    assert head("apon_supplier_paid_30_jan") == -220000 * T
    assert head("apon_hypothetical_financing_300000") == -140000 * T


def test_legacy_coverage_states():
    legacy = stored("legacy/of01_engine_input.json")
    states = stored("legacy/of01_coverage_states.json")
    expected = {
        "not_stated": ("review", "withheld"),
        "confirmed_too_short": ("review", "withheld"),
        "confirmed_one_day_short": ("review", "withheld"),
        "confirmed_exactly": ("safe", "final"),
        "gap_acknowledged": ("safe", "qualified"),
    }
    for name, cov in COVERAGE_STATES.items():
        ei = with_coverage(legacy, cov)
        summary = summarize(analyse(ei))
        assert states[name]["summary"] == summary.model_dump(mode="json"), name
        assert states[name]["required_coverage"] == required_coverage(ei).model_dump(mode="json")
        assert (summary.status, summary.verdict) == expected[name], name
        assert str(required_coverage(ei).required_through) == "2027-01-27"


def test_fixture_directory_has_a_readme():
    assert (Path(OUT) / "README.md").is_file()


def test_nahar_forty_percent_violates_thirty_percent_fixture_policy():
    preview = fit_order(order("OF-2839"), FitRequest.model_validate({"advance": {"bps": 4000}}))
    plan = preview.result.current_plan
    assert plan.advance_bps == 4000
    assert [violation["rule"] for violation in plan.policy_violations] == ["MAX_ADVANCE"]
    assert not plan.eligible_to_accept
