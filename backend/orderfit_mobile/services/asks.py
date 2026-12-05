from uuid import UUID

from sqlalchemy import Engine

from orderfit_mobile.agent import (
    AgentSettings,
    AskResponse,
    OrderContext,
    Provider,
    ask_orderfit,
    reject_context,
)
from orderfit_mobile.contracts.ask import MobileAskRequest
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.confirmed_context import resolve_confirmed_context
from orderfit_mobile.services.evaluations import _to_engine_input


def ask_confirmed_order(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    body: MobileAskRequest,
    *,
    settings: AgentSettings | None = None,
    provider: Provider | None = None,
) -> AskResponse:
    ref = body.context
    try:
        confirmed = resolve_confirmed_context(
            engine, business_id, actor, order_id,
            input_version=ref.input_version, financial_revision=ref.financial_revision,
            context_order_id=ref.order_id, snapshot_id=ref.snapshot_id,
        )
    except ApiError as exc:
        if exc.detail.code == "WRONG_ORDER":
            return reject_context(body, str(order_id), "WRONG_ORDER")
        if exc.status == 409:
            return reject_context(body, str(order_id), "STALE_CONTEXT")
        raise

    if confirmed.payload["order"].get("payment_terms") is None:
        return reject_context(body, str(order_id), "EXPLICIT_TERMS_REQUIRED")

    engine_input = _to_engine_input(confirmed.payload)
    result = ask_orderfit(
        body,
        OrderContext(
            business_id=str(business_id),
            order_id=str(order_id),
            order_ref=confirmed.payload["order"]["public_ref"],
            customer_name=confirmed.customer_name,
            input_version=ref.input_version,
            financial_revision=ref.financial_revision,
            engine_input=engine_input,
            policy=engine_input.policy,
        ),
        settings=settings,
        provider=provider,
    )

    # Any response can carry pending state or figures. Pin the original snapshot
    # and recheck scope and freshness before exposing either.
    try:
        resolve_confirmed_context(
            engine, business_id, actor, order_id,
            input_version=ref.input_version, financial_revision=ref.financial_revision,
            snapshot_id=confirmed.snapshot_id,
        )
    except ApiError as exc:
        if exc.status == 409:
            return reject_context(body, str(order_id), "STALE_CONTEXT")
        raise
    return result
