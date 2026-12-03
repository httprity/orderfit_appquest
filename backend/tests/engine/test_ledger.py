"""engine-0.8.0: opening cash, posted transactions and settlement. Every expected figure is
worked out by hand from the ledger in the test."""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from orderfit_mobile.engine import BusinessLedger, reconcile

BAL = date(2026, 11, 30)  # opening balance: closing balance of this day
AS_OF = date(2026, 12, 1)
DAY = timedelta(days=1)


def ledger(**parts):
    raw = {
        "currency": "BDT",
        "as_of": AS_OF,
        "opening": {"amount_minor": 1_000_000, "balance_date": BAL},
        "transactions": [],
        "obligations": [],
        "settlements": [],
        "orders": [],
    }
    raw.update(parts)
    return BusinessLedger.model_validate(raw)


def txn(id, posted, amount, direction="in", kind="customer_receipt", **more):
    return {"id": id, "posted_date": posted, "amount_minor": amount, "direction": direction,
            "kind": kind, **more}


def obl(id, amount, due, direction="in", kind="ar_collection", certainty="expected", **more):
    return {"id": id, "direction": direction, "kind": kind, "amount_minor": amount,
            "due_date": due, "certainty": certainty, **more}


def settle(id, t, o, amount):
    return {"id": id, "transaction_id": t, "obligation_id": o, "amount_minor": amount}


def position(rec, oid):
    return next(p for p in rec.obligations if p.obligation_id == oid)


def events(rec):
    return [(e.id, e.date, e.amount, e.direction) for e in rec.baseline_events]


def codes(rec):
    return [i.code for i in rec.issues]


# ---------- opening cash and posted transactions ----------


def test_partial_settlement_in_opening_cash_is_not_a_future_inflow():
    """The brief's example: owed 500,000; 150,000 received and already in opening cash."""
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL - 3 * DAY, 150_000)],
        obligations=[obl("inv1", 500_000, AS_OF + 10 * DAY)],
        settlements=[settle("s1", "t1", "inv1", 150_000)],
    ))
    assert rec.cash_on_hand_minor == 1_000_000  # the 150,000 is inside the opening balance
    assert events(rec) == [("obl:inv1", AS_OF + 10 * DAY, 350_000, "in")]
    p = position(rec, "inv1")
    assert (p.settled_minor, p.outstanding_minor, p.status) == (150_000, 350_000, "partly_settled")
    assert rec.outstanding_receivables_minor == 350_000
    assert rec.transactions[0].placement == "opening_balance"


def test_transaction_after_balance_date_is_brought_forward_once():
    rec = reconcile(ledger(
        as_of=BAL + 3 * DAY,
        transactions=[txn("t1", BAL + DAY, 40_000), txn("t2", BAL + 2 * DAY, 15_000, "out",
                                                         "rent")],
    ))
    assert rec.brought_forward_minor == 25_000
    assert rec.cash_on_hand_minor == 1_025_000
    assert events(rec) == []


def test_transaction_posted_on_or_after_as_of_is_a_confirmed_event():
    rec = reconcile(ledger(
        transactions=[txn("t1", AS_OF, 150_000), txn("t2", AS_OF + 2 * DAY, 9_000, "out",
                                                     "payroll")],
        obligations=[obl("inv1", 500_000, AS_OF + 10 * DAY)],
        settlements=[settle("s1", "t1", "inv1", 150_000)],
    ))
    assert rec.cash_on_hand_minor == 1_000_000
    assert events(rec) == [
        ("txn:t1", AS_OF, 150_000, "in"),
        ("txn:t2", AS_OF + 2 * DAY, 9_000, "out"),
        ("obl:inv1", AS_OF + 10 * DAY, 350_000, "in"),
    ]
    first = rec.baseline_events[0]
    assert (first.origin, first.source_id, first.certainty) == ("actual_transaction", "t1",
                                                                "confirmed")
    obligation_event = rec.baseline_events[2]
    assert (obligation_event.origin, obligation_event.source_id) == ("expected_receipt", "inv1")


def test_forecast_must_start_after_the_balance_date():
    with pytest.raises(ValidationError, match="after the opening balance date"):
        ledger(as_of=BAL)


# ---------- settlement ----------


def test_full_settlement_removes_the_obligation_from_the_forecast():
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL - DAY, 500_000)],
        obligations=[obl("inv1", 500_000, AS_OF + 5 * DAY)],
        settlements=[settle("s1", "t1", "inv1", 500_000)],
    ))
    p = position(rec, "inv1")
    assert (p.status, p.forecast, p.outstanding_minor, p.event_id) == ("settled", "settled", 0,
                                                                      None)
    assert events(rec) == []


def test_multiple_payments_against_one_obligation():
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL - 9 * DAY, 100_000), txn("t2", BAL - DAY, 120_000),
                      txn("t3", AS_OF + DAY, 80_000)],
        obligations=[obl("inv1", 500_000, AS_OF + 20 * DAY)],
        settlements=[settle("s1", "t1", "inv1", 100_000), settle("s2", "t2", "inv1", 120_000),
                     settle("s3", "t3", "inv1", 80_000)],
    ))
    p = position(rec, "inv1")
    assert (p.settled_minor, p.outstanding_minor) == (300_000, 200_000)
    assert p.settlement_ids == ["s1", "s2", "s3"]
    assert events(rec) == [("txn:t3", AS_OF + DAY, 80_000, "in"),
                           ("obl:inv1", AS_OF + 20 * DAY, 200_000, "in")]


