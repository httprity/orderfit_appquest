"""engine-0.8.0: cost-overrun exposure. Expected amounts are worked out by hand:
a 10 % overrun (1000 bps) on 1,000 is 1,100; a 5 % extension surcharge on 1,000 is 50."""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import PlanAdjustments, evaluate_plan
from orderfit_mobile.engine.exposure import cost_exposure, exposure_report
from orderfit_mobile.engine.models import Cost, EngineInput, Extension

from .test_payment_plan import START, raw_input

DAY = timedelta(days=1)


def with_cost(kind="supplier_payment", exposure=None, amount=1000, paid=None, deferrable=False,
              overrun=1000, opening=10_000):
    raw = raw_input(opening=opening, revenue=5000, cost=amount)
    cost = raw["order"]["costs"][0]
    cost.update(kind=kind, deferrable=deferrable, amount=amount)
    if exposure is not None:
        cost["overrun_exposure"] = exposure
    if paid is not None:
        cost["paid"] = paid
    raw["scenarios"] = {"downside": {}, "severe": {"cost_overrun_bps": overrun}}
    return raw


def severe_costs(raw, adjustments=None):
    result = evaluate_plan(EngineInput.model_validate(raw), adjustments)
    return {
        e.id: e.amount
        for e in result.candidate.events["severe"]
        if e.scope == "order" and e.direction == "out"
    }, result


@pytest.mark.parametrize(
    ("kind", "exposure", "expected"),
    [
        ("supplier_payment", None, 1100),  # legacy variable category
        ("labour", None, 1100),
        ("production", None, 1100),
        ("other", None, 1100),  # unknown: stressed conservatively
        ("other", "fixed", 1000),  # e.g. a fixed contractual packaging fee
        ("other", "variable", 1100),  # e.g. electricity, variable transport
        ("supplier_payment", "fixed", 1000),  # a fixed-price supplier contract
        ("existing_inventory", None, 1000),  # stock already owned: price known
        ("supplier_charge", None, 1000),  # P-08: separately agreed fixed charge
        ("supplier_charge", "fixed", 1000),
    ],
)
def test_overrun_follows_resolved_exposure(kind, exposure, expected):
    costs, _ = severe_costs(with_cost(kind, exposure))
    assert costs == {"cost": expected}


def test_unknown_exposure_is_an_explicit_assumption_not_risk_free():
    raw = with_cost("other")
    _, result = severe_costs(raw)
    assert "COST_OVERRUN_EXPOSURE_ASSUMED" in result.conditions
    payload = EngineInput.model_validate(raw).model_dump(mode="json", exclude_none=True)
    assert exposure_report(payload) == [
        {"cost_id": "cost", "kind": "other", "exposure": "unknown",
         "basis": "category_default", "stressed": True}
    ]
    declared = with_cost("other", "fixed")
    _, result = severe_costs(declared)
    assert "COST_OVERRUN_EXPOSURE_ASSUMED" not in result.conditions


def test_no_assumption_without_an_overrun_stress():
    _, result = severe_costs(with_cost("other", overrun=0))
    assert "COST_OVERRUN_EXPOSURE_ASSUMED" not in result.conditions


def test_supplier_charge_cannot_be_declared_variable():
    for exposure in ("variable", "unknown"):
        with pytest.raises(ValidationError, match="P-08"):
            Cost(id="c", date=START, amount=10, kind="supplier_charge", incremental=True,
                 deferrable=False, overrun_exposure=exposure)


def test_extension_surcharge_is_fixed_while_the_cost_overruns():
    raw = with_cost("supplier_payment", deferrable=True)
    raw["strategy_space"]["extensions"].append({"days": 5, "surcharge_bps": 500})
    costs, _ = severe_costs(
        raw, PlanAdjustments(supplier_extension=Extension(days=5, surcharge_bps=500))
    )
    assert costs == {"cost": 1100, "cost:surcharge": 50}


def test_only_the_unpaid_part_is_stressed_and_profit_keeps_the_full_cost():
    paid = [{"transaction_id": "t1", "amount_minor": 400, "posted_date": START - DAY}]
    costs, result = severe_costs(with_cost("supplier_payment", paid=paid))
    assert costs == {"cost": 660}  # (1000 - 400) * 1.10
    assert result.plan.profit_before_financing_minor == 5000 - 1000
    normal = {e.id: e.amount for e in result.candidate.events["base"] if e.scope == "order"
              and e.direction == "out"}
    assert normal == {"cost": 600}


def test_fully_paid_cost_has_no_event_and_extension_moves_nothing():
    paid = [{"transaction_id": "t1", "amount_minor": 1000, "posted_date": START - DAY}]
    raw = with_cost("supplier_payment", paid=paid, deferrable=True)
    raw["strategy_space"]["extensions"].append({"days": 5, "surcharge_bps": 500})
    costs, result = severe_costs(
        raw, PlanAdjustments(supplier_extension=Extension(days=5, surcharge_bps=500))
    )
    assert costs == {}
    assert result.plan.surcharge_minor == 0


def test_extension_after_partial_payment_moves_and_charges_only_the_unpaid_part():
    paid = [{"transaction_id": "t1", "amount_minor": 600, "posted_date": START - DAY}]
    raw = with_cost("supplier_payment", paid=paid, deferrable=True, overrun=0)
    raw["strategy_space"]["extensions"].append({"days": 5, "surcharge_bps": 500})
    result = evaluate_plan(
        EngineInput.model_validate(raw),
        PlanAdjustments(supplier_extension=Extension(days=5, surcharge_bps=500)),
    )
    out = {(e.id, e.date, e.amount) for e in result.candidate.events["base"]
           if e.scope == "order" and e.direction == "out"}
    assert out == {("cost", START + 6 * DAY, 400), ("cost:surcharge", START + 6 * DAY, 20)}
    assert result.plan.surcharge_minor == 20


def test_category_default_table():
    def resolve(kind, exposure=None):
        return cost_exposure({"kind": kind, "overrun_exposure": exposure})

    assert resolve("freight") == ("variable", "category_default")
    assert resolve("subcontract") == ("variable", "category_default")
    assert resolve("other") == ("unknown", "category_default")
    assert resolve("other", "fixed") == ("fixed", "declared")
    assert resolve("existing_inventory") == ("fixed", "category_default")


def test_paid_above_amount_is_rejected():
    with pytest.raises(ValidationError, match="exceed"):
        Cost(id="c", date=date(2026, 1, 2), amount=10, kind="labour", incremental=True,
             deferrable=False,
             paid=[{"transaction_id": "t", "amount_minor": 11, "posted_date": date(2026, 1, 1)}])
