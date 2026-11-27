from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cancellations import (
    CancellationFlowPostingReceiptView,
    CancellationFlowView,
    CorrectOrderCancellation,
    OrderCancellationView,
    RecordCancellationFlowPosting,
    RecordOrderCancellation,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cancellations import (
    correct_order_cancellation,
    list_cancellation_flows,
    list_order_cancellations,
    record_cancellation_flow_posting,
    record_order_cancellation,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["cancellations"])

CommandKey = Annotated[UUID, Header(alias="Idempotency-Key")]


@router.get(
    "/orders/{order_id}/cancellations",
    response_model=list[OrderCancellationView],
)
def get_order_cancellations(
    order_id: UUID, scope: Business
) -> list[OrderCancellationView]:
    return list_order_cancellations(scope.db, scope.business_id, order_id)


@router.post(
    "/orders/{order_id}/cancellations",
    response_model=OrderCancellationView,
    status_code=201,
)
def post_order_cancellation(
    order_id: UUID,
    body: RecordOrderCancellation,
    key: CommandKey,
    scope: Business,
) -> OrderCancellationView:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(
            403,
            "ORDER_CANCEL_FORBIDDEN",
            "Only owners and risk officers can record order cancellations.",
        )
    return record_order_cancellation(
        scope.db, scope.business_id, scope.user_id, key, order_id, body
    )


@router.post(
    "/orders/{order_id}/cancellations/{cancellation_id}/corrections",
    response_model=OrderCancellationView,
    status_code=201,
)
def post_order_cancellation_correction(
    order_id: UUID,
    cancellation_id: UUID,
    body: CorrectOrderCancellation,
    key: CommandKey,
    scope: Business,
) -> OrderCancellationView:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(
            403,
            "ORDER_CANCEL_FORBIDDEN",
            "Only owners and risk officers can record order cancellations.",
        )
    return correct_order_cancellation(
        scope.db, scope.business_id, scope.user_id, key, order_id, cancellation_id, body
    )


@router.get(
    "/cancellation-flows",
    response_model=list[CancellationFlowView],
)
def get_cancellation_flows(scope: Business) -> list[CancellationFlowView]:
    return list_cancellation_flows(scope.db, scope.business_id)


@router.post(
    "/cancellation-flows/{flow_id}/postings",
    response_model=CancellationFlowPostingReceiptView,
    status_code=201,
)
def post_cancellation_flow_posting(
    flow_id: UUID,
    body: RecordCancellationFlowPosting,
    key: CommandKey,
    scope: Business,
) -> CancellationFlowPostingReceiptView:
    if scope.role not in {"owner", "risk_officer", "cash_manager"}:
        raise ApiError(
            403,
            "CASH_ENTRY_FORBIDDEN",
            "Only owners, risk officers, and cash managers can record cash movements.",
        )
    return record_cancellation_flow_posting(
        scope.db, scope.business_id, scope.user_id, key, flow_id, body
    )