def test_one_payment_across_explicitly_linked_obligations():
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL - DAY, 70_000)],
        obligations=[obl("a", 50_000, AS_OF + DAY), obl("b", 60_000, AS_OF + 2 * DAY)],
        settlements=[settle("s1", "t1", "a", 50_000), settle("s2", "t1", "b", 20_000)],
    ))
    assert position(rec, "a").status == "settled"
    assert position(rec, "b").outstanding_minor == 40_000
    assert rec.transactions[0].unapplied_minor == 0


def test_overpayment_is_reported_not_discarded_or_moved():
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL - DAY, 130_000)],
        obligations=[obl("a", 100_000, AS_OF + DAY), obl("b", 60_000, AS_OF + 2 * DAY)],
        settlements=[settle("s1", "t1", "a", 130_000)],
    ))
    a, b = position(rec, "a"), position(rec, "b")
    assert (a.status, a.overpaid_minor, a.outstanding_minor) == ("overpaid", 30_000, 0)
    assert b.outstanding_minor == 60_000  # the excess is not applied to b
    assert rec.overpaid_minor == 30_000
    assert "W-OVERPAYMENT" in codes(rec) and not rec.blocked
    assert rec.cash_on_hand_minor == 1_000_000  # the cash itself is real and counted once


def test_unapplied_part_of_a_payment_stays_unapplied():
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL - DAY, 90_000)],
        obligations=[obl("a", 50_000, AS_OF + DAY)],
        settlements=[settle("s1", "t1", "a", 50_000)],
    ))
    assert rec.transactions[0].unapplied_minor == 40_000
    assert rec.unapplied_receipts_minor == 40_000


@pytest.mark.parametrize(
    ("parts", "code"),
    [
        ({"transactions": [txn("t1", BAL, 1), txn("t1", BAL, 2)]}, "E-DUPLICATE-TRANSACTION"),
        ({"obligations": [obl("a", 1, AS_OF), obl("a", 2, AS_OF)]}, "E-DUPLICATE-OBLIGATION"),
        ({"transactions": [txn("t1", BAL, 10)], "obligations": [obl("a", 10, AS_OF)],
          "settlements": [settle("s1", "t1", "a", 5), settle("s1", "t1", "a", 5)]},
         "E-DUPLICATE-SETTLEMENT"),
        ({"transactions": [txn("t1", BAL, 10)], "obligations": [obl("a", 10, AS_OF)],
          "settlements": [settle("s1", "t1", "a", 5), settle("s2", "t1", "a", 5)]},
         "E-DUPLICATE-SETTLEMENT"),
        ({"transactions": [txn("t1", BAL, 10)], "obligations": [obl("a", 10, AS_OF)],
          "settlements": [settle("s1", "t9", "a", 5)]}, "E-UNKNOWN-LINK"),
        ({"transactions": [txn("t1", BAL, 10, "out", "supplier_payment")],
          "obligations": [obl("a", 10, AS_OF)],
          "settlements": [settle("s1", "t1", "a", 5)]}, "E-CONFLICTING-LINK"),
        ({"transactions": [txn("t1", BAL, 10)],
          "obligations": [obl("a", 10, AS_OF), obl("b", 10, AS_OF)],
          "settlements": [settle("s1", "t1", "a", 8), settle("s2", "t1", "b", 8)]},
         "E-OVERALLOCATED-TRANSACTION"),
        ({"transactions": [txn("t1", BAL, 10, order_id="o1")],
          "obligations": [obl("a", 10, AS_OF, order_id="o2")],
          "orders": [{"id": "o1", "status": "confirmed"}, {"id": "o2", "status": "confirmed"}],
          "settlements": [settle("s1", "t1", "a", 5)]}, "E-CONFLICTING-LINK"),
        ({"obligations": [obl("a", 10, AS_OF, order_id="zz")]}, "E-UNKNOWN-ORDER"),
    ],
)
def test_conflicting_identity_and_linkage_blocks(parts, code):
    rec = reconcile(ledger(**parts))
    assert rec.blocked
    assert code in codes(rec)


def test_amounts_and_names_never_create_a_link():
    """Same amount, same date, same invoice text: without a settlement nothing is settled."""
    rec = reconcile(ledger(
        transactions=[txn("t1", BAL, 500_000)],
        obligations=[obl("inv1", 500_000, BAL, invoice_ref="INV-1")],
    ))
    p = position(rec, "inv1")
    assert p.settled_minor == 0 and p.forecast == "excluded_overdue_receipt"


# ---------- reversals (returned cheques) ----------


