"""engine-0.8.0: baseline-only forecast (Home and Cash screens). Figures worked out by hand."""

from datetime import timedelta

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import (
    BusinessLedger,
    ForecastInput,
    analyse,
    forecast_baseline,
    with_business_baseline,
)

from .test_business_baseline import order_input
from .test_ledger import AS_OF, BAL, obl, settle, txn

DAY = timedelta(days=1)


def ledger(coverage="2100-12-31", **parts):
    raw = {
        "currency": "BDT",
        "as_of": AS_OF,
        "opening": {"amount_minor": 100_000, "balance_date": BAL},
        "transactions": [],
        "obligations": [],
        "settlements": [],
        "orders": [],
    }
    if coverage is not None:
        raw["baseline_coverage"] = {"complete_through": coverage}
    raw.update(parts)
    return BusinessLedger.model_validate(raw)


def forecast(book, reserve=20_000, **more):
    return forecast_baseline(ForecastInput(ledger=book, reserve_minor=reserve, **more))


def thirty_day_book(**kw):
    return ledger(
        transactions=[txn("t1", BAL - DAY, 30_000), txn("t2", AS_OF + 2 * DAY, 5_000, "out",
                                                        "other")],
        obligations=[
            obl("inv1", 80_000, AS_OF + 10 * DAY),
            obl("payroll", 90_000, AS_OF + 10 * DAY, "out", "payroll", "confirmed"),
            obl("rent", 25_000, AS_OF + 20 * DAY, "out", "rent", "confirmed"),
            obl("late", 40_000, AS_OF + 45 * DAY),  # after the 30-day window
        ],
        settlements=[settle("s1", "t1", "inv1", 30_000)],
        **kw,
    )


def test_thirty_day_overview():
    f = forecast(thirty_day_book())
    assert f.status == "calculated" and len(f.scenarios[0].days) == 30
    assert f.horizon_end == AS_OF + 29 * DAY
    assert (f.cash_on_hand_minor, f.available_above_reserve_minor) == (100_000, 80_000)
    days = {d.date: d for d in f.scenarios[0].days}
    assert days[AS_OF + 2 * DAY].closing_minor == 95_000
    # Day 10: payroll 90,000 out before the 50,000 still owed on inv1 comes in.
    day10 = days[AS_OF + 10 * DAY]
    assert (day10.trough_minor, day10.closing_minor) == (5_000, 55_000)
    assert (day10.inflow_minor, day10.outflow_minor) == (50_000, 90_000)
    assert days[AS_OF + 20 * DAY].closing_minor == 30_000
    assert (f.lowest_cash_minor, f.lowest_cash_date) == (5_000, AS_OF + 10 * DAY)
    assert (f.days_below_reserve, f.first_reserve_breach) == (1, AS_OF + 10 * DAY)
    assert f.scenarios[0].max_gap_below_reserve_minor == 15_000
    assert f.outlook == "reserve_breach_projected"
    assert f.claim_status == "final"
    assert [m.event_id for m in f.upcoming_movements] == [
        "txn:t2", "obl:inv1", "obl:payroll", "obl:rent"]
    assert f.outstanding_receivables_minor == 50_000 + 40_000
    assert f.outstanding_payables_minor == 115_000


def test_daily_balances_reconcile_with_the_movements():
    f = forecast(thirty_day_book())
    previous = f.cash_on_hand_minor
    for day in f.scenarios[0].days:
        assert day.opening_minor == previous
        assert day.trough_minor == day.opening_minor - day.outflow_minor
        assert day.closing_minor == day.trough_minor + day.inflow_minor
        previous = day.closing_minor
    net = sum(m.amount_minor if m.direction == "in" else -m.amount_minor
              for m in f.upcoming_movements)
    assert f.scenarios[0].closing_minor == f.cash_on_hand_minor + net


def test_forecast_matches_the_order_evaluators_baseline_day_by_day():
    book = thirty_day_book()
    f = forecast(book)
    comp = with_business_baseline(order_input(), book)
    result = analyse(comp.engine_input)
    cand = next(c for c in result.catalogue if c.strategy.id == "accept_as_is")
    evaluator = {p.date: (p.baseline_trough, p.baseline_close) for p in cand.series["base"]}
    for day in f.scenarios[0].days:
        assert evaluator[day.date] == (day.trough_minor, day.closing_minor)


