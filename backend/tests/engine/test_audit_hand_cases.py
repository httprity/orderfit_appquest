"""Independent hand-calculated audit cases H1-H8 (32 checks).

Every expected value was calculated by hand before the engine was run, and each one is
worked through in docs/architecture/orderfit/FINANCIAL-METHODOLOGY.md, section 5.
The cases pin engine-0.2.1 behaviour, unchanged in engine-0.3.0 (EN-07 only adds
dishonour inputs), including behaviour the audit lists as a potential issue (P-02, P-04,
P-09): a deliberate fix must update these expectations, with a new calculator version.

Amounts are integer minor units (BDT x 100).
"""

import copy
from datetime import date

import pytest

from orderfit_mobile.engine import analyse
from orderfit_mobile.engine.constants import BASE_SC
from orderfit_mobile.engine.models import EngineInput, Strategy
from orderfit_mobile.engine.money import apply_bps
from orderfit_mobile.engine.timeline import scenario_metrics
from orderfit_mobile.engine.tolerance import minimum_deposit_pct

T = 100  # one taka in minor units

BASE = {
    "as_of": "2026-12-01",
    "currency": "BDT",
    "opening_balance": 500_000 * T,
    "reserve": 100_000 * T,
    "baseline_events": [
        {"id": "pay1", "date": "2026-12-10", "amount": 200_000 * T, "direction": "out",
         "kind": "payroll", "certainty": "confirmed"},
        {"id": "ar1", "date": "2026-12-20", "amount": 150_000 * T, "direction": "in",
         "kind": "ar_collection", "certainty": "expected"},
    ],
    "order": {
        "revenue": 600_000 * T,
        "anchor_dates": {"order": "2026-12-01", "invoice": None, "delivery": "2026-12-15"},
        "terms": {"anchor": "delivery", "days": 30, "convention": "calendar"},
        "costs": [
            {"id": "sup1", "date": "2026-12-05", "amount": 350_000 * T,
             "kind": "supplier_payment", "incremental": True, "deferrable": True},
            {"id": "lab1", "date": "2026-12-12", "amount": 50_000 * T, "kind": "labour",
             "incremental": True, "deferrable": False},
            {"id": "inv1", "date": "2026-12-05", "amount": 40_000 * T,
             "kind": "existing_inventory", "incremental": False, "deferrable": False},
        ],
        "deposit_discount_bps": 0,
        "deposit_discount_bps_per_10pct": 50,
    },
    "financing_offers": [],
    "owner": {"priorities": ["profit", "independence_any", "simplicity"],
              "min_order_profit": 0, "max_financing_cost": None,
              "target_scenario": "base", "close_call_bps": 200},
    "strategy_space": {"deposit_pcts": [0, 30], "deposit_lead_days": 7,
                       "extensions": [{"days": 0, "surcharge_bps": 0}], "offer_ids": []},
    "scenarios": {"downside": {}, "severe": {}},
    "scan_days": 5,
}

LOAN = {"offer_id": "L1", "name": "Term loan", "shape": "term_loan", "interest_bps": 300,
        "fee_bps": 100, "fee_flat": 500 * T, "fee_at": "draw", "lead_days": 2,
        "min": 250_000 * T, "max": 250_000 * T, "step": 1 * T, "term_days": 60}


def run(case):
    return analyse(EngineInput.model_validate(case))


def candidate(result, key):
    return next(c for c in result.catalogue if c.strategy.id == key)


@pytest.fixture(scope="module")
def base_result():
    return run(BASE)


def test_h1_accept_as_offered(base_result):
    option = candidate(base_result, "accept_as_is")
    metrics = option.scenarios["base"]
    assert metrics.lowest_balance == -100_000 * T
    assert metrics.lowest_date == date(2026, 12, 12)
    assert metrics.headroom == -200_000 * T
    assert metrics.first_shortfall_date == date(2026, 12, 10)
    assert metrics.order_caused_violation_days == 36
    assert metrics.max_funding_gap == 200_000 * T
    assert metrics.final_balance == 650_000 * T
    assert option.net_profit == 200_000 * T  # existing inventory excluded
    assert [(b.start, b.end, b.days, b.max_gap) for b in metrics.order_caused_breaches] == [
        (date(2026, 12, 10), date(2027, 1, 14), 36, 200_000 * T)
    ]


