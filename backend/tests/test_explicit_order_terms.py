from uuid import uuid4

import pytest
from pydantic import ValidationError

from orderfit_mobile.contracts.orders import CreateOrder


def explicit_order(**changes):
    data = {
        "public_ref": "EXACT-1",
        "customer_id": str(uuid4()),
        "order_date": "2026-12-05",
        "delivery_date": "2026-12-10",
        "order_value_minor": "1000000",
        "payment_terms": {
            "advance_bps": 1000,
            "advance_date": "2026-12-07",
            "remaining_date": "2026-12-24",
        },
        "costs": [
            {
                "id": "supplier",
                "kind": "supplier_payment",
                "date": "2026-12-08",
                "amount_minor": None,
            }
        ],
    }
    return CreateOrder.model_validate(data | changes)


def test_draft_accepts_an_explicit_unknown_supplier_cost():
    order = explicit_order()
    assert order.payment_terms.advance_bps == 1000
    assert order.costs[0].amount_minor is None


@pytest.mark.parametrize(
    "terms",
    [
        {"advance_amount_minor": "0", "advance_bps": 0, "remaining_date": "2026-12-24"},
        {"advance_amount_minor": "1", "remaining_date": "2026-12-24"},
        {"advance_bps": 1000, "advance_date": "2026-12-07"},
        {"advance_bps": 0, "remaining_date": "2026-12-04"},
        {"advance_bps": 0, "remaining_date": "2026-12-32"},
    ],
)
def test_draft_rejects_ambiguous_or_invalid_terms(terms):
    with pytest.raises(ValidationError):
        explicit_order(payment_terms=terms)


def test_draft_requires_a_supplier_line():
    with pytest.raises(ValidationError, match="supplier payment"):
        explicit_order(costs=[])


def test_small_percentage_that_rounds_to_zero_needs_no_advance_date():
    order = explicit_order(
        order_value_minor="1",
        payment_terms={"advance_bps": 1, "remaining_date": "2026-12-24"},
    )
    assert order.payment_terms.advance_bps == 1
    assert order.payment_terms.advance_date is None


def test_explicit_money_limit_is_checked_before_confirmation():
    with pytest.raises(ValidationError, match="order_value_minor must be at most"):
        explicit_order(order_value_minor="9000000000000001")
    with pytest.raises(ValidationError, match="costs.amount_minor must be at most"):
        explicit_order(
            costs=[
                {
                    "id": "supplier",
                    "kind": "supplier_payment",
                    "date": "2026-12-08",
                    "amount_minor": "9000000000000001",
                },
            ]
        )


def test_cost_ids_are_unique_and_kinds_are_supported():
    line = {"id": "supplier", "kind": "supplier_payment", "date": "2026-12-08", "amount_minor": "0"}
    with pytest.raises(ValidationError, match="IDs must be unique"):
        explicit_order(costs=[line, line])
    with pytest.raises(ValidationError, match="costs.1.kind"):
        explicit_order(costs=[line, line | {"id": "other", "kind": "unknown"}])
