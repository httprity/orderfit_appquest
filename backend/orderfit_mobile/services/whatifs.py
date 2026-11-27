import logging
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, text

from orderfit_mobile.agent import (
    AgentContext,
    AgentSettings,
    WhatIfRequest,
    WhatIfResponse,
    run_what_if,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import set_scope
from orderfit_mobile.services.obligation_forecast import snapshot_forecast_is_current

logger = logging.getLogger(__name__)


def _validate_current_snapshot(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    body: WhatIfRequest,
    *,
    cached_payload: dict | None = None,
) -> dict:
    with engine.begin() as db:
        set_scope(db, "user_id", actor)
        set_scope(db, "business_id", business_id)
        fin_rev = db.execute(
            text("SELECT financial_revision FROM mobile.business WHERE id = :business"),
            {"business": business_id},
        ).scalar_one_or_none()
        if fin_rev is None:
            raise ApiError(403, "ORDER_WRITE_FORBIDDEN", "This role cannot run what-if previews.")

        order_row = (
            db.execute(
                text("""
                SELECT status, confirmed_snapshot_id, input_version
                FROM mobile.order_draft
                WHERE business_id = :business AND id = :order_id
            """),
                {"business": business_id, "order_id": order_id},
            )
            .mappings()
            .one_or_none()
        )
        if order_row is None:
            raise ApiError(404, "ORDER_NOT_FOUND", "Order not found.")
        if order_row["status"] != "confirmed" or order_row["confirmed_snapshot_id"] is None:
            raise ApiError(
                409, "ORDER_NOT_CONFIRMED", "Confirm order inputs before running a what-if."
            )
        if (
            order_row["confirmed_snapshot_id"] != body.snapshot_id
            or order_row["input_version"] != body.expected_input_version
            or fin_rev != body.expected_financial_revision
        ):
            raise ApiError(
                409,
                "STALE_EVALUATION",
                "Inputs changed. Refresh review and confirm again.",
            )

        if cached_payload is not None:
            if not snapshot_forecast_is_current(cached_payload):
                raise ApiError(
                    409,
                    "STALE_EVALUATION",
                    "Cash forecast changed. Review and confirm again.",
                )
            return cached_payload

        snap_row = (
            db.execute(
                text("""
                SELECT input_version, financial_revision, payload
                FROM mobile.input_snapshot
                WHERE business_id = :business AND order_id = :order_id AND id = :snapshot_id
            """),
                {"business": business_id, "order_id": order_id, "snapshot_id": body.snapshot_id},
            )
            .mappings()
            .one_or_none()
        )
        if snap_row is None or (
            snap_row["input_version"] != body.expected_input_version
            or snap_row["financial_revision"] != body.expected_financial_revision
        ):
            raise ApiError(
                409,
                "STALE_EVALUATION",
                "Inputs changed. Refresh review and confirm again.",
            )
        payload = snap_row["payload"]
        if not snapshot_forecast_is_current(payload):
            raise ApiError(
                409,
                "STALE_EVALUATION",
                "Cash forecast changed. Review and confirm again.",
            )
        return payload


def preview_order_what_if(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    body: WhatIfRequest,
    *,
    settings: AgentSettings | None = None,
    provider: Any = None,
    request_id: str | None = None,
) -> WhatIfResponse:
    """Run a read-only AI what-if preview against the order's confirmed snapshot."""
    snapshot_payload = _validate_current_snapshot(engine, business_id, actor, order_id, body)
    response = run_what_if(
        body.question,
        snapshot_payload,
        settings=settings or AgentSettings(),
        provider=provider,
        context=AgentContext(business_id=business_id, order_id=order_id, request_id=request_id),
        series="updated",
        series_scenarios=("base", "downside", "severe"),
    )
    if response.status == "completed":
        _validate_current_snapshot(
            engine,
            business_id,
            actor,
            order_id,
            body,
            cached_payload=snapshot_payload,
        )
    logger.info(
        "whatif_preview business_id=%s order_id=%s status=%s provenance=%s",
        business_id,
        order_id,
        response.status,
        response.provenance,
    )
    return response
