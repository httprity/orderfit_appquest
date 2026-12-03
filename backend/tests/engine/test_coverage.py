"""P-06 (engine-0.5.0): baseline coverage decides whether a verdict is final, qualified or withheld.

Hand-calculated dates use the audit base case (test_audit_hand_cases.BASE):
as of 1 Dec 2026; delivery 15 Dec + 30 days = final receipt 14 Jan 2027; supplier payment 5 Dec
(deferrable), labour 12 Dec; no scenario delays. The order as offered is cash-infeasible
(H1), so the calculated decision is decline_or_renegotiate.
"""

import copy
import json

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import analyse
from orderfit_mobile.engine.coverage import required_through
from orderfit_mobile.engine.evaluation import evaluate
from orderfit_mobile.engine.models import EngineInput, Strategy

from .coverage_assumption import RECORDS_CONFIRMED
from .reference_adapter import ROOT, fixture_input, load
from .test_audit_hand_cases import BASE, T

FIXTURES = ROOT


def run(raw):
    return analyse(EngineInput.model_validate(raw))


def base(coverage=None, **changes):
    raw = copy.deepcopy(BASE)
    raw.update(copy.deepcopy(changes))
    if coverage is not None:
        raw["baseline_coverage"] = coverage
    return raw


def cov(result):
    return result.diagnostics["coverage"]


def codes(result):
    return [e["code"] for e in result.diagnostics["escalations"]]


def figures(result):
    """Everything the cash simulation produced; must not depend on coverage."""
    body = result.model_dump(mode="json")
    return json.dumps(
        {k: body[k] for k in ("catalogue", "horizon_end", "tolerance")}, sort_keys=True
    )


def fixture(folder, case_id):
    return json.loads((FIXTURES / folder / f"{case_id}.json").read_text(encoding="utf-8"))


# ---------- required-through date ----------


def test_required_through_is_the_final_receipt_for_the_base_case():
    result = run(base())
    assert cov(result)["required_through"] == "2027-01-14"
    assert cov(result)["required_by"].startswith("order_final_receipt (accept_as_is")


def test_severe_delay_extends_the_requirement():
    severe = {"order_receipt_delay_days": 20}
    result = run(base(scenarios={"downside": {}, "severe": severe}))
    # 14 Jan 2027 + 20 days = 3 Feb 2027
    assert cov(result)["required_through"] == "2027-02-03"
    assert "severe" in cov(result)["required_by"]


def test_tolerance_scan_is_not_a_verdict_scenario():
    assert cov(run(base(scan_days=90)))["required_through"] == "2027-01-14"


def test_baseline_entries_never_extend_or_prove_coverage():
    raw = base(scenarios={"downside": {}, "severe": {"ar_delay_days": 30}})
    raw["baseline_events"].append(
        {
            "id": "ar2",
            "date": "2027-05-01",
            "amount": 10 * T,
            "direction": "in",
            "kind": "ar_collection",
            "certainty": "expected",
        }
    )
    c = cov(run(raw))
    assert c["required_through"] == "2027-01-14"
    assert c["estimated_through"] == "2027-05-01"
    assert c["status"] == "unverified"


def test_supplier_extension_extends_the_requirement_for_that_plan():
    raw = base()
    row = evaluate(raw, Strategy("plan", ext_days=45), {}, False)
    # sup1 is deferrable: 5 Dec + 45 days = 19 Jan 2027, after the final receipt on 14 Jan.
    assert required_through(raw, [row])[0].isoformat() == "2027-01-19"


def test_recommended_terms_with_later_obligations_need_coverage_too():
    # Without the order the business is fine; the order as offered breaches on 10 Dec
    # (500,000 - 350,000 - 200,000 < 100,000). Moving the supplier payment 45 days fixes it:
    # 500,000 - 200,000 - 50,000 + 150,000 + 600,000 - 350,000 on 19 Jan = 650,000.
    exts = [{"days": 0, "surcharge_bps": 0}, {"days": 45, "surcharge_bps": 0}]
    space = dict(BASE["strategy_space"], extensions=exts)
    raw = base(coverage={"complete_through": "2027-01-14"}, strategy_space=space)
    result = run(raw)
    c = cov(result)
    assert result.diagnostics["calculated_decision"] == "accept_with_changes"
    assert "45" in result.diagnostics["calculated_recommended"]
    assert c["required_through"] == "2027-01-19" and "supplier_payment" in c["required_by"]
    assert (c["status"], c["gap_days"], result.decision) == ("incomplete", 5, "needs_input")
    raw["baseline_coverage"] = {"complete_through": "2027-01-19"}
    final = run(raw)
    assert final.decision == "accept_with_changes" and cov(final)["status"] == "complete"
    assert figures(final) == figures(result)


