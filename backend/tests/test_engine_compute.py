import json
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest

from orderfit_mobile.engine import ENGINE_VERSION
from orderfit_mobile.engine.models import Result
from orderfit_mobile.services.evaluations import (
    EvaluationNonVerdictError,
    compute_order_evaluation,
)

FIXTURES = Path(__file__).resolve().parents[2] / "docs" / "architecture" / "orderfit" / "fixtures"


def _load_of01_snapshot_payload() -> dict:
    case = json.loads((FIXTURES / "cases" / "OF-01.json").read_text(encoding="utf-8"))
    # Map OF-01 reference inputs into the mobile confirmed snapshot shape.
    # OF-01 has 3 incremental supplier costs; mobile OrderView supports 1 supplier_cost
    # while remaining scheduled costs are represented as business obligations.
    order_costs = case["order"]["costs"]
    first_cost = order_costs[0]
    extra_obligations = [
        {
            "id": str(uuid4()),
            "revision": 1,
            "direction": "out",
            "amount_minor": str(c["amount"]),
            "event_date": c["date"],
            "description": c["id"],
            "source": "Synthetic cost",
        }
        for c in order_costs[1:]
    ]
    baseline_obligations = [
        {
            "id": str(uuid4()),
            "revision": 1,
            "direction": ev["direction"],
            "amount_minor": str(ev["amount"]),
            "event_date": ev["date"],
            "description": ev["id"],
            "source": f"Baseline {ev['kind']} ({ev.get('certainty', 'confirmed')})",
            "kind": ev["kind"],
            "certainty": ev.get("certainty", "confirmed"),
            "invoice_ref": ev.get("invoice_ref"),
        }
        for ev in case["baseline_events"]
    ]
    # OF-01 anchors terms on delivery (2026-11-28) + 15d = 2026-12-13;
    # mobile anchor is order_date (2026-11-02) + 41d = 2026-12-13.
    payment_days = (
        date.fromisoformat(case["order"]["anchor_dates"]["delivery"])
        - date.fromisoformat(case["order"]["anchor_dates"]["order"])
    ).days + case["order"]["terms"]["days"]
    return {
        "order_id": str(uuid4()),
        "business_id": str(uuid4()),
        "order_version": 1,
        "input_version": 1,
        "financial_revision": 1,
        "records_coverage": {"complete_through": "2027-01-27"},
        "order": {
            "id": str(uuid4()),
            "business_id": str(uuid4()),
            "public_ref": case["order"]["id"],
            "customer_id": str(uuid4()),
            "order_date": case["order"]["anchor_dates"]["order"],
            "delivery_date": case["order"]["anchor_dates"]["delivery"],
            "payment_days": payment_days,
            "order_value_minor": str(case["order"]["revenue"]),
            "supplier_cost": {
                "amount_minor": str(first_cost["amount"]),
                "event_date": first_cost["date"],
            },
            "currency": "BDT",
            "status": "confirmed",
            "version": 1,
            "input_version": 1,
        },
        "opening_cash": {
            "amount_minor": str(case["opening_balance"]),
            "as_of_date": case["as_of"],
            "currency": "BDT",
            "source": "OF-01 fixture",
        },
        "reserve_policy": {
            "id": str(uuid4()),
            "revision": 1,
            "min_reserve_minor": str(case["reserve"]),
            "effective_date": case["as_of"],
            "currency": "BDT",
            "source": "OF-01 fixture",
        },
        "obligations": baseline_obligations + extra_obligations,
        "assumptions": ["OF-01 fixture test"],
    }


