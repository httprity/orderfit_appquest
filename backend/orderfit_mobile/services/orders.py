from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Connection, RowMapping, text

from orderfit_mobile.contracts.orders import CreateOrder, OrderPage, OrderView, SupplierCost
from orderfit_mobile.errors import ApiError

ORDER_COLUMNS = """
    id, business_id, public_ref, customer_id, order_date, delivery_date,
    payment_days, order_value_minor, cost_date, cost_minor, request_digest
"""
PAGE_SIZE = 25


def order_view(row: RowMapping) -> OrderView:
    return OrderView(
        id=row["id"],
        business_id=row["business_id"],
        public_ref=row["public_ref"],
        customer_id=row["customer_id"],
        order_date=row["order_date"],
        delivery_date=row["delivery_date"],
        payment_days=row["payment_days"],
        order_value_minor=str(row["order_value_minor"]),
        supplier_cost=SupplierCost(event_date=row["cost_date"], amount_minor=str(row["cost_minor"]))
        if row["cost_date"] is not None
        else None,
    )


def create_order(
    db: Connection, business_id: UUID, actor: UUID, key: UUID, body: CreateOrder
) -> OrderView:
    request_digest = sha256(body.model_dump_json().encode("utf-8")).digest()
    params = {
        "id": uuid4(),
        "business": business_id,
        "actor": actor,
        "key": key,
        "digest": request_digest,
        "customer": body.customer_id,
        "reference": body.public_ref,
        "order_date": body.order_date,
        "delivery_date": body.delivery_date,
        "payment_days": body.payment_days,
        "amount": int(body.order_value_minor),
        "cost_date": body.supplier_cost.event_date if body.supplier_cost else None,
        "cost": int(body.supplier_cost.amount_minor) if body.supplier_cost else None,
    }
    row = (
        db.execute(
            text(f"""
        INSERT INTO mobile.order_draft (
            id, business_id, created_by, command_key, request_digest, customer_id, public_ref,
            order_date, delivery_date, payment_days, order_value_minor, cost_date, cost_minor
        ) SELECT
            :id, :business, :actor, :key, :digest, :customer, :reference,
            :order_date, :delivery_date, :payment_days, :amount, :cost_date, :cost
        FROM mobile.customer WHERE business_id = :business AND id = :customer
        ON CONFLICT (business_id, created_by, command_key) DO NOTHING
        RETURNING {ORDER_COLUMNS}
    """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        row = (
            db.execute(
                text(f"""
            SELECT {ORDER_COLUMNS} FROM mobile.order_draft
            WHERE business_id = :business AND created_by = :actor AND command_key = :key
        """),
                {"business": business_id, "actor": actor, "key": key},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ApiError(404, "CUSTOMER_NOT_FOUND", "Customer is unavailable in this business.")
        if row["request_digest"] != request_digest:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key already saved a different draft.")
    return order_view(row)


def get_order(db: Connection, business_id: UUID, order_id: UUID) -> OrderView:
    row = (
        db.execute(
            text(f"""
        SELECT {ORDER_COLUMNS} FROM mobile.order_draft
        WHERE business_id = :business AND id = :id
    """),
            {"business": business_id, "id": order_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    return order_view(row)


def list_orders(db: Connection, business_id: UUID, cursor: UUID | None) -> OrderPage:
    anchor = get_order(db, business_id, cursor) if cursor is not None else None
    boundary = "AND (order_date, id) < (:order_date, :cursor)" if anchor else ""
    params = {"business": business_id, "limit": PAGE_SIZE + 1}
    if anchor:
        params.update(order_date=anchor.order_date, cursor=anchor.id)
    rows = (
        db.execute(
            text(f"""
        SELECT {ORDER_COLUMNS} FROM mobile.order_draft
        WHERE business_id = :business {boundary}
        ORDER BY order_date DESC, id DESC LIMIT :limit
    """),
            params,
        )
        .mappings()
        .all()
    )
    items = [order_view(row) for row in rows[:PAGE_SIZE]]
    return OrderPage(items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None)
