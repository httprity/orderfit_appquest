from datetime import date

from orderfit_mobile.contracts.cheques import ChequeView
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.engine.models import Charge, Dishonour, EventInput


def project_cheque_cash(
    cheques: list[ChequeView],
    outstanding: dict,
    cash_postings: list[CashPostingView],
    as_of: date,
) -> tuple[list[EventInput], list[Dishonour], set]:
    """Carve named cheque receipts out of the shared receivable balance."""
    events: list[EventInput] = []
    dishonours: list[Dishonour] = []
    consumed_postings = set()
    postings = {posting.id: posting for posting in cash_postings}
    # Assign available principal to live forecasts first, then unscheduled returns.
    ordered = sorted(
        cheques,
        key=lambda c: (
            c.status == "dishonoured",
            c.history[0].created_at,
            c.id,
        ),
    )
    for cheque in ordered:
        latest = cheque.history[-1]
        if latest.status == "cleared" or cheque.obligation_id not in outstanding:
            continue
        remaining, due = outstanding[cheque.obligation_id]
        credited = next((item for item in cheque.history if item.status == "cleared"), None)
        amount = min(int(cheque.amount_minor), remaining)
        if credited is not None:
            amount = min(amount, int(credited.allocated_minor))
        outstanding[cheque.obligation_id] = (remaining - amount, due)

        target = f"cheque:{cheque.id}"
        fee = postings.get(latest.fee_posting_id)
        charges = []
        if fee is not None:
            charges.append(
                Charge(
                    date=fee.effective_date,
                    amount=int(fee.amount_minor),
                    certainty="confirmed",
                    charge_ref=str(fee.id),
                )
            )

        if credited is not None:
            debit = postings.get(latest.cash_posting_id)
            if debit is None:
                continue
            credit = postings.get(credited.cash_posting_id)
            dishonours.append(
                Dishonour(
                    id=str(cheque.id),
                    mode="reversed",
                    target_scope="baseline" if credit is not None else None,
                    target_event_id=f"cp:{credit.id}" if credit is not None else None,
                    reversed_amount=int(debit.amount_minor) if credit is None else None,
                    reversal_date=debit.effective_date,
                    remainder="outstanding",
                    recoveries=[],
                    charges=charges,
                )
            )
            consumed_postings.add(debit.id)
        elif amount:
            pending = latest.status != "dishonoured"
            # A pre-clear return may occur before the original expected collection.
            # A removed event carries no cash at this technical anchor date.
            event_date = due if pending else max(as_of, min(due, latest.effective_date))
            events.append(
                EventInput(
                    id=target,
                    date=event_date,
                    amount=amount,
                    direction="in",
                    kind="ar_collection",
                    certainty="expected",
                )
            )
            if pending:
                continue
            dishonours.append(
                Dishonour(
                    id=str(cheque.id),
                    mode="not_cleared",
                    target_scope="baseline",
                    target_event_id=target,
                    remainder="outstanding",
                    recoveries=[],
                    charges=charges,
                )
            )
        else:
            continue

        if fee is not None:
            consumed_postings.add(fee.id)

    return events, dishonours, consumed_postings
