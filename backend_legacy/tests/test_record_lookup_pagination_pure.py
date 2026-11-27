"""Pure unit tests for scoped deal public_ref lookup and action-history cursor pagination."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from orderfit.api.errors import ApplicationError
from orderfit.api.routes import bundles as bundles_route
from orderfit.api.routes import deals as deals_route
from orderfit.services import execution
from orderfit.store.repositories import DealRepository


class _FakeResult:
    def __init__(self, *, scalar=None, rows=None):
        self._scalar = scalar
        self._rows = rows or []

    def scalar_one(self):
        return self._scalar

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _FakeConn:
    def __init__(self, *, revision=7, rows=None):
        self.revision = revision
        self.rows = rows or []
        self.queries = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.queries.append((sql, params))
        if "SELECT financial_revision FROM business" in sql:
            return _FakeResult(scalar=self.revision)
        return _FakeResult(rows=self.rows)


def test_list_deals_supports_public_ref_filter(monkeypatch):
    captured = {}
    business_id = uuid4()
    deal_id = uuid4()
    now = datetime(2026, 11, 27, 0, 0, tzinfo=UTC)
    row = {
        "id": deal_id,
        "business_id": business_id,
        "public_ref": "PO-999",
        "customer_id": None,
        "status": "ingesting",
        "version": 1,
        "input_version": 1,
        "currency": "BDT",
        "start_date": now.date(),
        "opening_cash_minor": None,
        "order_value_minor": None,
        "inputs": {},
        "live_evaluation_id": None,
        "negotiation_round": 0,
        "is_stale": False,
        "findings": [],
        "allowed_actions": [],
    }

    def fake_collection_page(c, query, table, b_id, sort, limit, offset, *, cursor=None, cursors=None, scope=None, filters=None):
        captured["sql"] = str(query)
        captured["filters"] = filters
        return [row], None

    monkeypatch.setattr("orderfit.store.repositories.collection_page", fake_collection_page)
    monkeypatch.setattr("orderfit.store.repositories._row_to_deal", lambda c, r, rev: SimpleNamespace(id=r["id"], public_ref=r["public_ref"]))
    conn = _FakeConn()

    page = DealRepository.list_deals(conn, business_id, limit=50, offset=0, public_ref="  PO-999 ")

    assert [d.public_ref for d in page.items] == ["PO-999"]
    assert captured["filters"] == {"public_ref": "po-999"}
    assert "lower(" in captured["sql"].lower()
    assert "public_ref" in captured["sql"].lower()
    assert "lower(btrim(deal.public_ref))" in captured["sql"].lower()
    assert "public_ref" in deals_route.list_deals.__code__.co_varnames


def test_actions_page_accepts_cursor_and_rejects_invalid_cursor(monkeypatch):
    business_id = uuid4()
    deal_id = uuid4()
    scope = SimpleNamespace(business_id=business_id, user_id=uuid4())
    all_rows = [
        {
            "id": uuid4(),
            "run_id": uuid4(),
            "item_key": f"item-{i}",
            "kind": "message",
            "status": "sent",
            "executed_at": datetime(2026, 11, 27, 0, i, tzinfo=UTC),
            "failure_reason": None,
            "payload": {},
            "effect_kind": "outbox",
            "effect_hash": "a" * 64,
            "effect_at": datetime(2026, 11, 27, 0, i, tzinfo=UTC),
            "effect_original": None,
        }
        for i in range(3)
    ]

    monkeypatch.setattr(execution.repo, "_one", lambda c, sql, **kw: {"id": deal_id})
    monkeypatch.setattr(
        execution.repo,
        "run_actions",
        lambda c, b_id, *, deal_id=None, limit=None, offset=0, **kw: all_rows[offset : offset + limit],
    )

    page1 = execution.actions_page(None, scope, deal_id, offset=0, limit=2, cursor=None)
    assert [a.item_key for a in page1.items] == ["item-0", "item-1"]
    assert page1.next_cursor == "2"

    page2 = execution.actions_page(None, scope, deal_id, offset=0, limit=2, cursor=page1.next_cursor)
    assert [a.item_key for a in page2.items] == ["item-2"]
    assert page2.next_cursor is None

    with pytest.raises(ApplicationError) as conflict:
        execution.actions_page(None, scope, deal_id, offset=2, limit=2, cursor="2")
    assert conflict.value.status == 422
    assert conflict.value.code == "INVALID_CURSOR"

    for bad in ("abc", "-1"):
        with pytest.raises(ApplicationError) as invalid:
            execution.actions_page(None, scope, deal_id, offset=0, limit=2, cursor=bad)
        assert invalid.value.status == 422
        assert invalid.value.code == "INVALID_CURSOR"

    assert "cursor" in bundles_route.actions.__code__.co_varnames
