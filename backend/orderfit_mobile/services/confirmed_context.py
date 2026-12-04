from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Engine, text

from orderfit_mobile.contracts.confirmed_context import ConfirmedContextRequest
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import set_scope
from orderfit_mobile.services.obligation_forecast import snapshot_forecast_is_current

PREVIEW_ROLES = frozenset({"owner", "risk_officer", "commercial_lead"})


@dataclass(frozen=True)
class ConfirmedContext:
    snapshot_id: UUID
    payload: dict
    customer_name: str | None


def load_confirmed_context(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    body: ConfirmedContextRequest,
) -> dict:
    return resolve_confirmed_context(
        engine, business_id, actor, order_id,
        input_version=body.expected_input_version,
        financial_revision=body.expected_financial_revision,
        snapshot_id=body.snapshot_id,
    ).payload


def resolve_confirmed_context(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    *,
    input_version: int,
    financial_revision: int,
    snapshot_id: UUID | None = None,
    context_order_id: str | None = None,
) -> ConfirmedContext:
    with engine.begin() as db:
        set_scope(db, "user_id", actor)
        set_scope(db, "business_id", business_id)
        row = db.execute(
            text("""
                SELECT m.role, b.financial_revision, o.id AS order_id, o.status,
                       o.confirmed_snapshot_id, o.input_version,
                       s.input_version AS snapshot_input_version,
                       s.financial_revision AS snapshot_financial_revision, s.payload,
                       c.name AS customer_name
                FROM mobile.business b
                JOIN mobile.membership m ON m.business_id = b.id AND m.user_id = :actor
                LEFT JOIN mobile.order_draft o ON o.business_id = b.id AND o.id = :order_id
                LEFT JOIN mobile.input_snapshot s ON s.business_id = b.id
                    AND s.order_id = o.id AND s.id = o.confirmed_snapshot_id
                LEFT JOIN mobile.customer c ON c.business_id = b.id AND c.id = o.customer_id
                WHERE b.id = :business
            """),
            {"business": business_id, "order_id": order_id, "actor": actor},
        ).mappings().one_or_none()

    if row is None or row["role"] not in PREVIEW_ROLES:
        raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot run what-if previews.")
    if row["order_id"] is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order not found.")
    if context_order_id is not None and context_order_id != str(order_id):
        raise ApiError(409, "WRONG_ORDER", "That question belongs to another order.")
    if row["status"] != "confirmed" or row["confirmed_snapshot_id"] is None:
        raise ApiError(409, "ORDER_NOT_CONFIRMED", "Confirm order inputs before running a what-if.")
    if (
        (snapshot_id is not None and row["confirmed_snapshot_id"] != snapshot_id)
        or row["input_version"] != input_version
        or row["snapshot_input_version"] != input_version
        or row["financial_revision"] != financial_revision
        or row["snapshot_financial_revision"] != financial_revision
        or row["payload"] is None
    ):
        raise ApiError(409, "STALE_EVALUATION", "Inputs changed. Refresh review and confirm again.")
    payload = row["payload"]
    if not snapshot_forecast_is_current(payload):
        raise ApiError(409, "STALE_EVALUATION", "Cash forecast changed. Review and confirm again.")
    return ConfirmedContext(
        snapshot_id=row["confirmed_snapshot_id"],
        payload=payload,
        customer_name=row["customer_name"],
    )