def test_recorded_dishonour_recovery_extends_the_requirement():
    raw = fixture("dishonour", "D2")["input"]
    c = cov(run(raw))
    assert c["required_through"] == "2027-02-10"
    assert c["required_by"].startswith("cheque_recovery")  # the recovery on 10 Feb 2027
    short = run(dict(raw, baseline_coverage={"complete_through": "2027-01-31"}))
    assert (cov(short)["status"], cov(short)["gap_days"]) == ("incomplete", 10)
    covered = run(dict(raw, baseline_coverage={"complete_through": "2027-02-10"}))
    assert cov(covered)["status"] == "complete"


def test_hypothetical_cancellation_flow_extends_the_requirement():
    raw = fixture("cancellation", "C2")["input"]
    raw["scenarios"]["downside"]["cancellations"][0]["flows"][1]["date"] = "2027-02-20"
    c = cov(run(raw))
    assert c["required_through"] == "2027-02-20"
    assert c["required_by"] == "salvage_proceeds (accept_as_is, downside)"


# ---------- coverage states ----------


def test_entries_without_a_statement_are_unverified_and_withheld():
    result = run(base())
    c = cov(result)
    assert (c["status"], c["basis"], c["covered_through"]) == ("unverified", "estimated", None)
    assert c["estimated_through"] == "2026-12-20" and c["estimated_gap_days"] == 25
    assert c["gap_days"] == 44  # 1 Dec 2026 to 14 Jan 2027: nothing confirmed
    assert result.decision == "needs_input" and result.recommended is None
    assert result.diagnostics["decision_status"] == "withheld"
    assert codes(result)[0] == "E-COVERAGE-UNVERIFIED"


def test_one_far_future_entry_does_not_establish_coverage():
    raw = base(
        baseline_events=[
            {
                "id": "rent",
                "date": "2027-06-30",
                "amount": 1 * T,
                "direction": "out",
                "kind": "rent",
                "certainty": "confirmed",
            },
        ]
    )
    result = run(raw)
    c = cov(result)
    assert c["estimated_through"] == "2027-06-30" and c["estimated_gap_days"] == 0
    assert c["status"] == "unverified" and result.decision == "needs_input"


def test_no_records_and_no_statement_is_missing():
    result = run(base(baseline_events=[]))
    assert (cov(result)["status"], cov(result)["gap_days"]) == ("missing", 44)
    assert codes(result)[0] == "E-NO-BASELINE-DATA"
    assert result.decision == "needs_input"
    assert any(f["code"] == "W-BASELINE-COVERAGE" for f in result.diagnostics["flags"])


def test_confirmed_zero_future_obligations_gives_a_final_verdict():
    result = run(base(coverage={"complete_through": "2027-01-14"}, baseline_events=[]))
    assert cov(result)["status"] == "complete" and cov(result)["basis"] == "confirmed"
    assert result.diagnostics["decision_status"] == "final"
    assert result.decision == result.diagnostics["calculated_decision"]
    assert not any(c.startswith("E-COVERAGE") or c.endswith("BASELINE-DATA") for c in codes(result))


@pytest.mark.parametrize(
    "through,status,gap",
    [
        ("2027-01-14", "complete", 0),
        ("2027-01-13", "incomplete", 1),
        ("2026-11-30", "incomplete", 44),
    ],
)
def test_confirmation_boundary(through, status, gap):
    c = cov(run(base(coverage={"complete_through": through})))
    assert (c["status"], c["gap_days"]) == (status, gap)


def test_acknowledgement_qualifies_but_never_confirms():
    result = run(base(coverage={"gap_acknowledged_through": "2027-01-14"}))
    c = cov(result)
    assert c["status"] == "acknowledged_gap" and not c["blocking"]
    assert (c["basis"], c["covered_through"], c["gap_days"]) == ("estimated", None, 44)
    assert result.decision == result.diagnostics["calculated_decision"] == "decline_or_renegotiate"
    assert result.diagnostics["decision_status"] == "qualified"
    reason = result.diagnostics["escalations"][0]
    assert reason["code"] == "E-COVERAGE-ACKNOWLEDGED"
    assert (reason["required_through"], reason["gap_days"]) == ("2027-01-14", 44)
    assert "not a guarantee" in reason["message"]


def test_partial_confirmation_plus_acknowledgement():
    raw = base(
        coverage={"complete_through": "2026-12-31", "gap_acknowledged_through": "2027-01-14"}
    )
    c = cov(run(raw))
    assert (c["status"], c["covered_through"], c["gap_days"]) == (
        "acknowledged_gap",
        "2026-12-31",
        14,
    )


