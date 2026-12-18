"""Tests for Ticket 03: order write idempotency, UTC receipts, and evaluation recovery."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest

from orderfit_mobile.api.main import create_app
from orderfit_mobile.contracts.orders import ReopenOrder, UpdateOrder
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import evaluations as eval_svc
from orderfit_mobile.services import orders as orders_svc


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]] | None = None, scalar: Any = None) -> None:
        self._rows = rows or []
        self._scalar = scalar

    def mappings(self) -> _FakeResult:
        return self

    def one(self) -> dict[str, Any]:
        assert len(self._rows) == 1
        return self._rows[0]

    def one_or_none(self) -> dict[str, Any] | None:
        if not self._rows:
            return None
        assert len(self._rows) == 1
        return self._rows[0]

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)

    def scalar_one_or_none(self) -> Any:
        if self._scalar is not None:
            return self._scalar
        if not self._rows:
            return None
        first = self._rows[0]
        return next(iter(first.values()))


class _OrderCommandFakeDb:
    """Minimal in-memory SQLAlchemy Connection stub for order write idempotency tests."""

    def __init__(
        self,
        *,
        business_id: UUID,
        order_id: UUID,
        customer_id: UUID,
        version: int = 1,
        input_version: int = 1,
        status: str = "draft",
    ) -> None:
        self.business_id = business_id
        self.order_id = order_id
        self.customer_id = customer_id
        self.order: dict[str, Any] = {
            "id": order_id,
            "business_id": business_id,
            "public_ref": "PO-100",
            "customer_id": customer_id,
            "order_date": datetime(2026, 11, 25).date(),
            "delivery_date": datetime(2026, 12, 5).date(),
            "payment_days": 30,
            "order_value_minor": 100000,
            "cost_date": None,
            "cost_minor": None,
            "request_digest": b"",
            "version": version,
            "input_version": input_version,
            "status": status,
            "confirmed_snapshot_id": uuid4() if status == "confirmed" else None,
            "live_evaluation_id": None,
        }
        self.commands: dict[tuple[UUID, UUID, UUID], dict[str, Any]] = {}
        self.audits: list[dict[str, Any]] = []
        self.receipt_claimed_concurrently = False

    def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> _FakeResult:
        sql = " ".join(str(stmt).split())
        p = params or {}

        if "FROM mobile.order_command" in sql:
            key = (p["business"], p["actor"], p["key"])
            row = self.commands.get(key)
            return _FakeResult([row] if row is not None else [])

        if "INSERT INTO mobile.order_command" in sql:
            import json

            key = (p["business"], p["actor"], p["key"])
            assert "ON CONFLICT (business_id, actor_id, command_key) DO NOTHING" in sql
            if self.receipt_claimed_concurrently:
                return _FakeResult()
            self.commands[key] = {
                "id": p["id"],
                "business_id": p["business"],
                "order_id": p["order_id"],
                "actor_id": p["actor"],
                "command_key": p["key"],
                "operation": p["operation"],
                "request_digest": p["digest"],
                "response_payload": json.loads(p["response_payload"]),
            }
            return _FakeResult(scalar=p["id"])

        if "FROM mobile.order_draft" in sql and "FOR UPDATE" in sql:
            if p["business"] == self.business_id and p["order_id"] == self.order_id:
                return _FakeResult([dict(self.order)])
            return _FakeResult([])

        if sql.startswith("SELECT 1 FROM mobile.customer"):
            if p["business"] == self.business_id and p["customer"] == self.customer_id:
                return _FakeResult([{"ok": 1}], scalar=1)
            return _FakeResult([], scalar=None)

        if "UPDATE mobile.order_draft" in sql:
            if "public_ref = :reference" in sql:
                self.order.update(
                    {
                        "customer_id": p["customer"],
                        "public_ref": p["reference"],
                        "order_date": p["order_date"],
                        "delivery_date": p["delivery_date"],
                        "payment_days": p["payment_days"],
                        "order_value_minor": p["amount"],
                        "cost_date": p["cost_date"],
                        "cost_minor": p["cost"],
                        "status": "draft",
                        "confirmed_snapshot_id": None,
                        "live_evaluation_id": None,
                        "version": self.order["version"] + 1,
                        "input_version": self.order["input_version"] + 1,
                    }
                )
            else:
                self.order.update(
                    {
                        "status": "draft",
                        "confirmed_snapshot_id": None,
                        "live_evaluation_id": None,
                        "version": self.order["version"] + 1,
                        "input_version": self.order["input_version"] + 1,
                    }
                )
            return _FakeResult([dict(self.order, customer_name="Synthetic buyer")])

        if "INSERT INTO mobile.audit_log" in sql:
            self.audits.append(p)
            return _FakeResult([])

        raise AssertionError(f"Unexpected SQL in stub: {sql}")


def test_reopen_maps_concurrent_receipt_claim_to_conflict():
    db = _OrderCommandFakeDb(
        business_id=uuid4(), order_id=uuid4(), customer_id=uuid4(), status="confirmed"
    )
    db.receipt_claimed_concurrently = True

    with pytest.raises(ApiError) as conflict:
        orders_svc.reopen_order(
            db, db.business_id, uuid4(), uuid4(), db.order_id, ReopenOrder(expected_version=1)
        )

    assert conflict.value.status == 409
    assert conflict.value.detail.code == "IDEMPOTENCY_CONFLICT"


def test_update_order_requires_idempotency_key_and_replays_exact_receipt_before_version_check():
    business_id = uuid4()
    order_id = uuid4()
    customer_id = uuid4()
    actor_1 = uuid4()
    actor_2 = uuid4()
    db = _OrderCommandFakeDb(
        business_id=business_id,
        order_id=order_id,
        customer_id=customer_id,
        version=1,
    )
    key_1 = uuid4()
    body_1 = UpdateOrder(
        public_ref="PO-101",
        customer_id=customer_id,
        order_date="2026-11-25",
        delivery_date="2026-12-06",
        payment_days=30,
        order_value_minor="150000",
        supplier_cost=None,
        expected_version=1,
    )

    first = orders_svc.update_order(db, business_id, actor_1, key_1, order_id, body_1)
    assert first.version == 2
    assert first.public_ref == "PO-101"

    # Simulate subsequent edits that advance order version to 4
    db.order["version"] = 4

    # Exact replay by original user + business returns original receipt BEFORE version check
    replay = orders_svc.update_order(db, business_id, actor_1, key_1, order_id, body_1)
    assert replay == first
    assert replay.version == 2

    # Changed payload with same key -> 409 IDEMPOTENCY_CONFLICT
    changed = body_1.model_copy(update={"order_value_minor": "200000"})
    with pytest.raises(ApiError) as exc_conflict:
        orders_svc.update_order(db, business_id, actor_1, key_1, order_id, changed)
    assert exc_conflict.value.status == 409
    assert exc_conflict.value.detail.code == "IDEMPOTENCY_CONFLICT"

    # New key with stale expected_version -> 409 STALE_ORDER_VERSION
    with pytest.raises(ApiError) as exc_stale:
        orders_svc.update_order(db, business_id, actor_1, uuid4(), order_id, body_1)
    assert exc_stale.value.status == 409
    assert exc_stale.value.detail.code == "STALE_ORDER_VERSION"

    # Different actor cannot replay actor_1's command key; sees stale version instead
    with pytest.raises(ApiError) as exc_other_actor:
        orders_svc.update_order(db, business_id, actor_2, key_1, order_id, body_1)
    assert exc_other_actor.value.status == 409
    assert exc_other_actor.value.detail.code == "STALE_ORDER_VERSION"


def test_reopen_order_replays_exact_receipt_before_version_and_status_checks():
    business_id = uuid4()
    order_id = uuid4()
    customer_id = uuid4()
    actor = uuid4()
    db = _OrderCommandFakeDb(
        business_id=business_id,
        order_id=order_id,
        customer_id=customer_id,
        version=2,
        status="confirmed",
    )
    key = uuid4()
    body = ReopenOrder(expected_version=2)

    first = orders_svc.reopen_order(db, business_id, actor, key, order_id, body)
    assert first.status == "draft"
    assert first.version == 3

    # Order is later confirmed again at version 4
    db.order["status"] = "confirmed"
    db.order["version"] = 4

    replay = orders_svc.reopen_order(db, business_id, actor, key, order_id, body)
    assert replay == first
    assert replay.version == 3


def test_http_update_and_reopen_require_idempotency_key_header():
    app = create_app()
    schema = app.openapi()
    patch_op = schema["paths"]["/api/v1/businesses/{business_id}/orders/{order_id}"]["patch"]
    reopen_path = "/api/v1/businesses/{business_id}/orders/{order_id}/reopen-for-review"
    reopen_op = schema["paths"][reopen_path]["post"]

    for op in (patch_op, reopen_op):
        headers = [
            p for p in op["parameters"] if p["in"] == "header" and p["name"] == "Idempotency-Key"
        ]
        assert len(headers) == 1
        assert headers[0]["required"] is True


def test_confirmed_snapshot_view_normalizes_non_utc_timestamp_to_utc():
    dhaka_tz = timezone(timedelta(hours=6))
    dhaka_dt = datetime(2026, 11, 27, 8, 45, 12, 123456, tzinfo=dhaka_tz)
    row = {
        "id": uuid4(),
        "order_id": uuid4(),
        "snapshot_hash": b"\xab" * 32,
        "order_version": 1,
        "input_version": 1,
        "financial_revision": 1,
        "confirmed_by": uuid4(),
        "confirmed_at": dhaka_dt,
        "payload": {"forecast_reference_date": "2026-11-27"},
    }
    view = orders_svc._confirmed_snapshot_view(row)
    assert view.confirmed_at.tzinfo == UTC
    assert view.confirmed_at == dhaka_dt.astimezone(UTC)
    assert view.model_dump(mode="json")["confirmed_at"] == "2026-11-27T02:45:12.123456Z"


class _EvalFakeDb:
    """In-memory stub for evaluation recovery, expiring claims, and guarded finalization."""

    def __init__(self, *, business_id: UUID, order_id: UUID, snapshot_id: UUID) -> None:
        self.business_id = business_id
        self.order_id = order_id
        self.snapshot_id = snapshot_id
        self.fin_rev = 1
        self.order = {
            "id": order_id,
            "business_id": business_id,
            "version": 2,
            "input_version": 1,
            "status": "confirmed",
            "confirmed_snapshot_id": snapshot_id,
            "live_evaluation_id": None,
        }
        self.snapshot = {
            "id": snapshot_id,
            "snapshot_hash": b"\x11" * 32,
            "input_version": 1,
            "financial_revision": 1,
            "payload": {"forecast_reference_date": "2026-11-27"},
        }
        self.operations: dict[UUID, dict[str, Any]] = {}
        self.evaluations: dict[UUID, dict[str, Any]] = {}

    def begin(self) -> _EvalFakeDb:
        return self

    def __enter__(self) -> _EvalFakeDb:
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> _FakeResult:
        sql = " ".join(str(stmt).split())
        p = params or {}

        if sql.startswith("SELECT set_config"):
            return _FakeResult([])

        if "SELECT financial_revision FROM mobile.business" in sql:
            return _FakeResult([{"financial_revision": self.fin_rev}], scalar=self.fin_rev)

        if "FROM mobile.evaluation_operation" in sql and "command_key = :key" in sql:
            for op in self.operations.values():
                if (
                    op["business_id"] == p["business"]
                    and op["actor_id"] == p["actor"]
                    and op["command_key"] == p["key"]
                ):
                    return _FakeResult([dict(op)])
            return _FakeResult([])

        if "FROM mobile.evaluation_operation" in sql and "AND id = :op_id" in sql:
            op = self.operations.get(p["op_id"])
            if op is None or op["business_id"] != p["business"]:
                return _FakeResult([])
            return _FakeResult([dict(op)])

        if "LEFT JOIN LATERAL" in sql and "FROM mobile.evaluation_operation" in sql:
            if p["business"] != self.business_id or p["order_id"] != self.order_id:
                return _FakeResult([])
            operations = [
                dict(op) for op in self.operations.values() if op["order_id"] == self.order_id
            ]
            operations.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
            return _FakeResult(operations or [{"id": None}])

        if "FROM mobile.evaluation_operation" in sql and "AND order_id = :order_id" in sql:
            rows = [
                dict(op)
                for op in self.operations.values()
                if op["business_id"] == p["business"] and op["order_id"] == p["order_id"]
            ]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return _FakeResult(rows)

        if "SELECT 1 FROM mobile.order_draft" in sql:
            if p["business"] == self.business_id and p["order_id"] == self.order_id:
                return _FakeResult([{"ok": 1}], scalar=1)
            return _FakeResult([], scalar=None)

        if "FROM mobile.order_draft" in sql and "FOR UPDATE" in sql:
            if p["business"] == self.business_id and p["order_id"] == self.order_id:
                return _FakeResult([dict(self.order)])
            return _FakeResult([])

        if "FROM mobile.input_snapshot" in sql:
            if p["snapshot_id"] == self.snapshot_id:
                return _FakeResult([dict(self.snapshot)])
            return _FakeResult([])

        if "INSERT INTO mobile.evaluation_operation" in sql:
            now = datetime.now(UTC)
            self.operations[p["id"]] = {
                "id": p["id"],
                "business_id": p["business"],
                "order_id": p["order_id"],
                "snapshot_id": p["snapshot_id"],
                "actor_id": p["actor"],
                "command_key": p["key"],
                "request_digest": p["digest"],
                "status": "running",
                "evaluation_id": None,
                "error_code": None,
                "error_message": None,
                "created_at": now,
                "completed_at": None,
                "claim_token": p["claim_token"],
                "lease_expires_at": p["lease_expires_at"],
                "attempt_count": p["attempt_count"],
                "max_attempts": p["max_attempts"],
            }
            return _FakeResult([])

        if "UPDATE mobile.evaluation_operation" in sql:
            op = self.operations[p["op_id"]]
            if "claim_token = :claim_token" in sql:
                op["status"] = "running"
                op["claim_token"] = p["claim_token"]
                op["lease_expires_at"] = p["lease_expires_at"]
                op["attempt_count"] = op["attempt_count"] + 1
            elif "SET status = 'failed'" in sql:
                op["status"] = "failed"
                op["error_code"] = p["code"]
                op["error_message"] = p["msg"]
                op["completed_at"] = p["now"]
                op["claim_token"] = None
                op["lease_expires_at"] = None
            elif "SET status = 'succeeded'" in sql:
                op["status"] = "succeeded"
                op["evaluation_id"] = p["eval_id"]
                op["completed_at"] = p["now"]
                op["claim_token"] = None
                op["lease_expires_at"] = None
            return _FakeResult([dict(op)])

        if "INSERT INTO mobile.evaluation" in sql:
            self.evaluations[p["id"]] = dict(p)
            return _FakeResult([])

        if "UPDATE mobile.order_draft SET live_evaluation_id = :eval_id" in sql:
            self.order["live_evaluation_id"] = p["eval_id"]
            return _FakeResult([])

        if "INSERT INTO mobile.audit_log" in sql:
            return _FakeResult([])

        raise AssertionError(f"Unexpected SQL in eval stub: {sql}")


def _dummy_computed() -> Any:
    from orderfit_mobile.contracts.evaluations import (
        CounterTermOptionView,
        ScenarioSummaryView,
    )

    scenario = ScenarioSummaryView(
        scenario="base",
        lowest_balance_minor="1000",
        lowest_headroom_minor="500",
        lowest_date="2026-11-28",
        lowest_balance_date="2026-11-28",
        shortfall_minor="0",
        max_funding_gap_minor="0",
        absolute_gap_minor="0",
        shortage_days=0,
        final_balance_minor="2000",
        hard_feasible=True,
        meets_target=True,
    )
    as_is = CounterTermOptionView(
        option_key="accept_as_is",
        kind="accept",
        deposit_pct=0,
        extension_days=0,
        extension_surcharge_bps=0,
        resilience_level=3,
        net_revenue_minor="10000",
        concession_minor="0",
        surcharge_minor="0",
        profit_before_financing_minor="2000",
        base_incremental_profit_minor="2000",
        financing_cost_minor="0",
        borrowed_minor="0",
        profit_given_up_minor="0",
        excluded_cost_keys=[],
        cash_terms=[],
        hard_feasible=True,
        meets_target=True,
        scenarios=[scenario],
    )
    return eval_svc.ComputedEvaluation(
        engine_version="test-1",
        reference_input_hash="aa" * 32,
        decision="accept_as_is",
        risk_level="safe",
        target_resilience_level=2,
        reason_codes=[],
        baseline=[scenario],
        as_is=as_is,
        counter_terms=[],
        recommended_option_key="accept_as_is",
        minimum_change=None,
        assumptions=[],
        alerts=[],
        series_by_option={},
    )


def test_list_order_operations_and_resume_with_expiring_claim_and_guarded_finalization(
    monkeypatch,
):
    business_id = uuid4()
    order_id = uuid4()
    snapshot_id = uuid4()
    actor = uuid4()
    op_id = uuid4()
    engine = _EvalFakeDb(business_id=business_id, order_id=order_id, snapshot_id=snapshot_id)

    # Seed an interrupted running operation with an active lease
    active_claim = uuid4()
    engine.operations[op_id] = {
        "id": op_id,
        "business_id": business_id,
        "order_id": order_id,
        "snapshot_id": snapshot_id,
        "actor_id": actor,
        "command_key": uuid4(),
        "request_digest": b"\x00" * 32,
        "status": "running",
        "evaluation_id": None,
        "error_code": None,
        "error_message": None,
        "created_at": datetime.now(UTC) - timedelta(seconds=5),
        "completed_at": None,
        "claim_token": active_claim,
        "lease_expires_at": datetime.now(UTC) + timedelta(seconds=30),
        "attempt_count": 1,
        "max_attempts": 3,
    }

    monkeypatch.setattr(eval_svc, "snapshot_forecast_is_current", lambda _p: True)
    compute_calls = 0

    def fake_compute(_p):
        nonlocal compute_calls
        compute_calls += 1
        return _dummy_computed()

    monkeypatch.setattr(eval_svc, "compute_order_evaluation", fake_compute)

    # Discoverable from the Order
    ops = eval_svc.list_order_operations(engine, business_id, order_id)
    assert len(ops) == 1
    assert ops[0].operation_id == op_id
    assert ops[0].status == "running"

    # Active lease prevents duplicate computation
    still_running = eval_svc.resume_evaluation_operation(engine, business_id, actor, op_id)
    assert still_running.status == "running"
    assert compute_calls == 0

    # Expire the lease -> resume claims it and succeeds
    engine.operations[op_id]["lease_expires_at"] = datetime.now(UTC) - timedelta(seconds=1)
    resumed = eval_svc.resume_evaluation_operation(engine, business_id, actor, op_id)
    assert resumed.status == "succeeded"
    assert resumed.evaluation_id is not None
    assert resumed.attempt_count == 2
    assert compute_calls == 1
    assert engine.order["live_evaluation_id"] == resumed.evaluation_id


def test_bounded_retries_fail_operation_when_max_attempts_exhausted(monkeypatch):
    business_id = uuid4()
    order_id = uuid4()
    snapshot_id = uuid4()
    actor = uuid4()
    op_id = uuid4()
    engine = _EvalFakeDb(business_id=business_id, order_id=order_id, snapshot_id=snapshot_id)
    engine.operations[op_id] = {
        "id": op_id,
        "business_id": business_id,
        "order_id": order_id,
        "snapshot_id": snapshot_id,
        "actor_id": actor,
        "command_key": uuid4(),
        "request_digest": b"\x00" * 32,
        "status": "running",
        "evaluation_id": None,
        "error_code": None,
        "error_message": None,
        "created_at": datetime.now(UTC) - timedelta(minutes=2),
        "completed_at": None,
        "claim_token": uuid4(),
        "lease_expires_at": datetime.now(UTC) - timedelta(seconds=1),
        "attempt_count": 3,
        "max_attempts": 3,
    }
    monkeypatch.setattr(eval_svc, "snapshot_forecast_is_current", lambda _p: True)

    failed = eval_svc.resume_evaluation_operation(engine, business_id, actor, op_id)
    assert failed.status == "failed"
    assert failed.error_code == "EVALUATION_RETRIES_EXHAUSTED"
    assert failed.evaluation_id is None


def test_guarded_finalization_prevents_stale_claim_from_overwriting_newer_result(monkeypatch):
    business_id = uuid4()
    order_id = uuid4()
    snapshot_id = uuid4()
    actor = uuid4()
    op_id = uuid4()
    newer_eval_id = uuid4()
    engine = _EvalFakeDb(business_id=business_id, order_id=order_id, snapshot_id=snapshot_id)
    engine.operations[op_id] = {
        "id": op_id,
        "business_id": business_id,
        "order_id": order_id,
        "snapshot_id": snapshot_id,
        "actor_id": actor,
        "command_key": uuid4(),
        "request_digest": b"\x00" * 32,
        "status": "running",
        "evaluation_id": None,
        "error_code": None,
        "error_message": None,
        "created_at": datetime.now(UTC) - timedelta(minutes=1),
        "completed_at": None,
        "claim_token": uuid4(),
        "lease_expires_at": datetime.now(UTC) - timedelta(seconds=1),
        "attempt_count": 1,
        "max_attempts": 3,
    }
    monkeypatch.setattr(eval_svc, "snapshot_forecast_is_current", lambda _p: True)

    def steal_claim_during_compute(_p):
        # Simulate another worker claiming and finishing while this worker was computing
        engine.operations[op_id]["claim_token"] = None
        engine.operations[op_id]["status"] = "succeeded"
        engine.operations[op_id]["evaluation_id"] = newer_eval_id
        engine.order["live_evaluation_id"] = newer_eval_id
        return _dummy_computed()

    monkeypatch.setattr(eval_svc, "compute_order_evaluation", steal_claim_during_compute)

    result = eval_svc.resume_evaluation_operation(engine, business_id, actor, op_id)
    assert result.status == "succeeded"
    assert result.evaluation_id == newer_eval_id
    assert engine.order["live_evaluation_id"] == newer_eval_id
    assert len(engine.evaluations) == 0