def test_h2_thirty_percent_deposit_with_concession(base_result):
    option = candidate(base_result, "dep30")
    assert option.concession == 9_000 * T
    assert option.revenue_net == 591_000 * T
    assert option.net_profit == 191_000 * T
    assert option.scenarios["base"].lowest_balance == 77_300 * T
    assert option.scenarios["base"].max_funding_gap == 22_700 * T
    assert option.scenarios["base"].feasible is False


def test_h3_minimum_deposit_on_one_percent_grid(base_result):
    assert minimum_deposit_pct(BASE | {"_horizon": base_result.horizon_end}) == 34


def test_h4_flat_term_loan():
    case = copy.deepcopy(BASE)
    case["financing_offers"] = [LOAN]
    case["strategy_space"]["offer_ids"] = ["L1"]
    option = candidate(run(case), f"fin:L1@{250_000 * T}")
    assert option.financing_cost == 10_500 * T
    assert option.net_profit == 189_500 * T
    assert option.scenarios["base"].lowest_balance == 147_000 * T
    assert option.scenarios["base"].feasible is True
    assert {e.id: (e.date, e.amount) for e in option.events["base"] if e.scope == "financing"} == {
        "loan_draw": (date(2026, 12, 3), 250_000 * T),
        "loan_fee": (date(2026, 12, 3), 3_000 * T),
        "loan_interest": (date(2027, 2, 1), 7_500 * T),
        "loan_repayment": (date(2027, 2, 1), 250_000 * T),
    }


def test_h5_pre_existing_breach_is_not_charged_to_the_order():
    case = copy.deepcopy(BASE)
    case["opening_balance"] = 50_000 * T
    case["order"]["costs"] = [{"id": "sup1", "date": "2026-12-25", "amount": 10_000 * T,
                               "kind": "supplier_payment", "incremental": True,
                               "deferrable": False}]
    case["order"]["revenue"] = 30_000 * T
    case["order"]["anchor_dates"]["delivery"] = "2026-12-01"
    case["order"]["terms"]["days"] = 0
    result = run(case)
    metrics = candidate(result, "accept_as_is").scenarios["base"]
    assert metrics.feasible is True
    assert metrics.inherited_baseline_breaches
    assert "E-PRE-EXISTING-BREACH" in [e["code"] for e in result.diagnostics["escalations"]]


def test_h6_rounding():
    assert apply_bps(1, 5000) == 1
    assert apply_bps(3, 5000) == 2
    assert apply_bps(1, 4999) == 0
    case = copy.deepcopy(BASE)
    case["order"]["deposit_discount_bps_per_10pct"] = 25
    case["strategy_space"]["deposit_pcts"] = [0, 15]
    # 25 bps x 15 / 10 = 37.5 bps; the engine truncates the bps first (audit P-04)
    assert candidate(run(case), "dep15").concession == apply_bps(600_000 * T, 37)


def test_h7_stress_changes_cash_but_not_reported_profit():
    case = copy.deepcopy(BASE)
    case["scenarios"]["downside"] = {"order_receipt_haircut_bps": 2000}
    case["scenarios"]["severe"] = {"cost_overrun_bps": 1000}
    option = candidate(run(case), "accept_as_is")
    assert option.scenarios["downside"].final_balance == 530_000 * T
    assert option.scenarios["severe"].final_balance == 610_000 * T
    assert option.net_profit == 200_000 * T  # audit P-02


def test_h8_full_deposit_leaves_a_zero_final_receipt(base_result):
    metrics = scenario_metrics(
        BASE | {"_horizon": base_result.horizon_end},
        Strategy("plan", deposit_pct=100),
        BASE_SC,
        {},
        "base",
    )
    receipts = [e.amount for e in metrics["_events"] if e.kind == "order_final_receipt"]
    assert receipts == [0]  # audit P-09
