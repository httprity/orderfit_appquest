from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header
from sqlalchemy import text

from orderfit_mobile.api.deps import Business
from orderfit_mobile.contracts.orders import CreateOrder, CustomerView, OrderPage, OrderView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.orders import create_order, get_order, list_orders

router = APIRouter(prefix="/businesses/{business_id}", tags=["orders"])

OrderKey = Annotated[UUID, Header(alias="Idempotency-Key")]


@router.get("/customers", response_model=list[CustomerView])
def customers(scope: Business) -> list[CustomerView]:
    rows = scope.db.execute(
        text("""
        SELECT id, name FROM mobile.customer WHERE business_id = :business ORDER BY name, id
    """),
        {"business": scope.business_id},
    ).mappings()
    return [CustomerView.model_validate(row) for row in rows]


@router.post("/orders", response_model=OrderView, status_code=201)
def save_draft(body: CreateOrder, key: OrderKey, scope: Business) -> OrderView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot save order drafts.")
    return create_order(scope.db, scope.business_id, scope.user_id, key, body)


@router.get("/orders", response_model=OrderPage)
def drafts(scope: Business, cursor: UUID | None = None) -> OrderPage:
    return list_orders(scope.db, scope.business_id, cursor)


@router.get("/orders/{order_id}", response_model=OrderView)
def read_draft(order_id: UUID, scope: Business) -> OrderView:
    return get_order(scope.db, scope.business_id, order_id)
