"""Regression: stock already owned is neither new cash spending nor an order cost."""

from orderfit_mobile.contracts.orders import ExplicitPaymentTerms, OrderCostLine, OrderView
from orderfit_mobile.services.evaluations import _to_engine_input, compute_order_evaluation
from orderfit_mobile.services.order_acceptance import _accepted_schedule

SUPPLIER = {"id": "supplier", "kind": "supplier_payment", "date": "2026-12-24",
            "amount_minor": "7000"}
STOCK = {"id": "stock", "kind": "existing_inventory", "date": "2026-12-18",
         "amount_minor": "4000"}


def snapshot(costs):
    return {
        "opening_cash": {"amount_minor": "30000", "as_of_date": "2026-12-16"},
        "reserve_policy": {"min_reserve_minor": "5000"},
        "records_coverage": {"complete_through": "2027-03-31"},
        "order": {
            "order_date": "2026-12-16",
            "delivery_date": "2026-12-22",
            "order_value_minor": "20000",
            "payment_terms": {"advance_bps": 0, "remaining_date": "2026-12-22"},
            "costs": costs,
        },
    }


def test_existing_inventory_is_mapped_as_non_incremental():
    costs = {c.id: c for c in _to_engine_input(snapshot([SUPPLIER, STOCK])).order.costs}
    assert costs["stock"].incremental is False
    assert costs["supplier"].incremental is True


def test_existing_inventory_adds_no_cash_outflow_or_cost():
    plain = compute_order_evaluation(snapshot([SUPPLIER])).summary.current_plan
    with_stock = compute_order_evaluation(snapshot([SUPPLIER, STOCK])).summary.current_plan
    assert with_stock.cash_schedule == plain.cash_schedule
    assert all(line["source_id"] != "stock" for line in with_stock.cash_schedule)
    assert [s.lowest_cash_minor for s in with_stock.scenarios] == [
        s.lowest_cash_minor for s in plain.scenarios
    ]


def test_accepted_schedule_excludes_existing_inventory():
    payload = snapshot([SUPPLIER, STOCK])
    computed = compute_order_evaluation(payload)
    assert computed.summary.verdict == "final"
    order = OrderView.model_construct(
        order_value_minor=payload["order"]["order_value_minor"],
        payment_terms=ExplicitPaymentTerms.model_validate(payload["order"]["payment_terms"]),
        costs=[OrderCostLine.model_validate(c) for c in payload["order"]["costs"]],
    )
    lines = _accepted_schedule(
        {"summary": computed.summary.model_dump(mode="json"),
         "engine_version": computed.summary.calculator_version},
        order,
    )
    assert {line.source_id for line in lines} == {"payment_plan.remaining", "supplier"}
