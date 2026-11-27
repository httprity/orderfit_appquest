from datetime import date, datetime
from uuid import UUID

from orderfit_mobile.contracts.cheques import ChequeView
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.engine.models import Charge, Dishonour, EventInput


def project_cheque_cash(
    cheques: list[ChequeView],
    outstanding: dict,
    cash_postings: list[CashPostingView],
    as_of: date,
    *,
    revised_at: dict[UUID, datetime],
    cancelled_obligation_ids: set[UUID] | None = None,
) -> tuple[list[EventInput], list[Dishonour], set[UUID], dict[UUID, tuple[int, date | None]]]:
    """Carve named cheque receipts out of the shared receivable balance."""
    events: list[EventInput] = []
    dishonours: list[Dishonour] = []
    consumed_postings = set()
    postings = {posting.id: posting for posting in cash_postings}
    remaining_by_obligation = outstanding.copy()
    cancelled = cancelled_obligation_ids or set()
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
        if latest.status == "cleared" or cheque.obligation_id not in remaining_by_obligation:
            continue
        remaining, due = remaining_by_obligation[cheque.obligation_id]
        credited = next((item for item in cheque.history if item.status == "cleared"), None)
        is_cancelled = cheque.obligation_id in cancelled
        if is_cancelled and credited is None:
            continue
        amount = min(int(cheque.amount_minor), remaining)
        if credited is not None:
            amount = min(amount, int(credited.allocated_minor))
        revision = revised_at.get(cheque.obligation_id)
        pending = latest.status != "dishonoured"
        recovery_scheduled = not pending and revision is not None and revision > latest.created_at
        if recovery_scheduled and credited is None:
            continue
        if not recovery_scheduled and not is_cancelled:
            remaining_by_obligation[cheque.obligation_id] = (remaining - amount, due)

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
        elif amount and (not pending or due is not None):
            # A removed event carries no cash at this technical anchor date.
            event_date = (
                due if pending and due is not None
                else max(as_of, min(due or latest.effective_date, latest.effective_date))
            )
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

    return events, dishonours, consumed_postings, remaining_by_obligation
