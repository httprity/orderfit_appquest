from uuid import UUID

from fastapi import APIRouter

from orderfit_mobile.api.deps import Business
from orderfit_mobile.api.routes.settlements import CommandKey, _require_cash_manager
from orderfit_mobile.contracts.cheques import (
    ChequeView,
    ReconcileCheque,
    RecordCheque,
    TransitionCheque,
)
from orderfit_mobile.contracts.settlements import RecordSettlement, ReplacementPaymentView
from orderfit_mobile.services.cheques import (
    list_cheques,
    reconcile_cheque,
    record_cheque,
    record_replacement_payment,
    transition_cheque,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["cheques"])


@router.get("/cheques", response_model=list[ChequeView])
def get_cheques(scope: Business) -> list[ChequeView]:
    return list_cheques(scope.db, scope.business_id)


@router.post("/obligations/{obligation_id}/cheques", response_model=ChequeView, status_code=201)
def post_cheque(
    obligation_id: UUID, body: RecordCheque, key: CommandKey, scope: Business
) -> ChequeView:
    _require_cash_manager(scope)
    return record_cheque(scope.db, scope.business_id, scope.user_id, key, obligation_id, body)


@router.post("/cheques/{cheque_id}/transitions", response_model=ChequeView, status_code=201)
def post_transition(
    cheque_id: UUID, body: TransitionCheque, key: CommandKey, scope: Business
) -> ChequeView:
    _require_cash_manager(scope)
    return transition_cheque(scope.db, scope.business_id, scope.user_id, key, cheque_id, body)


@router.post(
    "/cheques/{cheque_id}/replacement-payments",
    response_model=ReplacementPaymentView,
    status_code=201,
)
def post_replacement_payment(
    cheque_id: UUID, body: RecordSettlement, key: CommandKey, scope: Business,
) -> ReplacementPaymentView:
    _require_cash_manager(scope)
    return record_replacement_payment(
        scope.db, scope.business_id, scope.user_id, key, cheque_id, body
    )


@router.post("/cheques/{cheque_id}/reconcile", response_model=ChequeView, status_code=201)
def post_reconcile_cheque(
    cheque_id: UUID, body: ReconcileCheque, key: CommandKey, scope: Business
) -> ChequeView:
    _require_cash_manager(scope)
    return reconcile_cheque(scope.db, scope.business_id, scope.user_id, key, cheque_id, body)