def test_same_day_payment_and_receipt_use_the_intraday_trough():
    book = ledger(obligations=[
        obl("in", 500_000, AS_OF + DAY, certainty="confirmed"),
        obl("out", 150_000, AS_OF + DAY, "out", "ap_payment", "confirmed"),
    ])
    f = forecast(book, reserve=0)
    day = f.scenarios[0].days[1]
    assert (day.trough_minor, day.closing_minor) == (-50_000, 450_000)
    assert f.first_reserve_breach == AS_OF + DAY and f.lowest_cash_minor == -50_000


def test_incomplete_records_never_claim_a_healthy_month():
    book = ledger(coverage=None, obligations=[obl("inv", 10_000, AS_OF + 3 * DAY)])
    f = forecast(book)
    assert f.first_reserve_breach is None
    assert f.claim_status == "withheld"
    assert f.outlook == "no_breach_in_recorded_data"
    assert f.coverage["status"] == "unverified"
    assert "E-COVERAGE-UNVERIFIED" in f.reason_codes
    short = ledger(coverage=(AS_OF + 10 * DAY).isoformat())
    f = forecast(short)
    assert f.claim_status == "withheld" and f.coverage["status"] == "incomplete"
    empty = forecast(ledger(coverage=None))
    assert empty.coverage["status"] == "missing" and empty.outlook == "no_breach_in_recorded_data"


def test_acknowledged_gap_and_warnings_qualify_the_claim():
    raw = ledger(coverage=None).model_dump(mode="python")
    raw["baseline_coverage"] = {"gap_acknowledged_through": AS_OF + 40 * DAY}
    f = forecast(BusinessLedger.model_validate(raw))
    assert f.claim_status == "qualified" and f.outlook == "no_breach_projected"
    assert "COVERAGE_GAP_ACKNOWLEDGED" in f.conditions
    overdue = ledger(obligations=[obl("old", 9_000, BAL - 9 * DAY)])
    f = forecast(overdue)
    assert f.claim_status == "qualified"
    assert "OVERDUE_RECEIPT_UNDATED" in f.conditions
    assert f.excluded_overdue_receivables_minor == 9_000


def test_below_reserve_today():
    f = forecast(ledger(), reserve=150_000)
    assert f.outlook == "below_reserve_now"
    assert f.available_above_reserve_minor == -50_000
    assert f.days_below_reserve == 30


def test_buffer_and_stress_views_use_the_evaluator_rules():
    book = ledger(obligations=[obl("ar", 50_000, AS_OF + 5 * DAY),
                               obl("pay", 60_000, AS_OF + 7 * DAY, "out", "payroll",
                                   "confirmed")])
    f = forecast(book, reserve=10_000, policy={"reserve_buffer_minor": 5_000},
                 scenarios={"downside": {"ar_delay_days": 10}})
    assert f.available_above_buffer_minor == 100_000 - 10_000 - 5_000
    downside = f.scenarios[1]
    assert downside.label == "Downside"
    # The expected receipt moves from day 5 to day 15; payroll on day 7 takes cash to 40,000.
    assert downside.lowest_cash_minor == 40_000 and downside.lowest_cash_date == AS_OF + 7 * DAY
    assert f.scenarios[0].lowest_cash_minor == 90_000


def test_conflicting_ledger_is_not_forecast():
    f = forecast(ledger(transactions=[txn("t", BAL, 1), txn("t", BAL, 1)]))
    assert f.status == "blocked_data_conflict" and f.outlook == "not_calculated"
    assert f.scenarios == [] and "E-DUPLICATE-TRANSACTION" in f.reason_codes


def test_baseline_dishonour_and_unknown_targets():
    book = ledger(obligations=[obl("inv", 30_000, AS_OF + 2 * DAY)])
    dishonour = {"id": "d", "mode": "not_cleared", "target_scope": "baseline",
                 "target_event_id": "obl:inv", "remainder": "irrecoverable"}
    f = forecast(book, known_dishonours=[dishonour])
    assert f.scenarios[0].closing_minor == 100_000
    wrong = dict(dishonour, target_event_id="obl:nope")
    f = forecast(book, known_dishonours=[wrong])
    assert f.status == "blocked_data_conflict" and "E-UNKNOWN-TARGET" in f.reason_codes
    with pytest.raises(ValidationError, match="baseline"):
        ForecastInput(ledger=book, reserve_minor=0, known_dishonours=[
            dict(dishonour, target_scope="order", target_event_id="order_deposit")])


def test_forecast_identity_changes_with_any_financial_input():
    book = thirty_day_book()
    first, again = forecast(book), forecast(book)
    assert first.input_hash == again.input_hash and first == again
    assert forecast(book, reserve=20_001).input_hash != first.input_hash
    changed = thirty_day_book(revision="r2")
    assert forecast(changed).input_hash != first.input_hash
