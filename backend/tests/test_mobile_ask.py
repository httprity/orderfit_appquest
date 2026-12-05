import json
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

from orderfit_mobile.agent.provider import ProviderFailure, ProviderReply
from orderfit_mobile.agent.settings import AgentSettings


@pytest.fixture
def confirmed_ask(provisioned, request):
    client, data = provisioned
    owner = signin(client, data)
    base = f"/api/v1/businesses/{data['business']}"
    settings_path = f"{base}/cash-settings"
    settings = client.get(settings_path, headers=owner).json()
    configured = client.patch(
        settings_path,
        headers=owner,
        json={
            "expected_financial_revision": settings["financial_revision"],
            "max_advance_bps": 3000,
            "records_coverage": {"complete_through": "2027-03-31"},
            "opening_cash": {
                "amount_minor": "10000", "as_of_date": "2026-11-25", "source": "Ledger",
            },
            "reserve_policy": {
                "min_reserve_minor": "5000", "effective_date": "2026-11-25", "source": "Reserve",
            },
        },
    )
    assert configured.status_code == 200, configured.text
    terms = (
        {"payment_days": 7, "supplier_cost": {"event_date": "2026-11-26", "amount_minor": "7000"}}
        if getattr(request, "param", None) == "legacy"
        else {
            "payment_terms": {"advance_amount_minor": "0", "remaining_date": "2026-12-01"},
            "costs": [{
                "id": "supplier", "kind": "supplier_payment",
                "date": "2026-11-26", "amount_minor": "7000",
            }],
        }
    )
    created = client.post(
        f"{base}/orders",
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json={
            "public_ref": "PO-ASK",
            "customer_id": str(data["customer"]),
            "order_date": "2026-11-25",
            "delivery_date": "2026-12-01",
            "order_value_minor": "20000",
            **terms,
        },
    )
    assert created.status_code == 201, created.text
    order_id = created.json()["id"]
    path = f"{base}/orders/{order_id}"
    review = client.get(f"{path}/review", headers=owner).json()
    confirmed = client.post(
        f"{path}/confirm",
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json={
            "expected_input_version": review["input_version"],
            "expected_financial_revision": review["financial_revision"],
            "expected_version": review["version"],
            "snapshot_hash": review["snapshot_hash"],
            "acknowledged_warning_codes": [
                item["code"] for item in review["findings"] if not item["blocking"]
            ],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    return client, data, owner, path, {
        "order_id": order_id,
        "snapshot_id": confirmed.json()["snapshot_id"],
        "input_version": review["input_version"],
        "financial_revision": review["financial_revision"],
    }


@pytest.mark.parametrize(("language", "question", "kind", "value"), [
    ("en", "What if my customer pays only 10% upfront?", "advance_pct", 1000),
    ("bn", "কাস্টমার যদি মাত্র ১০% অগ্রিম দেয়?", "advance_pct", 1000),
    ("banglish", "customer jodi matro 10% advance dey ki hobe?", "advance_pct", 1000),
    ("en", "What if my supplier charges 5% more?", "supplier_cost_pct", 500),
    ("bn", "সরবরাহকারী যদি ৫% বেশি নেয়?", "supplier_cost_pct", 500),
    ("banglish", "supplier jodi 5% beshi charge kore ki hobe?", "supplier_cost_pct", 500),
])
def test_ask_prototype_questions_are_read_only(confirmed_ask, language, question, kind, value):
    client, _, owner, path, context = confirmed_ask
    before = client.get(path, headers=owner).json()
    response = client.post(f"{path}/ask", headers=owner, json={
        "question": question, "context": context,
    })
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["schema_version"] == "agent.ask.v2"
    assert report["status"] == "completed", report
    assert report["language"]["question"] == language
    assert report["provenance"]["interpretation"] == "template"
    assert [(change["kind"], change["value"]) for change in report["changes"]] == [(kind, value)]
    assert report["original"]["current_plan"]["net_profit_minor"] == "13000"
    assert report["answer"] and report["advisory"]
    if kind == "advance_pct":
        assert "ADVANCE_DATE_ASSUMED" in {notice["code"] for notice in report["notices"]}
    assert report["changed_saved_input"] is False
    assert client.get(path, headers=owner).json() == before


def test_ask_checks_context_and_access_before_answering(confirmed_ask):
    client, data, owner, path, context = confirmed_ask
    viewer = signin(client, data, viewer=True)
    request = {"question": "What if my supplier charges more?", "context": context}

    assert client.post(f"{path}/ask", json=request).status_code == 401
    assert client.post(f"{path}/ask", headers=viewer, json=request).status_code == 403
    cross = path.replace(str(data["business"]), str(data["other"]))
    assert client.post(f"{cross}/ask", headers=owner, json=request).status_code == 403
    unknown = path.replace(context["order_id"], str(uuid4()))
    assert client.post(f"{unknown}/ask", headers=owner, json=request).status_code == 404
    for key in ("snapshot_id", "input_version", "financial_revision"):
        incomplete = {k: v for k, v in context.items() if k != key}
        response = client.post(f"{path}/ask", headers=owner, json=request | {"context": incomplete})
        assert response.status_code == 422

    for changed, code in (
        ({"order_id": str(uuid4())}, "WRONG_ORDER"),
        ({"snapshot_id": str(uuid4())}, "STALE_CONTEXT"),
        ({"financial_revision": context["financial_revision"] + 1}, "STALE_CONTEXT"),
        ({"input_version": context["input_version"] + 1}, "STALE_CONTEXT"),
        ({"saved_input_hash": "not-the-saved-hash"}, "STALE_CONTEXT"),
    ):
        response = client.post(
            f"{path}/ask", headers=owner, json=request | {"context": context | changed},
        )
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["status"] == "rejected" and report["error"]["code"] == code
        assert report["saved_input_hash"] is None and report["original"] is None


def test_ask_clarification_and_unsupported_requests(confirmed_ask):
    client, _, owner, path, context = confirmed_ask

    def ask(question, **extra):
        response = client.post(f"{path}/ask", headers=owner, json={
            "question": question, "context": context,
        } | extra)
        assert response.status_code == 200, response.text
        return response.json()

    first = ask("What if my supplier charges more?")
    assert first["status"] == "needs_clarification"
    assert first["pending"]["need"] == "supplier_cost_value"
    assert first["clarification"] and "5% more" in first["options"]
    followup = ask(
        "৫%", pending=first["pending"], context=context | {
            "saved_input_hash": first["saved_input_hash"],
        },
    )
    assert followup["status"] == "completed", followup
    assert followup["language"]["reply"] == "bn"
    assert followup["changes"][0]["value"] == 500
    outside_policy = ask("What if my customer pays 40% upfront?")
    assert "POLICY_MAX_ADVANCE" in {warning["code"] for warning in outside_policy["warnings"]}
    for question, reason in (
        ("Accept this order", "action_request"),
        ("What if I take a loan of 2 lakh?", "financing"),
    ):
        refused = ask(question)
        assert refused["status"] == "unsupported" and refused["unsupported_reason"] == reason
        assert refused["hypothetical"] is None and refused["pending"] is None


@pytest.mark.parametrize("failure", [False, True])
def test_ask_provider_result_is_checked_against_current_revision(
    confirmed_ask, failure,
):
    client, _, owner, path, context = confirmed_ask
    settings_path = path.split("/orders/")[0] + "/cash-settings"
    calls = []
    question = (
        "What if my supplier charges more?" if failure
        else "Imagine the buyer settles the balance 14 days after it is due"
    )

    class FakeProvider:
        provenance = "mock"
        change_revision = False

        def complete_json(self, system, user):
            payload = json.loads(user)
            assert set(payload) == {"canonical", "question", "kinds"}
            assert payload["question"] == question
            calls.append(payload)
            if self.change_revision:
                updated = client.patch(settings_path, headers=owner, json={
                    "expected_financial_revision": context["financial_revision"],
                    "max_advance_bps": 2500,
                })
                assert updated.status_code == 200, updated.text
            if failure:
                return ProviderFailure("TIMEOUT")
            return ProviderReply(
                {
                    "status": "changes",
                    "changes": [{"kind": "customer_delay_days", "days": 14}],
                },
                "fake-model", "fake", "",
            )

    provider = FakeProvider()
    client.app.state.agent_settings = AgentSettings(mode="live")
    client.app.state.agent_provider = provider
    request = {"question": question, "context": context}

    first = client.post(f"{path}/ask", headers=owner, json=request).json()
    if failure:
        assert first["status"] == "needs_clarification" and first["pending"] is not None
    else:
        assert first["status"] == "completed" and first["hypothetical"] is not None
    assert first["provenance"]["interpretation"] == ("template" if failure else "mock")
    assert first["provenance"]["fallback_code"] == ("TIMEOUT" if failure else None)
    provider.change_revision = True
    stale = client.post(f"{path}/ask", headers=owner, json=request)
    assert stale.status_code == 200, stale.text
    assert len(calls) == 2
    report = stale.json()
    assert report["status"] == "rejected" and report["error"]["code"] == "STALE_CONTEXT"
    assert report["original"] is None and report["hypothetical"] is None
    assert report["pending"] is None and report["options"] == [] and report["answer"] == []


@pytest.mark.parametrize("confirmed_ask", ["legacy"], indirect=True)
def test_ask_v2_requires_explicit_terms_and_keeps_what_if_v1(confirmed_ask):
    client, _, owner, path, context = confirmed_ask
    question = "What if the customer pays 15 days late?"
    rejected = client.post(f"{path}/ask", headers=owner, json={
        "question": question, "context": context,
    })
    assert rejected.status_code == 200, rejected.text
    result = rejected.json()
    assert result["status"] == "rejected"
    assert result["error"]["code"] == "EXPLICIT_TERMS_REQUIRED"
    assert result["original"] is None and result["hypothetical"] is None

    legacy = client.post(f"{path}/whatifs", headers=owner, json={
        "question": question,
        "snapshot_id": context["snapshot_id"],
        "expected_input_version": context["input_version"],
        "expected_financial_revision": context["financial_revision"],
    })
    assert legacy.status_code == 200, legacy.text
    assert legacy.json()["schema_version"] == "agent.whatif.v1"
    assert legacy.json()["status"] == "completed"