def test_short_acknowledgement_is_not_enough():
    result = run(base(coverage={"gap_acknowledged_through": "2027-01-13"}))
    assert result.decision == "needs_input"
    assert (
        "acknowledgement covers only through 2027-01-13"
        in result.diagnostics["escalations"][0]["message"]
    )


def test_what_if_beyond_the_acknowledged_date_asks_again():
    ack = {"gap_acknowledged_through": "2027-01-14"}
    assert run(base(coverage=ack)).diagnostics["decision_status"] == "qualified"
    later = {"downside": {}, "severe": {"order_receipt_delay_days": 20}}
    asked = run(base(coverage=ack, scenarios=later))
    assert asked.decision == "needs_input" and cov(asked)["required_through"] == "2027-02-03"
    covered = run(base(coverage={"gap_acknowledged_through": "2027-02-03"}, scenarios=later))
    assert covered.diagnostics["decision_status"] == "qualified"


# ---------- calculated findings stay visible ----------


def test_known_unsafe_order_keeps_its_findings_when_withheld():
    withheld = run(base())
    final = run(base(coverage=dict(RECORDS_CONFIRMED)))
    d = withheld.diagnostics
    assert (withheld.decision, d["calculated_decision"]) == (
        "needs_input",
        "decline_or_renegotiate",
    )
    assert final.decision == "decline_or_renegotiate"
    as_is = next(c for c in withheld.catalogue if c.strategy.id == "accept_as_is")
    assert not as_is.scenarios["base"].feasible and as_is.scenarios["base"].max_funding_gap > 0
    assert d["minimum_change"] == final.diagnostics["minimum_change"]
    assert codes(withheld)[1:] == codes(final)  # the coverage reason is added, nothing removed
    assert d["alerts"] == final.diagnostics["alerts"]


def test_cash_figures_are_identical_in_every_coverage_state():
    states = [
        None,
        {"gap_acknowledged_through": "2027-01-14"},
        dict(RECORDS_CONFIRMED),
        {"complete_through": "2026-12-01"},
    ]
    results = [run(base(coverage=s)) for s in states]
    assert len({figures(r) for r in results}) == 1
    assert {r.diagnostics["calculated_decision"] for r in results} == {"decline_or_renegotiate"}


def test_coverage_results_are_deterministic():
    first, second = run(base()), run(base())
    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_coverage_reason_comes_first_for_the_needs_input_message():
    assert codes(run(base()))[0] == "E-COVERAGE-UNVERIFIED"


def test_value_of_information_ignores_the_coverage_gate():
    alternatives = [
        {"label": "30 days", "patch": {"order.terms.days": 30}},
        {"label": "0 days", "patch": {"order.terms.days": 0}},
    ]
    uncertain = [{"id": "terms", "alternatives": alternatives}]
    space = dict(
        BASE["strategy_space"],
        extensions=[{"days": 0, "surcharge_bps": 0}, {"days": 45, "surcharge_bps": 0}],
    )
    withheld = run(base(strategy_space=space, uncertain_inputs=uncertain))
    final = run(
        base(coverage=dict(RECORDS_CONFIRMED), strategy_space=space, uncertain_inputs=uncertain)
    )
    assert withheld.diagnostics["voi"] == final.diagnostics["voi"]
    assert withheld.diagnostics["decision_status"] == "withheld"


def test_coverage_dates_are_business_dates():
    with pytest.raises(ValidationError):
        EngineInput.model_validate(base(coverage={"complete_through": "1999-12-31"}))


def test_absent_coverage_does_not_change_the_input_hash():
    raw = base()
    stated_none = dict(raw, baseline_coverage=None)
    assert run(raw).input_hash == run(stated_none).input_hash


# ---------- existing fixtures without a coverage statement ----------


@pytest.mark.parametrize("label", ["OF-03", "OF-13", "RINA", "PX-01"])
def test_reference_cases_without_a_statement_are_withheld_with_identical_figures(label):
    expected = json.loads((ROOT / "expected" / f"{label}.json").read_text(encoding="utf-8"))
    withheld = analyse(fixture_input(load(label), coverage=False))
    final = analyse(fixture_input(load(label)))
    assert withheld.diagnostics["calculated_decision"] == expected["decision"]
    assert withheld.diagnostics["calculated_recommended"] == expected.get("recommended")
    assert withheld.decision == "needs_input" and cov(withheld)["status"] == "unverified"
    assert figures(withheld) == figures(final)


@pytest.mark.parametrize("case_id", ["D6f", "D6h"])
def test_dishonour_fixtures_without_a_statement_are_withheld(case_id):
    data = fixture("dishonour", case_id)
    result = run(data["input"])
    assert result.diagnostics["calculated_decision"] == data["expect"]["decision"]
    assert result.decision == "needs_input"
