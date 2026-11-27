from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from orderfit_mobile.api.deps import BusinessAccess, access, bearer_digest
from orderfit_mobile.api.main import create_app
from orderfit_mobile.contracts.bundles import (
    ApprovalView,
    ApproveBundleRequest,
    BundleView,
    ExecutionRunView,
    SandboxReceiptView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.bundles import _has_newer_bundle, _validate_bundle


def _sample_bundle(
    *,
    business_id=None,
    order_id=None,
    is_stale: bool = False,
    with_approval: bool = False,
    with_execution: bool = False,
) -> BundleView:
    biz = business_id or uuid4()
    order = order_id or uuid4()
    bundle_id = uuid4()
    bundle_hash = "a" * 64
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    approval = (
        ApprovalView(
            id=uuid4(),
            business_id=biz,
            bundle_id=bundle_id,
            order_id=order,
            bundle_hash=bundle_hash,
            step_up_grant_id=uuid4(),
            approved_by=uuid4(),
            approved_at=now,
        )
        if with_approval
        else None
    )
    execution = (
        ExecutionRunView(
            id=uuid4(),
            business_id=biz,
            bundle_id=bundle_id,
            approval_id=approval.id if approval else uuid4(),
            order_id=order,
            bundle_hash=bundle_hash,
            recipient="buyer@example.com",
            subject="[SANDBOX] OrderFit payment terms for ORD-1",
            body="Hello",
            receipt=SandboxReceiptView(
                recipient="buyer@example.com",
                subject="[SANDBOX] OrderFit payment terms for ORD-1",
                bundle_hash=bundle_hash,
                approval_id=approval.id if approval else uuid4(),
                recorded_at=now,
            ),
            executed_by=uuid4(),
            executed_at=now,
        )
        if with_execution
        else None
    )
    return BundleView(
        id=bundle_id,
        business_id=biz,
        order_id=order,
        evaluation_id=uuid4(),
        snapshot_id=uuid4(),
        order_version=2,
        input_version=1,
        financial_revision=1,
        option_key="as_is",
        recipient="buyer@example.com",
        subject="[SANDBOX] OrderFit payment terms for ORD-1",
        body="Hello",
        bundle_hash=bundle_hash,
        created_by=uuid4(),
        created_at=now,
        expires_at=now + timedelta(hours=24),
        is_stale=is_stale,
        approval=approval,
        execution=execution,
    )


def test_list_order_bundles_route_returns_bundles_for_authorized_member(monkeypatch):
    biz = uuid4()
    order = uuid4()
    user = uuid4()
    expected = [
        _sample_bundle(business_id=biz, order_id=order, with_approval=True, with_execution=True),
        _sample_bundle(business_id=biz, order_id=order, is_stale=True),
    ]

    def fake_list(db, business_id, order_id):
        assert business_id == biz
        assert order_id == order
        return expected

    monkeypatch.setattr("orderfit_mobile.api.routes.bundles.list_order_bundles", fake_list)

    app = create_app()
    app.dependency_overrides[access] = lambda: BusinessAccess(
        db=SimpleNamespace(),
        business_id=biz,
        user_id=user,
        role="risk_officer",
    )

    with TestClient(app) as client:
        resp = client.get(f"/api/v1/businesses/{biz}/orders/{order}/bundles")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert body[0]["id"] == str(expected[0].id)
    assert body[0]["execution"]["receipt"]["mode"] == "sandbox"
    assert body[1]["is_stale"] is True


def test_approve_route_denies_unpermitted_roles_before_service():
    biz = uuid4()
    bundle_id = uuid4()
    user = uuid4()
    for role in ("commercial_lead", "bookkeeper", "viewer"):
        app = create_app()
        app.dependency_overrides[access] = lambda r=role: BusinessAccess(
            db=SimpleNamespace(),
            business_id=biz,
            user_id=user,
            role=r,
        )
        app.dependency_overrides[bearer_digest] = lambda: b"\x01" * 32

        with TestClient(app) as client:
            resp = client.post(
                f"/api/v1/businesses/{biz}/bundles/{bundle_id}/approvals",
                headers={"Idempotency-Key": str(uuid4())},
                json={
                    "bundle_id": str(bundle_id),
                    "bundle_hash": "a" * 64,
                    "step_up_grant_id": str(uuid4()),
                    "expected_version": 1,
                    "expected_input_version": 1,
                    "expected_financial_revision": 1,
                },
            )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "APPROVAL_FORBIDDEN"


def test_validate_bundle_rejects_superseded_bundle_even_when_order_versions_match(monkeypatch):
    biz = uuid4()
    order_id = uuid4()
    snap_id = uuid4()
    eval_id = uuid4()
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)

    class FakeResult:
        def __init__(self, value):
            self._value = value

        def scalar_one(self):
            return self._value

    class FakeDb:
        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "clock_timestamp" in sql:
                return FakeResult(now)
            raise AssertionError(f"Unexpected SQL in unit test: {sql}")

    monkeypatch.setattr(
        "orderfit_mobile.services.bundles._has_newer_bundle",
        lambda db, bundle: True,
    )
    monkeypatch.setattr(
        "orderfit_mobile.services.bundles.snapshot_forecast_is_current",
        lambda payload: True,
    )

    order_state = {
        "version": 2,
        "input_version": 1,
        "financial_revision": 1,
        "confirmed_snapshot_id": snap_id,
        "live_evaluation_id": eval_id,
        "snapshot_payload": {},
    }
    bundle = {
        "id": uuid4(),
        "business_id": biz,
        "order_id": order_id,
        "order_version": 2,
        "input_version": 1,
        "financial_revision": 1,
        "snapshot_id": snap_id,
        "evaluation_id": eval_id,
        "created_at": now - timedelta(minutes=5),
        "expires_at": now + timedelta(hours=23),
        "bundle_hash": bytes.fromhex("a" * 64),
    }
    body = ApproveBundleRequest(
        bundle_id=bundle["id"],
        bundle_hash="a" * 64,
        step_up_grant_id=uuid4(),
        expected_version=2,
        expected_input_version=1,
        expected_financial_revision=1,
    )

    assert callable(_has_newer_bundle)
    with pytest.raises(ApiError) as exc_info:
        _validate_bundle(FakeDb(), order_state, bundle, body)
    assert exc_info.value.status == 409
    assert exc_info.value.detail.code == "BUNDLE_SUPERSEDED"
