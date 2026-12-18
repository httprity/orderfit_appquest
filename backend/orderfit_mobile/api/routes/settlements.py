from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from orderfit_mobile.api.deps import Business
from orderfit_mobile.api.search import SearchQuery
from orderfit_mobile.contracts.settlements import (
    CashPostingPage,
    CashPostingView,
    CorrectSettlement,
    ObligationSummaryPage,
    ObligationSummaryView,
    RecordSettlement,
    RecordUnallocatedCash,
    SettlementReceiptView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.settlements import (
    correct_settlement,
    list_cash_postings,
    list_obligations,
    record_settlement,
    record_unallocated_cash,
    search_cash_postings,
    search_obligations,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["settlements"])

CommandKey = Annotated[UUID, Header(alias="Idempotency-Key")]


def _require_cash_manager(scope: Business) -> None:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(
            403,
            "SETTLEMENT_WRITE_FORBIDDEN",
            "Only owners and risk officers can record or correct settlements.",
        )


@router.get("/obligations", response_model=list[ObligationSummaryView])
def get_obligations(scope: Business) -> list[ObligationSummaryView]:
    return list_obligations(scope.db, scope.business_id)


@router.get("/obligations/search", response_model=ObligationSummaryPage)
def find_obligations(
    scope: Business,
    cursor: UUID | None = None,
    order_id: UUID | None = None,
) -> ObligationSummaryPage:
    return search_obligations(scope.db, scope.business_id, cursor, order_id)


@router.get("/cash-postings", response_model=list[CashPostingView])
def get_cash_postings(scope: Business) -> list[CashPostingView]:
    return list_cash_postings(scope.db, scope.business_id)


@router.get("/cash-postings/search", response_model=CashPostingPage)
def find_cash_postings(
    scope: Business, cursor: UUID | None = None, q: SearchQuery = None
) -> CashPostingPage:
    return search_cash_postings(scope.db, scope.business_id, cursor, q)


@router.post(
    "/obligations/{obligation_id}/settlements",
    response_model=SettlementReceiptView,
    status_code=201,
)
def post_settlement(
    obligation_id: UUID,
    body: RecordSettlement,
    key: CommandKey,
    scope: Business,
) -> SettlementReceiptView:
    _require_cash_manager(scope)
    return record_settlement(
        scope.db, scope.business_id, scope.user_id, key, obligation_id, body
    )


@router.post(
    "/cash-postings/unallocated",
    response_model=CashPostingView,
    status_code=201,
)
def post_unallocated_cash(
    body: RecordUnallocatedCash,
    key: CommandKey,
    scope: Business,
) -> CashPostingView:
    _require_cash_manager(scope)
    return record_unallocated_cash(scope.db, scope.business_id, scope.user_id, key, body)


@router.post(
    "/settlements/{settlement_id}/corrections",
    response_model=SettlementReceiptView,
    status_code=201,
)
def post_settlement_correction(
    settlement_id: UUID,
    body: CorrectSettlement,
    key: CommandKey,
    scope: Business,
) -> SettlementReceiptView:
    _require_cash_manager(scope)
    return correct_settlement(
        scope.db, scope.business_id, scope.user_id, key, settlement_id, body
    )