def test_reversed_payment_undoes_its_settlement():
    rec = reconcile(ledger(
        transactions=[
            txn("t1", BAL - 5 * DAY, 200_000),  # in opening cash
            txn("r1", AS_OF + 2 * DAY, 200_000, "out", "cheque_return",
                reverses_transaction_id="t1"),
        ],
        obligations=[obl("inv1", 200_000, AS_OF + 10 * DAY)],
        settlements=[settle("s1", "t1", "inv1", 200_000)],
    ))
    p = position(rec, "inv1")
    assert (p.settled_minor, p.reversed_minor, p.outstanding_minor) == (0, 200_000, 200_000)
    assert events(rec) == [("txn:r1", AS_OF + 2 * DAY, 200_000, "out"),
                           ("obl:inv1", AS_OF + 10 * DAY, 200_000, "in")]


@pytest.mark.parametrize(
    ("reversal", "code"),
    [
        (txn("r1", AS_OF, 5, "out", "cheque_return", reverses_transaction_id="t1"),
         "E-PARTIAL-REVERSAL"),
        (txn("r1", AS_OF, 10, "in", "other", reverses_transaction_id="t1"), "E-CONFLICTING-LINK"),
        (txn("r1", AS_OF, 10, "out", "cheque_return", reverses_transaction_id="t9"),
         "E-UNKNOWN-LINK"),
    ],
)
def test_invalid_reversals_block(reversal, code):
    rec = reconcile(ledger(transactions=[txn("t1", BAL, 10), reversal]))
    assert code in codes(rec) and rec.blocked


def test_a_payment_is_reversed_at_most_once():
    rec = reconcile(ledger(transactions=[
        txn("t1", BAL, 10),
        txn("r1", AS_OF, 10, "out", "cheque_return", reverses_transaction_id="t1"),
        txn("r2", AS_OF, 10, "out", "cheque_return", reverses_transaction_id="t1"),
    ]))
    assert "E-DUPLICATE-REVERSAL" in codes(rec)


def test_reversal_of_a_future_event_links_both_events():
    rec = reconcile(ledger(transactions=[
        txn("t1", AS_OF + DAY, 10),
        txn("r1", AS_OF + 3 * DAY, 10, "out", "cheque_return", reverses_transaction_id="t1"),
    ]))
    reversal = next(e for e in rec.baseline_events if e.id == "txn:r1")
    assert reversal.reverses_event_id == "txn:t1"


# ---------- overdue, cancelled, written off and draft ----------


def test_overdue_obligations_are_never_given_an_invented_date():
    rec = reconcile(ledger(obligations=[
        obl("late_in", 30_000, BAL - 5 * DAY),
        obl("late_out", 20_000, BAL - 5 * DAY, "out", "ap_payment", "confirmed"),
        obl("late_in_dated", 10_000, BAL - 5 * DAY, expected_date=AS_OF + 4 * DAY),
    ]))
    assert position(rec, "late_in").forecast == "excluded_overdue_receipt"
    assert position(rec, "late_out").forecast == "included_overdue_due_now"
    assert events(rec) == [("obl:late_out", AS_OF, 20_000, "out"),
                           ("obl:late_in_dated", AS_OF + 4 * DAY, 10_000, "in")]
    assert rec.excluded_overdue_receivables_minor == 30_000
    assert rec.outstanding_receivables_minor == 40_000
    assert rec.overdue_receivables_minor == 30_000 and rec.overdue_payables_minor == 20_000
    assert {"W-OVERDUE-RECEIPT-UNDATED", "W-OVERDUE-PAYMENT-DUE-NOW"} <= set(codes(rec))


def test_cancelled_written_off_and_draft_obligations_are_excluded():
    rec = reconcile(ledger(
        orders=[{"id": "draft1", "status": "draft"}, {"id": "o1", "status": "confirmed"}],
        obligations=[
            obl("c", 10, AS_OF + DAY, status="cancelled"),
            obl("w", 10, AS_OF + DAY, status="written_off"),
            obl("d", 10, AS_OF + DAY, order_id="draft1"),
            obl("k", 10, AS_OF + DAY, order_id="o1"),
        ],
    ))
    forecast = {p.obligation_id: p.forecast for p in rec.obligations}
    assert forecast == {"c": "excluded_cancelled", "w": "excluded_written_off",
                        "d": "excluded_draft_order", "k": "included"}
    assert events(rec) == [("obl:k", AS_OF + DAY, 10, "in")]
    assert rec.baseline_events[0].origin == "order_commitment"
    assert rec.outstanding_receivables_minor == 10


def test_financing_repayment_origin():
    rec = reconcile(ledger(obligations=[
        obl("loan1", 50_000, AS_OF + 3 * DAY, "out", "loan_repayment", "confirmed")
    ]))
    assert rec.baseline_events[0].origin == "financing_repayment"


def test_reconciliation_is_deterministic_and_hash_tracks_every_change():
    parts = {
        "transactions": [txn("t1", BAL, 10)],
        "obligations": [obl("a", 10, AS_OF + DAY)],
        "settlements": [settle("s1", "t1", "a", 4)],
    }
    first, second = reconcile(ledger(**parts)), reconcile(ledger(**parts))
    assert first == second
    changed = dict(parts, settlements=[settle("s1", "t1", "a", 5)])
    assert reconcile(ledger(**changed)).ledger_hash != first.ledger_hash
