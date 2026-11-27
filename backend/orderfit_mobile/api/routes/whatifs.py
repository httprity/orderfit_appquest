from uuid import UUID

from fastapi import APIRouter, Request

from orderfit_mobile.agent import WhatIfRequest, WhatIfResponse
from orderfit_mobile.api.deps import Actor, BearerDigest, Database, access
from orderfit_mobile.errors import ApiError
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
    # Authentication updates the session row. Release that transaction before provider/engine work.
    with engine.begin() as db:
        user_id = authenticate(db, digest)
        scope = access(business_id, Actor(db=db, user_id=user_id))
        if scope.role not in {"owner", "risk_officer", "commercial_lead"}:
            raise ApiError(
                403, "ORDER_WRITE_FORBIDDEN", "This role cannot run what-if previews."
            )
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
