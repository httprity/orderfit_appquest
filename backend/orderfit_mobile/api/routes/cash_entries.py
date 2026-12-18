from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cash_entries import (
    CashObligationPage,
    CashObligationView,
    CorrectCashObligation,
    ObligationDateRevisionView,
    RecordCashObligation,
    RecordCashPosting,
    RecordObligationDateRevision,
    ReverseCashPosting,
)
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cash_entries import (
    list_cash_obligations,
    record_cash_obligation,
    record_cash_posting,
    search_cash_obligations,
)
from orderfit_mobile.services.obligation_dates import (
    list_obligation_date_revisions,
    record_obligation_date_revision,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["cash entries"])
CommandKey = Annotated[UUID, Header(alias="Idempotency-Key")]


def _require_cash_manager(scope: Business) -> None:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(
            403, "CASH_WRITE_FORBIDDEN", "Only owners and risk officers can manage cash entries."
        )


@router.get("/cash-obligations", response_model=list[CashObligationView])
def get_cash_obligations(scope: Business) -> list[CashObligationView]:
    return list_cash_obligations(scope.db, scope.business_id)


@router.get("/cash-obligations/history", response_model=CashObligationPage)
def get_cash_obligation_history(
    scope: Business, cursor: UUID | None = None
) -> CashObligationPage:
    return search_cash_obligations(scope.db, scope.business_id, cursor)


@router.post("/cash-obligations", response_model=CashObligationView, status_code=201)
def post_cash_obligation(
    body: RecordCashObligation, key: CommandKey, scope: Business
) -> CashObligationView:
    _require_cash_manager(scope)
    return record_cash_obligation(scope.db, scope.business_id, scope.user_id, key, body)


@router.post(
    "/cash-obligations/{obligation_id}/corrections",
    response_model=CashObligationView,
    status_code=201,
)
def post_cash_obligation_correction(
    obligation_id: UUID, body: CorrectCashObligation, key: CommandKey, scope: Business
) -> CashObligationView:
    _require_cash_manager(scope)
    return record_cash_obligation(
        scope.db, scope.business_id, scope.user_id, key, body, original_id=obligation_id
    )


@router.get(
    "/obligations/{obligation_id}/date-revisions",
    response_model=list[ObligationDateRevisionView],
)
def get_obligation_date_revisions(
    obligation_id: UUID, scope: Business,
) -> list[ObligationDateRevisionView]:
    return list_obligation_date_revisions(scope.db, scope.business_id, obligation_id)


@router.post(
    "/obligations/{obligation_id}/date-revisions",
    response_model=ObligationDateRevisionView,
    status_code=201,
)
def post_obligation_date_revision(
    obligation_id: UUID, body: RecordObligationDateRevision, key: CommandKey, scope: Business,
) -> ObligationDateRevisionView:
    _require_cash_manager(scope)
    return record_obligation_date_revision(
        scope.db, scope.business_id, scope.user_id, key, obligation_id, body,
    )


@router.post("/cash-postings", response_model=CashPostingView, status_code=201)
def post_cash_posting(body: RecordCashPosting, key: CommandKey, scope: Business) -> CashPostingView:
    _require_cash_manager(scope)
    return record_cash_posting(scope.db, scope.business_id, scope.user_id, key, body)


@router.post(
    "/cash-postings/{posting_id}/reversals",
    response_model=CashPostingView,
    status_code=201,
)
def post_cash_posting_reversal(
    posting_id: UUID, body: ReverseCashPosting, key: CommandKey, scope: Business
) -> CashPostingView:
    _require_cash_manager(scope)
    return record_cash_posting(
        scope.db, scope.business_id, scope.user_id, key, body, original_id=posting_id
    )
