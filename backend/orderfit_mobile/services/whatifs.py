import logging
from typing import Any
from uuid import UUID

from sqlalchemy import Engine

from orderfit_mobile.agent import (
    AgentContext,
    AgentSettings,
    WhatIfRequest,
    WhatIfResponse,
    run_what_if,
)
from orderfit_mobile.services.confirmed_context import load_confirmed_context

logger = logging.getLogger(__name__)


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
    snapshot_payload = load_confirmed_context(engine, business_id, actor, order_id, body)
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
        load_confirmed_context(
            engine,
            business_id,
            actor,
            order_id,
            body,
        )
    logger.info(
        "whatif_preview business_id=%s order_id=%s status=%s provenance=%s",
        business_id,
        order_id,
        response.status,
        response.provenance,
    )
    return response
