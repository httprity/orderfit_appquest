from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy import Engine

from orderfit_mobile.agent import WhatIfRequest, WhatIfResponse
from orderfit_mobile.api.deps import Actor, BearerDigest, Database, access
from orderfit_mobile.contracts.ask import MobileAskRequest, MobileAskResponse
from orderfit_mobile.contracts.fit import FitPreviewRequest, FitPreviewResponse
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.asks import ask_confirmed_order
from orderfit_mobile.services.confirmed_context import PREVIEW_ROLES
from orderfit_mobile.services.fits import preview_fit
from orderfit_mobile.services.identity import authenticate
from orderfit_mobile.services.whatifs import preview_order_what_if

router = APIRouter(prefix="/businesses/{business_id}", tags=["whatifs"])


@router.post("/orders/{order_id}/whatifs", response_model=WhatIfResponse)
def preview_what_if(
    business_id: UUID,
    order_id: UUID,
    body: WhatIfRequest,
    digest: BearerDigest,
    engine: Database,
    request: Request,
) -> WhatIfResponse:
    user_id = preview_actor(engine, business_id, digest)
    return preview_order_what_if(
        engine,
        business_id,
        user_id,
        order_id,
        body,
        settings=getattr(request.app.state, "agent_settings", None),
        provider=getattr(request.app.state, "agent_provider", None),
        request_id=request.headers.get("X-Request-Id"),
    )


def preview_actor(engine: Engine, business_id: UUID, digest: bytes) -> UUID:
    # Authentication updates the session row. Release that transaction before provider/engine work.
    with engine.begin() as db:
        user_id = authenticate(db, digest)
        scope = access(business_id, Actor(db=db, user_id=user_id))
        if scope.role not in PREVIEW_ROLES:
            raise ApiError(
                403, "ORDER_WRITE_FORBIDDEN", "This role cannot run what-if previews."
            )
    return user_id


@router.post("/orders/{order_id}/fit", response_model=FitPreviewResponse)
def preview_order_fit(
    business_id: UUID,
    order_id: UUID,
    body: FitPreviewRequest,
    digest: BearerDigest,
    engine: Database,
) -> FitPreviewResponse:
    user_id = preview_actor(engine, business_id, digest)
    return preview_fit(engine, business_id, user_id, order_id, body)


@router.post("/orders/{order_id}/ask", response_model=MobileAskResponse)
def ask_order(
    business_id: UUID,
    order_id: UUID,
    body: MobileAskRequest,
    digest: BearerDigest,
    engine: Database,
    request: Request,
) -> MobileAskResponse:
    user_id = preview_actor(engine, business_id, digest)
    result = ask_confirmed_order(
        engine,
        business_id,
        user_id,
        order_id,
        body,
        settings=getattr(request.app.state, "agent_settings", None),
        provider=getattr(request.app.state, "agent_provider", None),
    )
    return MobileAskResponse.model_validate(result.model_dump())
