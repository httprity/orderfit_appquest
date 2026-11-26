from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cash_entries import (
    CashObligationView,
    CorrectCashObligation,
    RecordCashObligation,
    RecordCashPosting,
    ReverseCashPosting,
)
from orderfit_mobile.contracts.settlements import CashPostingView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cash_entries import (
    list_cash_obligations,
    record_cash_obligation,
    record_cash_posting,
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