def test_compute_matches_of01_reference_case():
    expected = json.loads((FIXTURES / "expected" / "OF-01.json").read_text(encoding="utf-8"))
    payload = _load_of01_snapshot_payload()

    computed = compute_order_evaluation(payload)

    assert computed.engine_version == ENGINE_VERSION
    assert computed.decision == expected["decision"]
    assert computed.risk_level == "safe"
    assert computed.recommended_option_key == expected["recommended"]
    assert computed.target_resilience_level == 2
    assert computed.minimum_change is None

    as_is_base = next(s for s in computed.as_is.scenarios if s.scenario == "base")
    exp_base = expected["accept_as_is"]["base"]
    assert as_is_base.lowest_balance_minor == str(exp_base["lowest_balance"])
    assert as_is_base.lowest_headroom_minor == str(exp_base["headroom"])
    assert as_is_base.lowest_date == date.fromisoformat(exp_base["lowest_date"])
    assert as_is_base.lowest_balance_date == date.fromisoformat(exp_base["lowest_date"])
    assert as_is_base.shortfall_minor == "0"
    assert as_is_base.max_funding_gap_minor == "0"
    assert as_is_base.shortage_days == 0
    assert as_is_base.first_order_caused_breach_date is None
    assert as_is_base.first_reserve_shortfall_date is None
    assert as_is_base.absolute_gap_minor == "0"
    assert as_is_base.final_balance_minor == str(exp_base["final_balance"])
    assert as_is_base.hard_feasible is True

    assert computed.as_is.resilience_level == 3
    assert computed.as_is.net_revenue_minor == str(payload["order"]["order_value_minor"])
    assert computed.as_is.concession_minor == "0"
    assert computed.as_is.surcharge_minor == "0"
    assert len(computed.as_is.cash_terms) > 0
    assert all(
        ev.scope in {"order", "financing"} and int(ev.amount_minor) > 0
        for ev in computed.as_is.cash_terms
    )

    assert "accept_as_is" in computed.series_by_option
    assert "base" in computed.series_by_option["accept_as_is"]
    assert len(computed.series_by_option["accept_as_is"]["base"]) > 0


def test_compute_tight_cash_produces_shortfall_and_counter_terms():
    payload = _load_of01_snapshot_payload()
    # Tighten opening cash and increase order value & supplier cost so as_is breaches reserve
    # while a customer deposit counter-term rescues it.
    payload["opening_cash"]["amount_minor"] = "95000000"
    payload["order"]["order_value_minor"] = "160000000"
    payload["order"]["supplier_cost"]["amount_minor"] = "60000000"
    payload["order"]["supplier_cost"]["event_date"] = "2026-11-20"

    computed = compute_order_evaluation(payload)

    assert computed.decision == "accept_with_changes"
    assert computed.risk_level == "unsafe"
    as_is_base = next(s for s in computed.as_is.scenarios if s.scenario == "base")
    assert as_is_base.hard_feasible is False
    assert int(as_is_base.shortfall_minor) > 0
    assert as_is_base.first_breach_date is not None
    assert len(computed.counter_terms) > 0
    assert all(option.extension_days == 0 for option in computed.counter_terms)
    assert computed.recommended_option_key is not None
    assert "Supplier payment dates are fixed. Financing is excluded." in computed.assumptions


def test_fixed_supplier_payment_before_deposit_cannot_be_deferred():
    payload = _load_of01_snapshot_payload()
    payload["opening_cash"]["amount_minor"] = "95000000"
    payload["order"]["order_value_minor"] = "160000000"
    payload["order"]["supplier_cost"]["amount_minor"] = "60000000"
    payload["order"]["supplier_cost"]["event_date"] = payload["order"]["order_date"]

    computed = compute_order_evaluation(payload)

    assert computed.decision == "decline_or_renegotiate"
    assert computed.recommended_option_key is None
    assert computed.minimum_change is not None
    assert int(computed.minimum_change.max_funding_gap_as_is_minor or "0") > 0


def test_excessive_terms_in_existing_snapshot_return_non_verdict():
    payload = _load_of01_snapshot_payload()
    payload["order"]["payment_days"] = 366

    with pytest.raises(EvaluationNonVerdictError) as exc_info:
        compute_order_evaluation(payload)

    assert exc_info.value.code == "UNSUPPORTED_INPUT"


@pytest.mark.parametrize(
    "non_verdict",
    ["needs_input", "unsupported_escalate", "blocked_data_conflict", "analysis_limit"],
)
def test_non_verdict_engine_outcome_never_becomes_decline(monkeypatch, non_verdict):
    payload = _load_of01_snapshot_payload()

    def fake_analyse(_engine_input):
        return Result(
            calculator_version=ENGINE_VERSION,
            input_hash="0" * 64,
            horizon_end=None,
            decision=non_verdict,
            recommended=None,
            catalogue=[],
            diagnostics={"escalations": [{"code": "E-TEST", "message": "Bounded limit"}]},
            work_units=0,
        )

    monkeypatch.setattr("orderfit_mobile.services.evaluations.analyse", fake_analyse)

    with pytest.raises(EvaluationNonVerdictError) as exc_info:
        compute_order_evaluation(payload)
    assert exc_info.value.decision == non_verdict
