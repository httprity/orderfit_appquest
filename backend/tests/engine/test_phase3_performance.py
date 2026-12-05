"""engine-0.8.0 performance on realistic and large business datasets.

The limits are generous ceilings for a slow CI machine; the measured times are reported in
ENGINE-0.8.0-HANDOFF.md (run with ``-s`` to print them)."""

import time
from datetime import timedelta

from orderfit_mobile.engine import (
    BusinessLedger,
    ForecastInput,
    PlanAlternatives,
    SupplierOption,
    analyse,
    forecast_baseline,
    recommend_plans,
    reconcile,
    with_business_baseline,
)
from orderfit_mobile.engine.models import Extension

from .test_business_baseline import order_input
from .test_ledger import AS_OF, BAL

DAY = timedelta(days=1)


def big_ledger(obligations=1500, history=6000, future_transactions=300, orders=200):
    txns, obls, sets = [], [], []
    for i in range(history):
        txns.append({"id": f"h{i}", "posted_date": BAL - (i % 300) * DAY,
                     "amount_minor": 10_000 + i, "direction": "in" if i % 3 else "out",
                     "kind": "customer_receipt" if i % 3 else "supplier_payment"})
    for i in range(future_transactions):
        txns.append({"id": f"f{i}", "posted_date": AS_OF + (i % 30) * DAY,
                     "amount_minor": 5_000 + i, "direction": "out", "kind": "other"})
    for i in range(obligations):
        direction = "in" if i % 2 else "out"
        obls.append({
            "id": f"o{i}", "direction": direction,
            "kind": "ar_collection" if direction == "in" else "ap_payment",
            "amount_minor": 50_000 + 7 * i, "due_date": AS_OF + (i % 360) * DAY,
            "certainty": "expected" if direction == "in" else "confirmed",
            "order_id": f"ord{i % orders}",
        })
        # Settle part of every third obligation with a historical transaction of the same
        # direction (history ids 3k+1 are receipts, 3k are payments).
        if i % 3 == 0:
            h = 3 * (i % (history // 3)) + (1 if direction == "in" else 0)
            sets.append({"id": f"s{i}", "transaction_id": f"h{h}", "obligation_id": f"o{i}",
                         "amount_minor": 1_000})
    return BusinessLedger.model_validate({
        "currency": "BDT", "as_of": AS_OF,
        "opening": {"amount_minor": 50_000_000, "balance_date": BAL},
        "transactions": txns, "obligations": obls, "settlements": sets,
        "orders": [{"id": f"ord{i}", "status": "confirmed"} for i in range(orders)],
        "baseline_coverage": {"complete_through": "2100-12-31"},
    })


def timed(fn):
    start = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - start


def test_large_ledger_reconcile_and_forecasts():
    book = big_ledger()
    rec, t_rec = timed(lambda: reconcile(book))
    assert not rec.blocked and len(rec.baseline_events) == 1500 + 300
    f30, t30 = timed(lambda: forecast_baseline(ForecastInput(ledger=book, reserve_minor=0)))
    f366, t366 = timed(lambda: forecast_baseline(
        ForecastInput(ledger=book, reserve_minor=0, days=366,
                      scenarios={"downside": {"ar_delay_days": 15},
                                 "severe": {"ar_delay_days": 30}})))
    assert f30.status == f366.status == "calculated"
    print(f"\nreconcile 6300 txns/1500 obligations: {t_rec:.3f}s; 30-day forecast {t30:.3f}s; "
          f"366-day 3-scenario forecast {t366:.3f}s")
    assert t_rec < 10 and t30 < 10 and t366 < 15


def test_large_business_order_evaluation():
    book = big_ledger(obligations=1500, history=6000, future_transactions=300)
    comp, t_comp = timed(lambda: with_business_baseline(order_input(order_id="new"), book))
    result, t_an = timed(lambda: analyse(comp.engine_input))
    assert result.decision in ("accept_as_is", "accept_with_changes", "decline_or_renegotiate")
    print(f"\ncompose {t_comp:.3f}s; analyse with 1800 baseline events {t_an:.3f}s")
    assert t_comp < 10 and t_an < 60


def test_realistic_combined_plan_discovery():
    book = big_ledger(obligations=200, history=400, future_transactions=40, orders=20)
    raw = order_input(
        order_id="new", revenue=900_000,
        plan={"advance": {"amount_minor": 0}, "remaining": {"date": AS_OF + 40 * DAY}},
    ).model_dump(mode="python")
    raw["strategy_space"]["deposit_pcts"] = [0, 30]
    raw["owner"]["target_scenario"] = "downside"
    raw["scenarios"] = {"downside": {"order_receipt_delay_days": 15, "ar_delay_days": 5},
                        "severe": {"order_receipt_delay_days": 45, "cost_overrun_bps": 300}}
    from orderfit_mobile.engine.models import EngineInput

    engine_input = with_business_baseline(EngineInput.model_validate(raw), book).engine_input
    alts = PlanAlternatives(
        advance_dates=[AS_OF + DAY, AS_OF + 5 * DAY],
        supplier_options=[
            SupplierOption(id="ext15", extension=Extension(days=15, surcharge_bps=100)),
            SupplierOption(id="ext30", extension=Extension(days=30, surcharge_bps=250),
                           agreed=True),
        ],
    )
    d, t = timed(lambda: recommend_plans(engine_input, alts))
    assert d.combinations_evaluated == 3 * 3
    print(f"\nrecommend_plans 9 combinations on a 240-event business: {t:.3f}s, "
          f"status {d.status}")
    assert t < 120
