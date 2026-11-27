from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.cancellations import (
    OrderCancellationView,
    RecordOrderCancellation,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.cancellations import (
    list_order_cancellations,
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
