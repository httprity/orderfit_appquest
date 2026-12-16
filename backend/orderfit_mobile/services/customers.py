from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.orders import CreateCustomer, CustomerPage, CustomerView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.search import PAGE_SIZE, search_pattern


def search_customers(
    db: Connection, business_id: UUID, cursor: UUID | None, query: str | None
) -> CustomerPage:
    boundary = ""
    params = {"business": business_id, "limit": PAGE_SIZE + 1}
    if cursor is not None:
        boundary = """
            AND (name, id) > (
                SELECT name, id FROM mobile.customer WHERE business_id = :business AND id = :cursor
            )
        """
        params["cursor"] = cursor
    search = ""
    if pattern := search_pattern(query):
        search = "AND normalize(name) ILIKE :pattern ESCAPE '!'"
        params["pattern"] = pattern
    rows = db.execute(
        text(f"""
            SELECT id, name FROM mobile.customer
            WHERE business_id = :business {boundary} {search}
            ORDER BY name, id LIMIT :limit
        """),
        params,
    ).mappings().all()
    if cursor is not None and not rows:
        anchor = db.execute(
            text("SELECT 1 FROM mobile.customer WHERE business_id = :business AND id = :id"),
            {"business": business_id, "id": cursor},
        ).scalar_one_or_none()
        if anchor is None:
            raise ApiError(404, "CUSTOMER_NOT_FOUND", "Customer is unavailable in this business.")
    items = [CustomerView.model_validate(row) for row in rows[:PAGE_SIZE]]
    return CustomerPage(items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None)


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
