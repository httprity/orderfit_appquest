"""App-facing Applink endpoints (/api/v1/applink/*) aligned with mobile/src/lib/api/applink.ts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import Connection, text

from orderfit_mobile.api.deps import Database, SignedIn
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkSettings
from orderfit_mobile.contracts.applink import (
    ChargeOtpRequest,
    ChargeStartRequest,
    ChargeView,
    OtpAttemptView,
    SmsAlertRequest,
    SmsAlertResultView,
    SubscriptionOtpRequest,
    SubscriptionOtpVerifyRequest,
    SubscriptionView,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.applink_service import (
    cancel_subscription,
    confirm_caas_charge,
    get_caas_charge,
    get_subscription,
    request_subscription_otp,
    send_reserve_breach_alert,
    start_caas_charge,
    verify_subscription_otp,
)
from orderfit_mobile.services.identity import set_scope

router = APIRouter(prefix="/applink", tags=["applink"])

CommandKey = Annotated[UUID, Header(alias="Idempotency-Key")]


@dataclass(frozen=True)
class ApplinkBusinessContext:
    db: Connection
    user_id: UUID
    business_id: UUID
    role: str


def _business_context(
    session: SignedIn,
    business_header: Annotated[UUID | None, Header(alias="X-Business-Id")] = None,
) -> ApplinkBusinessContext:
    if business_header is not None:
        row = (
            session.db.execute(
                text("""
                    SELECT business_id, role
                      FROM mobile.membership
                     WHERE user_id = :user AND business_id = :business
                """),
                {"user": session.user_id, "business": business_header},
            )
            .mappings()
            .one_or_none()
        )
    else:
        row = (
            session.db.execute(
                text("""
                    SELECT business_id, role
                      FROM mobile.membership
                     WHERE user_id = :user
                     ORDER BY CASE role
                         WHEN 'owner' THEN 0
                         WHEN 'risk_officer' THEN 1
                         ELSE 2
                     END, business_id
                     LIMIT 1
                """),
                {"user": session.user_id},
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise ApiError(403, "BUSINESS_FORBIDDEN", "Business access is unavailable.")
    set_scope(session.db, "business_id", row["business_id"])
    return ApplinkBusinessContext(
        db=session.db,
        user_id=session.user_id,
        business_id=row["business_id"],
        role=row["role"],
    )


ApplinkActor = Annotated[ApplinkBusinessContext, Depends(_business_context, scope="function")]


def _require_manager(ctx: ApplinkBusinessContext) -> None:
    if ctx.role not in {"owner", "risk_officer"}:
        raise ApiError(
            403,
            "APPLINK_FORBIDDEN",
            "Only the business owner or risk officer may manage carrier billing or phone linking.",
        )


def _applink_settings(request: Request) -> ApplinkSettings:
    s = getattr(request.app.state, "applink_settings", None)
    return s if isinstance(s, ApplinkSettings) else ApplinkSettings()


def _applink_client(request: Request) -> ApplinkClient:
    c = getattr(request.app.state, "applink_client", None)
    return c if isinstance(c, ApplinkClient) else ApplinkClient(_applink_settings(request))


@router.get("/subscription", response_model=SubscriptionView)
def read_subscription(ctx: ApplinkActor, request: Request) -> SubscriptionView:
    return get_subscription(ctx.db, ctx.business_id, _applink_settings(request))


@router.post("/subscription/otp", response_model=OtpAttemptView, status_code=201)
def create_subscription_otp(
    body: SubscriptionOtpRequest,
    key: CommandKey,
    ctx: ApplinkActor,
    request: Request,
) -> OtpAttemptView:
    _require_manager(ctx)
    peer = request.client.host if request.client else "unknown"
    return request_subscription_otp(
        ctx.db,
        business_id=ctx.business_id,
        user_id=ctx.user_id,
        command_key=key,
        body=body,
        peer=peer,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.post("/subscription/otp/verify", response_model=SubscriptionView)
def verify_subscription_otp_route(
    body: SubscriptionOtpVerifyRequest,
    key: CommandKey,
    ctx: ApplinkActor,
    request: Request,
) -> SubscriptionView:
    _ = key  # Required by mobile mutate() contract; verification itself is idempotent.
    _require_manager(ctx)
    return verify_subscription_otp(
        ctx.db,
        business_id=ctx.business_id,
        user_id=ctx.user_id,
        body=body,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.post("/subscription/cancel", response_model=SubscriptionView)
def cancel_subscription_route(
    key: CommandKey,
    ctx: ApplinkActor,
    request: Request,
) -> SubscriptionView:
    _ = key
    _require_manager(ctx)
    return cancel_subscription(
        ctx.db,
        business_id=ctx.business_id,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.post("/charges", response_model=ChargeView, status_code=201)
def create_charge(
    body: ChargeStartRequest,
    key: CommandKey,
    ctx: ApplinkActor,
    engine: Database,
    request: Request,
) -> ChargeView:
    _require_manager(ctx)
    return start_caas_charge(
        engine,
        business_id=ctx.business_id,
        user_id=ctx.user_id,
        command_key=key,
        body=body,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.post("/charges/{charge_id}/otp", response_model=ChargeView)
def confirm_charge_route(
    charge_id: str,
    body: ChargeOtpRequest,
    key: CommandKey,
    ctx: ApplinkActor,
    request: Request,
) -> ChargeView:
    _ = key
    _require_manager(ctx)
    return confirm_caas_charge(
        ctx.db,
        business_id=ctx.business_id,
        charge_id=charge_id,
        body=body,
        client=_applink_client(request),
    )


@router.get("/charges/{charge_id}", response_model=ChargeView)
def read_charge(charge_id: str, ctx: ApplinkActor) -> ChargeView:
    return get_caas_charge(ctx.db, business_id=ctx.business_id, charge_id=charge_id)


@router.post("/alerts/sms", response_model=SmsAlertResultView)
def send_sms_alert(
    body: SmsAlertRequest,
    key: CommandKey,
    ctx: ApplinkActor,
    request: Request,
) -> SmsAlertResultView:
    _ = key
    _require_manager(ctx)
    return send_reserve_breach_alert(
        ctx.db,
        business_id=ctx.business_id,
        message=body.message,
        client=_applink_client(request),
    )
