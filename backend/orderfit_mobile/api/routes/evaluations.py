from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, Query

from orderfit_mobile.api.deps import Business, Database
from orderfit_mobile.contracts.evaluations import (
    CashSeriesView,
    EvaluateOrderRequest,
    EvaluationView,
    OperationView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.evaluations import (
    get_evaluation,
    get_evaluation_series,
    get_operation,
    start_and_run_evaluation,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["evaluations"])

EvalKey = Annotated[UUID, Header(alias="Idempotency-Key")]


@router.post(
    "/orders/{order_id}/evaluations",
    response_model=OperationView,
    status_code=202,
)
def evaluate_order(
    order_id: UUID,
    body: EvaluateOrderRequest,
    key: EvalKey,
    scope: Business,
    engine: Database,
) -> OperationView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot evaluate orders.")
    return start_and_run_evaluation(
        engine, scope.business_id, scope.user_id, key, order_id, body
    )


@router.get("/operations/{operation_id}", response_model=OperationView)
def read_operation(operation_id: UUID, scope: Business) -> OperationView:
    return get_operation(scope.db, scope.business_id, operation_id)


@router.get("/evaluations/{evaluation_id}", response_model=EvaluationView)
def read_evaluation(evaluation_id: UUID, scope: Business) -> EvaluationView:
    return get_evaluation(scope.db, scope.business_id, evaluation_id)


@router.get("/evaluations/{evaluation_id}/series", response_model=CashSeriesView)
def read_evaluation_series(
    evaluation_id: UUID,
    scope: Business,
    option_key: str = Query("accept_as_is"),
    scenario: Literal["base", "downside", "severe"] = Query("base"),
) -> CashSeriesView:
    return get_evaluation_series(scope.db, scope.business_id, evaluation_id, option_key, scenario)
