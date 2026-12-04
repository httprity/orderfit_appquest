import copy

import pytest
from pydantic import ValidationError

from orderfit_mobile.agent.changes import apply, validate
from orderfit_mobile.agent.guards import question_numbers
from orderfit_mobile.agent.templates import parse
from orderfit_mobile.agent.whatif import run_what_if
from orderfit_mobile.contracts.costing import PackagingItems
from orderfit_mobile.contracts.orders import CreateOrder
from orderfit_mobile.services.evaluations import compute_order_evaluation


@pytest.mark.parametrize(
    ("question", "revenue", "cost", "delay"),
    [
        ("Fabric price up 5%", "100000", "50500", 0),
        ("Order quantity up 10%", "110000", "55000", 0),
        ("Payment delayed by 15 days", "100000", "50000", 15),
        ("Exchange rate down 5%", "95000", "50000", 0),
        ("Wastage 3%", "100000", "50300", 0),
    ],
)
def test_preview_uses_only_relevant_exposure(snapshot, question, revenue, cost, delay):
    order = snapshot["order"]
    order["order_value_minor"] = "100000"
    order["supplier_cost"]["amount_minor"] = "50000"
    order["costing"] = {
        "quantity": 100,
        "fabric_minor": "10000",
        "revenue_fx": {
            "currency": "USD",
            "original_minor": "1000",
            "units_per_bdt": "0.01",
            "updated_at": "2026-11-01T00:00:00Z",
        },
    }
    original = copy.deepcopy(snapshot)
    change = validate(parse(question).changes, question_numbers(question))
    result, _ = apply(snapshot, change)
    assert result["order"]["order_value_minor"] == revenue
    assert result["order"]["supplier_cost"]["amount_minor"] == cost
    assert result["order"]["payment_days"] == order["payment_days"] + delay
    assert run_what_if(question, snapshot).status == "completed"
    assert snapshot == original


def test_missing_fabric_evidence_needs_clarification(snapshot):
    assert run_what_if("Fabric price up 5%", snapshot).status == "needs_clarification"


def test_api_rejects_inconsistent_quote(snapshot):
    fields = CreateOrder.model_fields
    order = {k: v for k, v in snapshot["order"].items() if k in fields}
    order["costing"] = {
        "revenue_fx": {
            "currency": "USD",
            "original_minor": "1",
            "units_per_bdt": "0.08",
            "updated_at": "2026-11-01T00:00:00Z",
        }
    }
    order["order_value_minor"] = "13"  # Half a minor unit rounds up.
    assert CreateOrder.model_validate(order).order_value_minor == "13"
    order["order_value_minor"] = "12"
    with pytest.raises(ValidationError, match="recorded quote"):
        CreateOrder.model_validate(order)


def test_packaging_keeps_foreign_and_bdt_costs_separate(snapshot):
    order = snapshot["order"]
    order["supplier_cost"]["amount_minor"] = "12345"
    order["costing"] = {
        "fabric_minor": "5000",
        "cost_fx": {
            "currency": "USD",
            "original_minor": "100",
            "units_per_bdt": "0.01",
            "updated_at": "2026-11-01T00:00:00Z",
        },
        "packaging": {
            "items": [{"name": "Cartons", "units": 5, "unit_minor": "469"}],
            "other_supplier_minor": "10000",
        },
    }
    fields = {k: v for k, v in order.items() if k in CreateOrder.model_fields}
    CreateOrder.model_validate(fields)
    evaluated = compute_order_evaluation(snapshot)
    assert any("2345 BDT minor units (Cartons)" in item for item in evaluated.assumptions)
    assert any("fabric" in item and "5000" in item for item in evaluated.assumptions)
    plain = copy.deepcopy(snapshot)
    del plain["order"]["costing"]
    assert evaluated.as_is == compute_order_evaluation(plain).as_is
    question = "Exchange rate up 5%"
    change = validate(parse(question).changes, question_numbers(question))
    projected, _ = apply(snapshot, change)
    assert projected["order"]["supplier_cost"]["amount_minor"] == "12845"
    assert order["supplier_cost"]["amount_minor"] == "12345"
    order["costing"]["fabric_minor"] = "11000"
    with pytest.raises(ValidationError, match="Fabric"):
        CreateOrder.model_validate(fields)
    order["costing"]["fabric_minor"] = "5000"
    order["supplier_cost"]["amount_minor"] = "10000"
    with pytest.raises(ValidationError, match="packaging plus other"):
        CreateOrder.model_validate(fields)


def test_packaging_estimate_checks_catalogue_and_limits():
    item = {"name": "Cartons", "units": 2, "unit_minor": "8500"}
    estimate = PackagingItems(items=[item])
    estimate.validate_sector("apparel")
    assert estimate.amount_minor() == 17000
    with pytest.raises(ValueError, match="unavailable"):
        PackagingItems(items=[item | {"name": "Unknown"}]).validate_sector("apparel")
    for rows in (
        [],
        [item, item],
        [item | {"units": -1}],
        [item | {"units": 1.5}],
        [item | {"unit_minor": "-1"}],
        [item | {"unit_minor": "999999999999999999"}],
    ):
        with pytest.raises(ValidationError):
            PackagingItems(items=rows)
