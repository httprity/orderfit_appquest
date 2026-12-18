from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header
from sqlalchemy import text

from orderfit_mobile.api.deps import Business
from orderfit_mobile.api.search import SearchQuery
from orderfit_mobile.contracts.evaluations import OrderCoverageRequirementView
from orderfit_mobile.contracts.orders import (
    AcceptOrder,
    ConfirmedSnapshotView,
    ConfirmOrderInputs,
    CreateCustomer,
    CreateOrder,
    CustomerPage,
    CustomerView,
    OrderAcceptanceView,
    OrderPage,
    OrderReviewView,
    OrderView,
    ReopenOrder,
    UpdateOrder,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.customers import create_customer, search_customers
from orderfit_mobile.services.evaluations import build_order_coverage_requirement
from orderfit_mobile.services.order_acceptance import accept_order
from orderfit_mobile.services.orders import (
    build_order_review,
    confirm_order_inputs,
    create_order,
    get_order,
    list_orders,
    reopen_order,
    update_order,
)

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


@router.get("/customers/search", response_model=CustomerPage)
def find_customers(
    scope: Business, cursor: UUID | None = None, q: SearchQuery = None
) -> CustomerPage:
    return search_customers(scope.db, scope.business_id, cursor, q)


@router.post("/customers", response_model=CustomerView, status_code=201)
def save_customer(body: CreateCustomer, key: OrderKey, scope: Business) -> CustomerView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "CUSTOMER_WRITE_FORBIDDEN", "This role cannot create customers.")
    return create_customer(scope.db, scope.business_id, scope.user_id, key, body)


@router.post("/orders", response_model=OrderView, status_code=201)
def save_draft(body: CreateOrder, key: OrderKey, scope: Business) -> OrderView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot save order drafts.")
    return create_order(scope.db, scope.business_id, scope.user_id, key, body)


@router.get("/orders", response_model=OrderPage)
def drafts(scope: Business, cursor: UUID | None = None, q: SearchQuery = None) -> OrderPage:
    return list_orders(scope.db, scope.business_id, cursor, q)


@router.get("/orders/{order_id}", response_model=OrderView)
def read_draft(order_id: UUID, scope: Business) -> OrderView:
    return get_order(scope.db, scope.business_id, order_id)


@router.patch("/orders/{order_id}", response_model=OrderView)
def correct_draft(
    order_id: UUID, body: UpdateOrder, key: OrderKey, scope: Business
) -> OrderView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot edit orders.")
    return update_order(scope.db, scope.business_id, scope.user_id, key, order_id, body)


@router.post("/orders/{order_id}/reopen-for-review", response_model=OrderView)
def reopen_draft(
    order_id: UUID, body: ReopenOrder, key: OrderKey, scope: Business
) -> OrderView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot reopen orders.")
    return reopen_order(scope.db, scope.business_id, scope.user_id, key, order_id, body)


@router.get(
    "/orders/{order_id}/coverage-requirement", response_model=OrderCoverageRequirementView
)
def read_coverage_requirement(order_id: UUID, scope: Business) -> OrderCoverageRequirementView:
    return build_order_coverage_requirement(scope.db, scope.business_id, order_id)


@router.get("/orders/{order_id}/review", response_model=OrderReviewView)
def read_review(order_id: UUID, scope: Business) -> OrderReviewView:
    return build_order_review(scope.db, scope.business_id, order_id)


@router.post("/orders/{order_id}/confirm", response_model=ConfirmedSnapshotView)
def confirm_review(
    order_id: UUID, body: ConfirmOrderInputs, key: OrderKey, scope: Business
) -> ConfirmedSnapshotView:
    if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot confirm order inputs.")
    return confirm_order_inputs(scope.db, scope.business_id, scope.user_id, key, order_id, body)


@router.post("/orders/{order_id}/accept", response_model=OrderAcceptanceView)
def record_acceptance(
    order_id: UUID, body: AcceptOrder, key: OrderKey, scope: Business
) -> OrderAcceptanceView:
    if scope.role not in {"owner", "risk_officer"}:
        raise ApiError(403, "ORDER_ACCEPT_FORBIDDEN", "This role cannot accept orders.")
    return accept_order(scope.db, scope.business_id, scope.user_id, key, order_id, body)
