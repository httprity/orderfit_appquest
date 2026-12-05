from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from orderfit_mobile.contracts.cash_entries import (
    CorrectCashObligation,
    RecordCashObligation,
    RecordCashPosting,
    RecordObligationDateRevision,
    ReverseCashPosting,
)
from orderfit_mobile.contracts.cheques import ChequeFee, RecordCheque, TransitionCheque
from orderfit_mobile.contracts.orders import OrderView
from orderfit_mobile.contracts.settlements import (
    CorrectSettlement,
    RecordSettlement,
    RecordUnallocatedCash,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services import (
    business_cash_projection,
    cash_entries,
    cheques,
    evaluations,
    obligation_forecast,
    orders,
    settlements,
)


class _ScalarResult:
    def __init__(self, value=None):
        self._value = value

    def scalar_one(self):
        return self._value

    def scalar_one_or_none(self):
        return self._value

    def mappings(self):
        return self

    def one_or_none(self):
        return self._value

    def one(self):
        return self._value

    def all(self):
        return self._value if isinstance(self._value, list) else []


class _FakeDb:
    """Minimal SQLAlchemy Connection stub returning queued results per execute()."""

    def __init__(self, results):
        self._results = list(results)

    def execute(self, _stmt, _params=None):
        if not self._results:
            return _ScalarResult(None)
        return _ScalarResult(self._results.pop(0))


def test_bangladesh_midnight_boundary(monkeypatch):
    class _FixedDatetime(datetime):
        current = datetime(2026, 11, 27, 17, 59, 59, tzinfo=UTC)

        @classmethod
        def now(cls, tz=None):
            return cls.current.astimezone(tz) if tz else cls.current

    monkeypatch.setattr(obligation_forecast, "datetime", _FixedDatetime)
    assert obligation_forecast.cash_reference_date() == date(2026, 11, 27)

    _FixedDatetime.current = datetime(2026, 11, 27, 18, 0, 0, tzinfo=UTC)
    assert obligation_forecast.cash_reference_date() == date(2026, 11, 28)


def test_expected_cash_and_date_revisions_remain_forecastable():
    future = "2026-12-31"
    ob = RecordCashObligation(
        direction="in",
        amount_minor="50000",
        due_date=future,
        description="Expected invoice",
        source="inv-1",
    )
    corr = CorrectCashObligation(
        direction="in",
        amount_minor="50000",
        due_date=future,
        description="Expected invoice",
        source="inv-1",
        reason="Updated due date",
    )
    rev = RecordObligationDateRevision(
        expected_revision=0,
        expected_date=future,
        reason="Customer confirmed",
    )
    assert ob.due_date == date(2026, 12, 31)
    assert corr.due_date == date(2026, 12, 31)
    assert rev.expected_date == date(2026, 12, 31)


def test_settlement_contracts_reject_invalid_calendar_dates():
    with pytest.raises(ValidationError):
        RecordSettlement(amount_minor="1000", effective_date="2026-02-30")
    with pytest.raises(ValidationError):
        RecordUnallocatedCash(direction="in", amount_minor="1000", effective_date="1999-12-31")
    with pytest.raises(ValidationError):
        CorrectSettlement(
            corrected_amount_minor="500",
            effective_date="2026-02-29",
            reason="Not a leap year",
        )


def test_record_settlement_rejects_future_bangladesh_date(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    monkeypatch.setattr(settlements, "cash_reference_date", lambda: date(2026, 11, 27))
    db = _FakeDb([1, None])  # financial_revision, no idempotency recovery
    with pytest.raises(ApiError) as exc:
        settlements.record_settlement(
            db,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            uuid4(),
            RecordSettlement(amount_minor="1000", effective_date="2026-11-28"),
        )
    assert exc.value.status == 422
    assert exc.value.detail.code == "FUTURE_CASH_DATE"


def test_record_unallocated_cash_rejects_future_bangladesh_date(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    monkeypatch.setattr(settlements, "cash_reference_date", lambda: date(2026, 11, 27))
    db = _FakeDb([1, None])
    with pytest.raises(ApiError) as exc:
        settlements.record_unallocated_cash(
            db,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            RecordUnallocatedCash(direction="in", amount_minor="1000", effective_date="2026-11-28"),
        )
    assert exc.value.status == 422
    assert exc.value.detail.code == "FUTURE_CASH_DATE"


def test_correct_settlement_enforces_chronology_between_original_and_today(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    monkeypatch.setattr(settlements, "cash_reference_date", lambda: date(2026, 11, 27))
    target_row = {
        "id": uuid4(),
        "obligation_id": uuid4(),
        "cash_posting_id": uuid4(),
        "delta_minor": 1000,
        "effective_date": date(2026, 11, 20),
        "corrects_settlement_id": None,
    }

    # Future adjustment date rejected
    db_future = _FakeDb([1, None, None, target_row, False])
    with pytest.raises(ApiError) as exc_future:
        settlements.correct_settlement(
            db_future,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            target_row["id"],
            CorrectSettlement(
                corrected_amount_minor="500",
                effective_date="2026-11-28",
                reason="Too late",
            ),
        )
    assert exc_future.value.status == 422
    assert exc_future.value.detail.code == "FUTURE_CASH_DATE"

    # Adjustment predating original settlement rejected
    db_before = _FakeDb([1, None, None, target_row, False])
    with pytest.raises(ApiError) as exc_before:
        settlements.correct_settlement(
            db_before,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            target_row["id"],
            CorrectSettlement(
                corrected_amount_minor="500",
                effective_date="2026-11-19",
                reason="Predates original",
            ),
        )
    assert exc_before.value.status == 422
    assert exc_before.value.detail.code == "INVALID_CORRECTION_DATE"


def test_standalone_cash_posting_and_reversal_reject_future_date(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    db = _FakeDb([1, None])
    with pytest.raises(ApiError) as exc:
        cash_entries.record_cash_posting(
            db,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            RecordCashPosting(
                direction="in",
                amount_minor="1000",
                effective_date="2026-11-28",
                reference="ref-1",
            ),
        )
    assert exc.value.status == 422
    assert exc.value.detail.code == "FUTURE_CASH_DATE"

    db_rev = _FakeDb([1, None])
    with pytest.raises(ApiError) as exc_rev:
        cash_entries.record_cash_posting(
            db_rev,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            ReverseCashPosting(
                effective_date="2026-11-28",
                reason="Wrong entry",
                reference="ref-1",
            ),
            original_id=uuid4(),
        )
    assert exc_rev.value.status == 422
    assert exc_rev.value.detail.code == "FUTURE_CASH_DATE"


def test_cheque_record_transition_and_fee_reject_future_date(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    db = _FakeDb([None])
    with pytest.raises(ApiError) as exc_rec:
        cheques.record_cheque(
            db,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            uuid4(),
            RecordCheque(amount_minor="1000", effective_date="2026-11-28", reference="CHQ-1"),
        )
    assert exc_rec.value.status == 422
    assert exc_rec.value.detail.code == "FUTURE_CASH_DATE"

    db_tr = _FakeDb([None])
    with pytest.raises(ApiError) as exc_tr:
        cheques.transition_cheque(
            db_tr,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            uuid4(),
            TransitionCheque(status="deposited", effective_date="2026-11-28"),
        )
    assert exc_tr.value.status == 422
    assert exc_tr.value.detail.code == "FUTURE_CASH_DATE"

    # Dishonoured on today, but fee dated tomorrow
    monkeypatch.setattr(
        cheques,
        "list_cheques",
        lambda _db, _b, _cid=None: [
            SimpleNamespace(
                id=uuid4(),
                obligation_id=uuid4(),
                amount_minor="1000",
                reference="CHQ-1",
                status="deposited",
                history=[
                    SimpleNamespace(
                        status="deposited",
                        effective_date=date(2026, 11, 25),
                        cash_posting_id=None,
                        allocated_minor="0",
                    )
                ],
            )
        ],
    )
    db_fee = _FakeDb([None])
    with pytest.raises(ApiError) as exc_fee:
        cheques.transition_cheque(
            db_fee,  # type: ignore[arg-type]
            uuid4(),
            uuid4(),
            uuid4(),
            uuid4(),
            TransitionCheque(
                status="dishonoured",
                effective_date="2026-11-27",
                fee=ChequeFee(amount_minor="500", effective_date="2026-11-28", reference="FEE-1"),
            ),
        )
    assert exc_fee.value.status == 422
    assert exc_fee.value.detail.code == "FUTURE_CASH_DATE"


def test_review_order_surfaces_existing_future_actual_cash_postings(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    monkeypatch.setattr(orders, "cash_reference_date", lambda: date(2026, 11, 27), raising=False)
    business_id = uuid4()
    order_id = uuid4()
    actor_id = uuid4()
    now = datetime(2026, 11, 27, 6, 0, tzinfo=UTC)
    monkeypatch.setattr(
        orders,
        "get_order",
        lambda _db, _b, _o: OrderView(
            id=order_id,
            business_id=business_id,
            public_ref="ORD-0001",
            customer_id=uuid4(),
            order_date=date(2026, 11, 27),
            delivery_date=date(2026, 12, 5),
            payment_days=30,
            order_value_minor="100000",
            supplier_cost=None,
            version=1,
            input_version=1,
            status="draft",
            confirmed_snapshot_id=None,
            live_evaluation_id=None,
        ),
    )
    monkeypatch.setattr(business_cash_projection, "list_cheques", lambda _db, _b: [])
    monkeypatch.setattr(
        business_cash_projection,
        "read_opening_reconciliation",
        lambda _db, _b, _c: SimpleNamespace(postings=[], balance_version=None),
    )
    future_posting = {
        "id": uuid4(),
        "business_id": business_id,
        "kind": "unallocated",
        "direction": "in",
        "amount_minor": 25000,
        "effective_date": date(2026, 12, 2),
        "reference": "FUT-1",
        "note": None,
        "corrects_posting_id": None,
        "correction_reason": None,
        "created_by": actor_id,
        "created_at": now,
    }
    db = _FakeDb(
        [
            {
                "financial_revision": 1,
                "sector": "apparel",
                "currency": "BDT",
                "opening_cash_minor": 500000,
                "opening_cash_date": date(2026, 11, 1),
                "opening_cash_source": "Bank statement",
                "records_complete_through": None,
                "records_coverage_recorded_by": None,
                "records_coverage_recorded_at": None,
                "max_advance_bps": None,
                "reserve_buffer_minor": None,
            },
            [
                {
                    "id": uuid4(),
                    "revision": 1,
                    "min_reserve_minor": 100000,
                    "effective_date": date(2026, 11, 1),
                    "source": "Board policy",
                }
            ],
            [],  # obligation_rows
            [future_posting],  # posting_rows
        ]
    )
    review, candidate = orders._resolve_review(db, business_id, order_id)  # type: ignore[arg-type]
    codes = [f.code for f in review.findings]
    assert "FUTURE_ACTUAL_CASH_POSTING" in codes
    assert candidate is not None
    assert len(candidate.cash_postings) == 1
    assert candidate.cash_postings[0].effective_date == date(2026, 12, 2)


def test_scenario_summary_preserves_distinct_shortfall_and_order_breach_dates():
    metrics = SimpleNamespace(
        lowest_balance=-50_000,
        headroom=-150_000,
        lowest_date=date(2026, 12, 10),
        first_shortfall_date=date(2026, 12, 1),
        first_violation_date=date(2026, 12, 8),
        max_funding_gap=75_000,
        absolute_gap_vs_reserve=150_000,
        order_caused_violation_days=3,
        final_balance=200_000,
        feasible=False,
    )
    summary = evaluations._scenario_summary("base", metrics, target_level=2, resilience=1)
    assert summary.first_reserve_shortfall_date == date(2026, 12, 1)
    assert summary.first_order_caused_breach_date == date(2026, 12, 8)


def test_review_order_derives_expected_certainty_for_accepted_order_receivable_only(monkeypatch):
    monkeypatch.setattr(obligation_forecast, "cash_reference_date", lambda: date(2026, 11, 27))
    monkeypatch.setattr(orders, "cash_reference_date", lambda: date(2026, 11, 27), raising=False)
    business_id = uuid4()
    order_id = uuid4()
    accepted_id = uuid4()
    ar_id = uuid4()
    ap_id = uuid4()
    opening_id = uuid4()
    monkeypatch.setattr(
        orders,
        "get_order",
        lambda _db, _b, _o: OrderView(
            id=order_id,
            business_id=business_id,
            public_ref="ORD-0002",
            customer_id=uuid4(),
            order_date=date(2026, 11, 27),
            delivery_date=date(2026, 12, 5),
            payment_days=30,
            order_value_minor="100000",
            supplier_cost=None,
            version=1,
            input_version=1,
            status="draft",
            confirmed_snapshot_id=None,
            live_evaluation_id=None,
        ),
    )
    monkeypatch.setattr(business_cash_projection, "list_cheques", lambda _db, _b: [])
    monkeypatch.setattr(
        business_cash_projection,
        "read_opening_reconciliation",
        lambda _db, _b, _c: SimpleNamespace(postings=[], balance_version=None),
    )
    obligation_rows = [
        {
            "id": ar_id,
            "revision": 0,
            "direction": "in",
            "amount_minor": 200000,
            "event_date": date(2026, 12, 10),
            "description": "ORD-0001 customer receivable",
            "source": "Accepted order",
            "recorded_by": None,
            "accepted_order_id": accepted_id,
            "expected_date": None,
            "date_revised_at": None,
            "settled_minor": 50000,
        },
        {
            "id": ap_id,
            "revision": 0,
            "direction": "out",
            "amount_minor": 80000,
            "event_date": date(2026, 12, 6),
            "description": "ORD-0001 supplier payable",
            "source": "Accepted order",
            "recorded_by": None,
            "accepted_order_id": accepted_id,
            "expected_date": None,
            "date_revised_at": None,
            "settled_minor": 0,
        },
        {
            "id": opening_id,
            "revision": 0,
            "direction": "in",
            "amount_minor": 30000,
            "event_date": date(2026, 12, 8),
            "description": "Opening confirmed receivable",
            "source": "Opening ledger",
            "recorded_by": None,
            "accepted_order_id": None,
            "expected_date": None,
            "date_revised_at": None,
            "settled_minor": 0,
        },
    ]
    db = _FakeDb(
        [
            {
                "financial_revision": 1,
                "sector": "apparel",
                "currency": "BDT",
                "opening_cash_minor": 500000,
                "opening_cash_date": date(2026, 11, 1),
                "opening_cash_source": "Bank statement",
                "records_complete_through": None,
                "records_coverage_recorded_by": None,
                "records_coverage_recorded_at": None,
                "max_advance_bps": None,
                "reserve_buffer_minor": None,
            },
            [
                {
                    "id": uuid4(),
                    "revision": 1,
                    "min_reserve_minor": 100000,
                    "effective_date": date(2026, 11, 1),
                    "source": "Board policy",
                }
            ],
            obligation_rows,
            [],  # posting_rows
        ]
    )
    review, candidate = orders._resolve_review(db, business_id, order_id)  # type: ignore[arg-type]
    assert candidate is not None
    by_id = {ob.id: ob for ob in review.obligations}
    assert by_id[ar_id].certainty == "expected"
    assert by_id[ar_id].amount_minor == "150000"
    assert by_id[ap_id].certainty == "confirmed"
    assert by_id[opening_id].certainty == "confirmed"

    payload = candidate.model_dump(mode="json")
    engine_input = evaluations._to_engine_input(payload)
    events_by_id = {ev.id: ev for ev in engine_input.baseline_events}
    assert events_by_id[str(ar_id)].certainty == "expected"
    assert events_by_id[str(ar_id)].amount == 150000
    assert events_by_id[str(ap_id)].certainty == "confirmed"
    assert events_by_id[str(opening_id)].certainty == "confirmed"


def test_snapshot_forecast_is_current_rejects_pre_rollout_accepted_order_receivable():
    ref = date(2026, 11, 27)
    base_payload = {
        "order": {"order_date": "2026-11-27"},
        "forecast_reference_date": "2026-11-27",
        "obligations": [],
    }
    pre_rollout_ar = {
        "id": str(uuid4()),
        "direction": "in",
        "amount_minor": "200000",
        "event_date": "2026-12-10",
        "forecast_date": "2026-12-10",
        "forecast_amount_minor": "150000",
        "forecast_status": "original",
        "source": "Accepted order",
    }
    assert (
        obligation_forecast.snapshot_forecast_is_current(
            base_payload | {"obligations": [pre_rollout_ar]}, ref
        )
        is False
    )
    assert (
        obligation_forecast.snapshot_forecast_is_current(
            base_payload | {"obligations": [pre_rollout_ar | {"certainty": "confirmed"}]}, ref
        )
        is False
    )
    assert (
        obligation_forecast.snapshot_forecast_is_current(
            base_payload | {"obligations": [pre_rollout_ar | {"certainty": "expected"}]}, ref
        )
        is True
    )
    # Accepted-order payables, unscheduled overdue receivables, and zero-forecast-amount
    # receivables were not shifted by the former certainty rule.
    assert (
        obligation_forecast.snapshot_forecast_is_current(
            base_payload | {"obligations": [pre_rollout_ar | {"direction": "out"}]}, ref
        )
        is True
    )
    assert (
        obligation_forecast.snapshot_forecast_is_current(
            base_payload
            | {
                "obligations": [
                    pre_rollout_ar
                    | {
                        "forecast_date": None,
                        "forecast_amount_minor": "0",
                        "forecast_status": "unscheduled",
                    }
                ]
            },
            ref,
        )
        is True
    )
