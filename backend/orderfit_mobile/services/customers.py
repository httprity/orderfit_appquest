from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.orders import CreateCustomer, CustomerView
from orderfit_mobile.errors import ApiError


def create_customer(
    db: Connection, business_id: UUID, actor: UUID, key: UUID, body: CreateCustomer
) -> CustomerView:
    scope = {"business": business_id, "actor": actor, "key": key}
    row = (
        db.execute(
            text("""
            INSERT INTO mobile.customer (id, business_id, name, created_by, command_key)
            VALUES (:id, :business, :name, :actor, :key)
            ON CONFLICT (business_id, created_by, command_key) DO NOTHING
            RETURNING id, name
        """),
            {**scope, "id": uuid4(), "name": body.name},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        row = (
            db.execute(
                text("""
                SELECT id, name FROM mobile.customer
                WHERE business_id = :business AND created_by = :actor AND command_key = :key
            """),
                scope,
            )
            .mappings()
            .one()
        )
        if row["name"] != body.name:
            raise ApiError(
                409, "IDEMPOTENCY_CONFLICT", "This key already saved a different customer."
            )
    return CustomerView.model_validate(row)
