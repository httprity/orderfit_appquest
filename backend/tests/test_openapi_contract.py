import json

from orderfit_mobile.api.main import create_app


def test_openapi_schema_is_deterministic_and_complete():
    app = create_app()
    first = app.openapi()
    second = create_app().openapi()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)

    paths = first["paths"]
    expected_paths = {
        "/api/v1/exchange-rates": {"get"},
        "/api/v1/businesses/{business_id}/sector": {"get", "patch"},
        "/api/v1/businesses/{business_id}/sector/packaging-estimate": {"post"},
        "/health": {"get"},
        "/ready": {"get"},
        "/api/v1/auth/mobile/signup": {"post"},
        "/api/v1/auth/mobile/signin": {"post"},
        "/api/v1/auth/web/signin": {"post"},
        "/api/v1/auth/web/session": {"get"},
        "/api/v1/auth/web/signout": {"post"},
        "/api/v1/auth/me": {"get"},
        "/api/v1/auth/signout": {"post"},
        "/api/v1/auth/step-up": {"post"},
        "/api/v1/auth/email-verification": {"get"},
        "/api/v1/auth/email-verification/request": {"post"},
        "/api/v1/auth/email-verification/confirm": {"post"},
        "/api/v1/auth/password-reset/request": {"post"},
        "/api/v1/auth/password-reset/confirm": {"post"},
        "/api/v1/businesses/{business_id}/cash-forecast": {"get"},
        "/api/v1/businesses/{business_id}/cash-settings": {"get", "patch"},
        "/api/v1/businesses/{business_id}/cash-settings/opening-reconciliation": {"get"},
        "/api/v1/businesses/{business_id}/customers": {"get", "post"},
        "/api/v1/businesses/{business_id}/customers/search": {"get"},
        "/api/v1/businesses/{business_id}/orders": {"get", "post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}": {"get", "patch"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/review": {"get"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/coverage-requirement": {"get"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/reopen-for-review": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/accept": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/cancellations": {"get", "post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}"
        "/cancellations/{cancellation_id}/corrections": {"post"},
        "/api/v1/businesses/{business_id}/cancellation-flows": {"get"},
        "/api/v1/businesses/{business_id}/cancellation-flows/{flow_id}/postings": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/confirm": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/evaluations": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/whatifs": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/fit": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/ask": {"post"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/operations": {"get"},
        "/api/v1/businesses/{business_id}/orders/{order_id}/bundles": {"get", "post"},
        "/api/v1/businesses/{business_id}/operations/{operation_id}": {"get"},
        "/api/v1/businesses/{business_id}/operations/{operation_id}/resume": {"post"},
        "/api/v1/businesses/{business_id}/evaluations/{evaluation_id}": {"get"},
        "/api/v1/businesses/{business_id}/evaluations/{evaluation_id}/series": {"get"},
        "/api/v1/businesses/{business_id}/bundles/{bundle_id}": {"get"},
        "/api/v1/businesses/{business_id}/bundles/{bundle_id}/approvals": {"post"},
        "/api/v1/businesses/{business_id}/bundles/{bundle_id}/execute": {"post"},
        "/api/v1/businesses/{business_id}/execution-runs/{run_id}": {"get"},
        "/api/v1/businesses/{business_id}/obligations": {"get"},
        "/api/v1/businesses/{business_id}/obligations/search": {"get"},
        "/api/v1/businesses/{business_id}/obligations/{obligation_id}/settlements": {"post"},
        "/api/v1/businesses/{business_id}/cash-postings": {"get", "post"},
        "/api/v1/businesses/{business_id}/cash-postings/search": {"get"},
        "/api/v1/businesses/{business_id}/cash-postings/{posting_id}/reversals": {"post"},
        "/api/v1/businesses/{business_id}/cash-obligations": {"get", "post"},
        "/api/v1/businesses/{business_id}/cash-obligations/history": {"get"},
        "/api/v1/businesses/{business_id}/cash-obligations/{obligation_id}/corrections": {"post"},
        "/api/v1/businesses/{business_id}/obligations/{obligation_id}/date-revisions": {
            "get",
            "post",
        },
        "/api/v1/businesses/{business_id}/cheques": {"get"},
        "/api/v1/businesses/{business_id}/obligations/{obligation_id}/cheques": {"post"},
        "/api/v1/businesses/{business_id}/cheques/{cheque_id}/transitions": {"post"},
        "/api/v1/businesses/{business_id}/cheques/{cheque_id}/replacement-payments": {"post"},
        "/api/v1/businesses/{business_id}/cheques/{cheque_id}/reconcile": {"post"},
        "/api/v1/businesses/{business_id}/cash-postings/unallocated": {"post"},
        "/api/v1/businesses/{business_id}/settlements/{settlement_id}/corrections": {"post"},
        "/api/v1/applink/subscription": {"get"},
        "/api/v1/applink/subscription/otp": {"post"},
        "/api/v1/applink/subscription/otp/verify": {"post"},
        "/api/v1/applink/subscription/verify": {"post"},
        "/api/v1/applink/subscription/cancel": {"post"},
        "/api/v1/applink/reports": {"get"},
        "/api/v1/applink/reports/{evaluation_id}": {"get"},
        "/api/v1/applink/reports/{evaluation_id}/pdf": {"get"},
        "/api/v1/applink/charges": {"post"},
        "/api/v1/applink/charges/{charge_id}/otp": {"post"},
        "/api/v1/applink/charges/{charge_id}": {"get"},
        "/api/v1/applink/alerts/sms": {"post"},
        "/api/v1/applink/alerts/sms/commands": {"get"},
        "/applink/callbacks/sms/mo": {"post"},
        "/applink/callbacks/sms/mo/{token}": {"post"},
        "/applink/callbacks/sms/delivery-report": {"post"},
        "/applink/callbacks/sms/delivery-report/{token}": {"post"},
        "/applink/callbacks/ussd": {"post"},
        "/applink/callbacks/subscription/notification": {"post"},
        "/applink/callbacks/subscription/notification/{token}": {"post"},
        "/applink/callbacks/caas/notification": {"post"},
    }
    assert set(paths.keys()) == set(expected_paths.keys())
    for path, methods in expected_paths.items():
        assert set(paths[path].keys()) == methods

    assert paths["/api/v1/auth/web/session"]["get"]["security"] == [
        {"webSessionCookie": []}
    ]
    signout = paths["/api/v1/auth/web/signout"]["post"]
    assert signout["security"] == [{"webSessionCookie": []}]
    assert any(
        parameter["name"] == "X-CSRF-Token" and parameter["required"]
        for parameter in signout["parameters"]
    )
    assert first["components"]["securitySchemes"]["webSessionCookie"] == {
        "type": "apiKey",
        "in": "cookie",
        "name": "__Host-orderfit_session",
    }

    for path, operations in paths.items():
        if not path.startswith("/api/v1/"):
            continue
        for operation in operations.values():
            for status in ("401", "403", "404", "409", "422", "429", "503"):
                schema = operation["responses"][status]["content"]["application/json"]["schema"]
                assert schema["$ref"] == "#/components/schemas/ErrorEnvelope"

    schemas = first["components"]["schemas"]
    for name in (
        "AcceptOrder",
        "ApprovalView",
        "ApproveBundleRequest",
        "BundleView",
        "BlockedCashForecast",
        "CalculatedCashForecast",
        "CashForecastDay",
        "CashForecastScenario",
        "CashPostingView",
        "CashObligationPage",
        "CashObligationView",
        "ChequeView",
        "PendingCancellationChequeView",
        "ReconcileCheque",
        "RecordCheque",
        "TransitionCheque",
        "CashSeriesPointView",
        "CashSeriesView",
        "CashSettingsInput",
        "CashSettingsUpdate",
        "CashSettingsView",
        "ConfirmedSnapshotView",
        "ConfirmOrderInputs",
        "CorrectOrderCancellation",
        "CorrectSettlement",
        "CounterTermOptionView",
        "CreateCustomer",
        "CreateOrder",
        "CustomerView",
        "DatedEventView",
        "ErrorEnvelope",
        "EvaluateOrderRequest",
        "EvaluationView",
        "ExecuteBundleRequest",
        "ExecutionRunView",
        "MinimumChangeView",
        "MobileSession",
        "ObligationSummaryView",
        "ObligationSummaryPage",
        "ObligationView",
        "OpeningCashView",
        "OperationView",
        "OrderAcceptanceView",
        "OrderCancellationView",
        "OrderPage",
        "OrderReviewView",
        "OrderView",
        "PrepareBundleRequest",
        "RecordOrderCancellation",
        "RecordSettlement",
        "RecordUnallocatedCash",
        "ReopenOrder",
        "ReservePolicyView",
        "ReviewFinding",
        "SandboxReceiptView",
        "ScenarioSummaryView",
        "SessionView",
        "SettlementReceiptView",
        "SettlementView",
        "SignIn",
        "SignUp",
        "StepUpRequest",
        "StepUpView",
        "SupplierCost",
        "UpdateOrder",
        "WhatIfRequest",
        "WhatIfResponse",
        "WebSession",
    ):
        assert name in schemas

    create_order = schemas["CreateOrder"]
    assert create_order["additionalProperties"] is False
    assert create_order["properties"]["order_value_minor"]["pattern"] == "^[1-9][0-9]{0,17}$"
    payment_days = create_order["properties"]["payment_days"]["anyOf"]
    assert payment_days == [{"type": "integer", "minimum": 0, "maximum": 999}, {"type": "null"}]
    assert "payment_days" not in create_order["required"]
    assert schemas["ExplicitPaymentTerms"]["properties"]["advance_amount_minor"]["anyOf"][0][
        "pattern"
    ] == "^(0|[1-9][0-9]{0,17})$"
    assert "amount_minor" in schemas["OrderCostLine"]["required"]



def test_cash_series_response_serializes_large_minor_units_exactly():
    from orderfit_mobile.contracts.fit import FitSeriesPointResponse

    point = FitSeriesPointResponse.model_validate({
        "date": "2026-12-04",
        "trough_minor": -9007199254740993,
        "close_minor": 9007199254740993,
        "reserve_minor": 0,
        "floor_minor": 0,
    })
    assert json.loads(point.model_dump_json()) == {
        "date": "2026-12-04",
        "trough_minor": "-9007199254740993",
        "close_minor": "9007199254740993",
        "reserve_minor": "0",
        "floor_minor": "0",
    }
