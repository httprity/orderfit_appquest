from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Engine

from orderfit_mobile.contracts.fit import FitPreviewRequest, FitPreviewResponse
from orderfit_mobile.engine.fitting import fit_order
from orderfit_mobile.engine.models import BusinessPolicy
from orderfit_mobile.engine.plan import PlanInputError
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.confirmed_context import load_confirmed_context
from orderfit_mobile.services.evaluations import _to_engine_input

# These engine findings describe invalid proposed terms, not the financial verdict.
TERM_ERRORS = {
    "E-DATE-IN-PAST": "Use dates on or after the opening balance date.",
    "E-ADVANCE-AFTER-REMAINING": "Set the advance date on or before the remaining payment.",
    "E-ADVANCE-AFTER-DELIVERY": "Set the advance date on or before delivery.",
    "E-INVALID-FINANCING": "Set a disbursement fee lower than the financing principal.",
}


def preview_fit(
    engine: Engine,
    business_id: UUID,
    actor: UUID,
    order_id: UUID,
    body: FitPreviewRequest,
) -> FitPreviewResponse:
    payload = load_confirmed_context(engine, business_id, actor, order_id, body)
    if payload["order"].get("payment_terms") is None:
        raise ApiError(
            409, "STALE_EVALUATION", "Save explicit terms and confirm the order again to use Fit."
        )
    financing = body.request.hypothetical_financing
    if financing is not None:
        if body.request.mode != "preview":
            raise ApiError(
                422, "FIT_FINANCING_PREVIEW_ONLY", "Use preview mode to compare financing."
            )
        if financing.funding_status != "hypothetical":
            raise ApiError(
                422, "FIT_FINANCING_HYPOTHETICAL", "Set funding_status to hypothetical for Fit."
            )

    engine_input = _to_engine_input(payload)
    try:
        result = fit_order(engine_input, body.request)
    except PlanInputError as exc:
        if exc.code == "E-INVALID-PLAN" and isinstance(exc.__cause__, ValidationError):
            reason = exc.__cause__.errors()[0]["msg"].removeprefix("Value error, ")
            raise ApiError(422, exc.code, reason) from exc
        raise ApiError(422, exc.code, exc.message) from exc

    load_confirmed_context(engine, business_id, actor, order_id, body)
    if result.result is not None:
        saved_messages = {(notice.code, notice.message) for notice in result.saved.messages}
        for notice in result.result.messages:
            if notice.code in TERM_ERRORS and (notice.code, notice.message) not in saved_messages:
                raise ApiError(422, notice.code, notice.message)
    minimum_reason = result.minimum_advance.reason if result.minimum_advance else None
    if minimum_reason in TERM_ERRORS:
        raise ApiError(422, minimum_reason, TERM_ERRORS[minimum_reason])
    return FitPreviewResponse(
        **result.model_dump(), policy=(engine_input.policy or BusinessPolicy()).model_dump(),
        forecast_reference_date=payload["forecast_reference_date"],
    )
