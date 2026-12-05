from typing import Annotated
from uuid import UUID, uuid4

from pydantic import Field, StrictInt, TypeAdapter, ValidationError
from sqlalchemy import Connection, text

from orderfit_mobile.contracts.orders import AcceptOrder, OrderAcceptanceView, OrderView
from orderfit_mobile.engine.integration import FinancialSummary
from orderfit_mobile.engine.models import MAX_MONEY_ABS, PlanCashEvent
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.obligation_forecast import snapshot_forecast_is_current


class StoredScheduleLine(PlanCashEvent):
    # Current producers omit zero lines. A zero line is valid evidence of no commitment.
    amount_minor: Annotated[StrictInt, Field(ge=0, le=MAX_MONEY_ABS)]


SCHEDULE = TypeAdapter(list[StoredScheduleLine])


def _ineligible(message: str = "The stored assessment does not support these terms.") -> ApiError:
    return ApiError(409, "ORDER_TERMS_INELIGIBLE", message)


def _accepted_schedule(evaluated, order: OrderView) -> list[StoredScheduleLine]:
    try:
        summary = FinancialSummary.model_validate(evaluated["summary"])
    except ValidationError:
        raise _ineligible() from None

    plan = summary.current_plan
    if (
        summary.kind != "order_evaluation"
        or summary.calculator_version != evaluated["engine_version"]
        or summary.verdict != "final"
        or summary.qualified
        or plan is None
        or plan.plan_id != "accept_as_is"
        or plan.headline.scenario != "downside"
        or not plan.eligible_to_accept
        or plan.financing_kind != "none"
        or plan.requires
        or plan.acceptance_blockers
    ):
        raise _ineligible()
    if "RECEIVED_ADVANCE_IN_OPENING_BALANCE" in summary.conditions or (
        summary.minimum_advance is not None and summary.minimum_advance.received_minor > 0
    ):
        raise _ineligible("Resolve recorded prior payments before accepting these terms.")

    try:
        lines = SCHEDULE.validate_python(plan.cash_schedule)
    except ValidationError:
        raise _ineligible() from None

    payment = order.payment_terms
    assert payment is not None
    costs = order.costs or []
    if any(cost.amount_minor is None for cost in costs):
        raise _ineligible("Record all required cost amounts before accepting.")
    total = int(order.order_value_minor)
    advance = payment.advance_minor(total)
    saved = {
        "payment_plan.advance": ("in", "order_deposit", advance, payment.advance_date),
        "payment_plan.remaining": (
            "in",
            "order_final_receipt",
            total - advance,
            payment.remaining_date,
        ),
        **{
            cost.id: ("out", cost.kind, int(cost.amount_minor), cost.date)
            for cost in costs
            # Stock already owned has no future cash movement (non-incremental).
            if cost.amount_minor is not None and cost.kind != "existing_inventory"
        },
    }
    positive_sources = set()
    line_ids = set()
    for line in lines:
        evidence = (line.direction, line.kind, line.amount_minor, line.date)
        if (
            not line.id.strip()
            or line.id in line_ids
            or line.basis != "saved_terms"
            or line.provenance != "order_plan"
            or saved.get(line.source_id) != evidence
            or line.source_id in positive_sources
        ):
            raise _ineligible()
        line_ids.add(line.id)
        if line.amount_minor:
            positive_sources.add(line.source_id)
    if positive_sources != {source for source, item in saved.items() if item[2] > 0}:
        raise _ineligible("Review the payment history and saved terms before accepting.")

    return [line for line in lines if line.amount_minor]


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
        SELECT e.payload->'summary' AS summary, e.engine_version, s.payload
        FROM mobile.evaluation e
        JOIN mobile.input_snapshot s ON (s.business_id, s.order_id, s.id) =
            (e.business_id, e.order_id, e.snapshot_id)
        WHERE e.business_id = :business AND e.order_id = :order AND e.id = :evaluation
          AND e.snapshot_id = :snapshot AND e.financial_revision = :revision
          AND e.input_version = :input_version AND s.input_version = :input_version
          AND s.financial_revision = :revision AND e.snapshot_hash = s.snapshot_hash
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
    terms = OrderView.model_validate(evaluated["payload"]["order"])
    if terms.payment_terms is None or evaluated["summary"] is None:
        raise ApiError(409, "STALE_EVALUATION", "Save explicit terms, confirm and evaluate again.")
    schedule = _accepted_schedule(evaluated, terms)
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
            "id": uuid4(),
            "business": business,
            "order": order,
            "direction": line.direction,
            "amount": line.amount_minor,
            "event_date": line.date,
            "description": f"{terms.public_ref} {line.kind.replace('_', ' ')}",
            "line_id": line.id,
        }
        for line in schedule
    ]
    db.execute(
        text("""
        INSERT INTO mobile.obligation (
            id, business_id, direction, amount_minor, event_date, description, source,
            accepted_order_id, accepted_schedule_line_id
        ) VALUES (:id, :business, :direction, :amount, :event_date, :description,
                  'Accepted order', :order, :line_id)
        """),
        flows,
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
