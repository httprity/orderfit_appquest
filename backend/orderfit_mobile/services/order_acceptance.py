from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from orderfit_mobile.contracts.orders import AcceptOrder, OrderAcceptanceView, OrderView
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.obligation_forecast import snapshot_forecast_is_current


def accept_order(
    db: Connection, business: UUID, actor: UUID, key: UUID, order: UUID, body: AcceptOrder
) -> OrderAcceptanceView:
    params = {
        "business": business,
        "actor": actor,
        "key": key,
        "order": order,
        "evaluation": body.evaluation_id,
    }
    # Every baseline-changing command takes the business lock before the order lock.
    revision = db.execute(
        text("SELECT financial_revision FROM mobile.business WHERE id = :business FOR UPDATE"),
        params,
    ).scalar_one()

    prior_key = (
        db.execute(
            text("""
        SELECT order_id, evaluation_id, accepted_at FROM mobile.order_acceptance
        WHERE business_id = :business AND accepted_by = :actor AND command_key = :key
        """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if prior_key is not None:
        if (prior_key["order_id"], prior_key["evaluation_id"]) != (order, body.evaluation_id):
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This key was used for another acceptance.")
        return OrderAcceptanceView.model_validate(prior_key)

    current = (
        db.execute(
            text("""
        SELECT status, confirmed_snapshot_id, live_evaluation_id, input_version
        FROM mobile.order_draft WHERE business_id = :business AND id = :order FOR UPDATE
        """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if current is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "Order is unavailable in this business.")
    if current["status"] == "accepted":
        receipt = (
            db.execute(
                text("""
            SELECT order_id, evaluation_id, accepted_at FROM mobile.order_acceptance
            WHERE business_id = :business AND order_id = :order
            """),
                params,
            )
            .mappings()
            .one()
        )
        if receipt["evaluation_id"] != body.evaluation_id:
            raise ApiError(409, "ORDER_ALREADY_ACCEPTED", "This order has already been accepted.")
        return OrderAcceptanceView.model_validate(receipt)

    evaluated = (
        db.execute(
            text("""
        SELECT e.decision, e.risk_level, s.payload
        FROM mobile.evaluation e
        JOIN mobile.input_snapshot s ON (s.business_id, s.order_id, s.id) =
            (e.business_id, e.order_id, e.snapshot_id)
        WHERE e.business_id = :business AND e.order_id = :order AND e.id = :evaluation
          AND e.snapshot_id = :snapshot AND e.financial_revision = :revision
          AND e.input_version = :input_version
        """),
            {
                **params,
                "snapshot": current["confirmed_snapshot_id"],
                "revision": revision,
                "input_version": current["input_version"],
            },
        )
        .mappings()
        .one_or_none()
    )
    if (
        current["status"] != "confirmed"
        or current["live_evaluation_id"] != body.evaluation_id
        or evaluated is None
        or not snapshot_forecast_is_current(evaluated["payload"])
    ):
        raise ApiError(409, "STALE_EVALUATION", "Review and evaluate the order again.")
    if evaluated["decision"] != "accept_as_is" or evaluated["risk_level"] != "safe":
        raise ApiError(
            409, "ORDER_TERMS_INELIGIBLE", "The evaluation does not support these terms."
        )

    terms = OrderView.model_validate(evaluated["payload"]["order"])
    if terms.payment_terms is not None:
        raise ApiError(
            409, "ORDER_TERMS_INELIGIBLE", "Acceptance for explicit payment terms is unavailable."
        )
    receipt = (
        db.execute(
            text("""
        INSERT INTO mobile.order_acceptance (
            business_id, order_id, evaluation_id, accepted_by, command_key
        ) VALUES (:business, :order, :evaluation, :actor, :key)
        RETURNING order_id, evaluation_id, accepted_at
        """),
            params,
        )
        .mappings()
        .one()
    )

    # Keep the original evaluation in the immutable receipt. Remove the active
    # pointers before the obligation trigger invalidates competing evaluations.
    db.execute(
        text("""
        UPDATE mobile.order_draft
        SET status = 'accepted', version = version + 1,
            confirmed_snapshot_id = NULL, live_evaluation_id = NULL
        WHERE business_id = :business AND id = :order
        """),
        params,
    )
    flows = [
        {
            "direction": "in",
            "amount": int(terms.order_value_minor),
            "event_date": terms.order_date + timedelta(days=terms.payment_days),
            "description": f"{terms.public_ref} customer receivable",
        },
    ]
    if terms.supplier_cost is not None:
        flows.append(
            {
                "direction": "out",
                "amount": int(terms.supplier_cost.amount_minor),
                "event_date": terms.supplier_cost.event_date,
                "description": f"{terms.public_ref} supplier payable",
            }
        )
    db.execute(
        text("""
        INSERT INTO mobile.obligation (
            id, business_id, direction, amount_minor, event_date, description, source,
            accepted_order_id
        ) VALUES (:id, :business, :direction, :amount, :event_date, :description,
                  'Accepted order', :order)
        """),
        [{**flow, "id": uuid4(), "business": business, "order": order} for flow in flows],
    )
    db.execute(
        text("""
        INSERT INTO mobile.audit_log (id, business_id, actor_id, action, order_id, payload)
        VALUES (:audit_id, :business, :actor, 'accept_order', :order,
                jsonb_build_object('evaluation_id', CAST(:evaluation AS uuid)))
        """),
        {**params, "audit_id": uuid4()},
    )
    return OrderAcceptanceView.model_validate(receipt)
