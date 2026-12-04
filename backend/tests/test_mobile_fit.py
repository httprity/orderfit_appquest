from datetime import date
from uuid import uuid4

import pytest
from test_mobile_postgres import (
    business_calendar as business_calendar,
)
from test_mobile_postgres import (
    database as database,
)
from test_mobile_postgres import (
    provisioned as provisioned,
)
from test_mobile_postgres import pytestmark as pytestmark
from test_mobile_postgres import signin

from orderfit_mobile.services import fits


@pytest.mark.parametrize("advance_cap", [None, 3000])
def test_fit_compares_exact_downside_and_preserves_the_saved_order(
    provisioned, business_calendar, monkeypatch, advance_cap
):
    client, data = provisioned
    owner = signin(client, data)
    viewer = signin(client, data, viewer=True)
    base = f"/api/v1/businesses/{data['business']}"
    settings_path = f"{base}/cash-settings"
    settings = client.get(settings_path, headers=owner).json()
    configured = client.patch(
        settings_path,
        headers=owner,
        json={
            "expected_financial_revision": settings["financial_revision"],
            "max_advance_bps": advance_cap,
            "records_coverage": {"complete_through": "2027-03-31"},
            "opening_cash": {
                "amount_minor": "10000",
                "as_of_date": "2026-11-25",
                "source": "Fixture ledger",
            },
            "reserve_policy": {
                "min_reserve_minor": "5000",
                "effective_date": "2026-11-25",
                "source": "Fixture reserve",
            },
        },
    )
    assert configured.status_code == 200, configured.text
    baseline = client.post(
        f"{base}/cash-obligations",
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json={
            "direction": "out",
            "amount_minor": "100",
            "due_date": "2027-01-02",
            "description": "Future rent",
            "source": "Fixture lease",
        },
    )
    assert baseline.status_code == 201, baseline.text
    terms = {
        "public_ref": "PO-FIT",
        "customer_id": str(data["customer"]),
        "order_date": "2026-11-25",
        "delivery_date": "2026-12-01",
        "order_value_minor": "20000",
        "payment_terms": {
            "advance_amount_minor": "0",
            "remaining_date": "2026-12-01",
        },
        "costs": [{
            "id": "supplier",
            "kind": "supplier_payment",
            "date": "2026-12-12",
            "amount_minor": "7000",
        }],
    }
    late_advance = terms | {"payment_terms": {
        "advance_amount_minor": "2000",
        "advance_date": "2026-12-02",
        "remaining_date": "2026-12-02",
    }}
    rejected = client.post(
        f"{base}/orders", headers=owner | {"Idempotency-Key": str(uuid4())}, json=late_advance,
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["error"]["message"] == "Set the advance date on or before delivery."
    created = client.post(
        f"{base}/orders", headers=owner | {"Idempotency-Key": str(uuid4())}, json=terms,
    )
    assert created.status_code == 201, created.text
    order_path = f"{base}/orders/{created.json()['id']}"
    rejected_edit = client.patch(
        order_path,
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json=late_advance | {"expected_version": created.json()["version"]},
    )
    assert rejected_edit.status_code == 422, rejected_edit.text
    assert rejected_edit.json()["error"]["code"] == "E-ADVANCE-AFTER-DELIVERY"
    path = f"{order_path}/fit"
    review = client.get(f"{order_path}/review", headers=owner).json()
    context = {
        "expected_input_version": review["input_version"],
        "expected_financial_revision": review["financial_revision"],
    }
    confirmed = client.post(
        f"{order_path}/confirm",
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json=context | {
            "expected_version": review["version"],
            "snapshot_hash": review["snapshot_hash"],
            "acknowledged_warning_codes": [
                item["code"] for item in review["findings"] if not item["blocking"]
            ],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    context["snapshot_id"] = confirmed.json()["snapshot_id"]

    def fit(request, *, headers=owner, url=path, **revision):
        return client.post(url, headers=headers, json=(context | revision | {"request": request}))

    response = fit({
        "advance": {"amount_minor": 2000, "date": "2026-11-25"}, "include_series": True,
    })
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["currency"] == "BDT"
    assert report["forecast_reference_date"] == review["forecast_reference_date"]
    assert report["policy"]["max_advance_bps"] == advance_cap
    assert report["saved"]["current_plan"]["headline"]["lowest_cash_minor"] == "3000"
    assert report["result"]["current_plan"]["headline"]["lowest_cash_minor"] == "5000"
    comparison = {row["scenario"]: row for row in report["comparisons"]}
    assert set(comparison) == {"base", "downside", "severe"}
    assert report["series"]["base"][0]["trough_minor"] == "10000"
    assert report["result"]["current_plan"]["cash_schedule"][0]["amount_minor"] == "2000"
    assert comparison["base"]["saved_lowest_cash_minor"] == "10000"
    assert comparison["downside"]["lowest_cash_change_minor"] == "2000"
    minimum = fit({"mode": "minimum_advance", "advance_date": "2026-11-25"})
    assert minimum.status_code == 200, minimum.text
    assert minimum.json()["minimum_advance"]["within_policy_minor"] == "2000"
    assert minimum.json()["result_role"] == "minimum_within_policy"
    capped = fit({"advance": {"bps": 4000, "date": "2026-11-25"}})
    assert capped.status_code == 200, capped.text
    violations = capped.json()["result"]["current_plan"]["policy_violations"]
    assert [item["rule"] for item in violations] == (["MAX_ADVANCE"] if advance_cap else [])

    unchanged = client.get(order_path, headers=owner).json()
    assert unchanged["payment_terms"]["advance_amount_minor"] == "0"
    assert unchanged["live_evaluation_id"] is None
    assert fit({}, headers=viewer).status_code == 403
    other_business = f"/api/v1/businesses/{uuid4()}/orders/{created.json()['id']}/fit"
    assert fit({}, url=other_business).status_code == 403
    assert fit({}, url=f"{base}/orders/{uuid4()}/fit").status_code == 404
    wrong_snapshot = fit({}, snapshot_id=str(uuid4()))
    assert wrong_snapshot.status_code == 409
    assert wrong_snapshot.json()["error"]["code"] == "STALE_EVALUATION"
    invalid_cost = fit({"cost_dates": {"unknown": "2026-12-10"}})
    assert invalid_cost.status_code == 422
    assert invalid_cost.json()["error"]["code"] == "E-UNKNOWN-COST"
    invalid_mode = fit({"mode": "recommend"})
    assert invalid_mode.status_code == 422
    assert "minimum_advance" in invalid_mode.json()["error"]["message"]

    invalid_date = fit({"advance": {"amount_minor": 2000, "date": "2026-12-10"}})
    assert invalid_date.status_code == 422, invalid_date.text
    financing = {
        "principal_minor": 2500,
        "disbursement_date": "2026-11-25",
        "repayment_date": "2027-01-02",
        "fee_minor": 100,
        "fee_timing": "paid_at_repayment",
        "interest_basis": "none",
    }
    funded = fit({"hypothetical_financing": financing})
    assert funded.status_code == 200, funded.text
    assert funded.json()["result"]["current_plan"]["financing_kind"] == "hypothetical"
    assert not funded.json()["result"]["current_plan"]["eligible_to_accept"]
    financed_minimum = fit({"mode": "minimum_advance", "hypothetical_financing": financing})
    assert financed_minimum.status_code == 422
    assert financed_minimum.json()["error"]["code"] == "FIT_FINANCING_PREVIEW_ONLY"

    compute = fits.fit_order

    def roll_forecast_during_calculation(engine_input, request):
        result = compute(engine_input, request)
        business_calendar(date(2027, 1, 3))
        return result

    monkeypatch.setattr(fits, "fit_order", roll_forecast_during_calculation)
    stale = fit({})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_EVALUATION"
