"""App-facing Applink endpoints (/api/v1/applink/*) aligned with mobile/src/lib/api/applink.ts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import Connection, text

from orderfit_mobile.api.deps import Actor, BearerDigest, Database, SignedIn
from orderfit_mobile.applink.client import ApplinkClient
from orderfit_mobile.applink.config import ApplinkSettings, allows_direct_sms
from orderfit_mobile.contracts.applink import (
    CancelSubscriptionRequest,
    ChargeOtpRequest,
    ChargeStartRequest,
    ChargeView,
    OtpAttemptView,
    ReportPurchaseSummary,
    ReportPurchaseView,
    SmsAlertRequest,
    SmsAlertResultView,
    SmsCommandView,
    SubscriptionOtpRequest,
    SubscriptionOtpVerifyRequest,
    SubscriptionVerifyRequest,
    SubscriptionView,
)
from orderfit_mobile.errors import ApiError, ErrorEnvelope
from orderfit_mobile.services.applink_service import (
    list_unresolved_sms_commands,
    send_reserve_breach_alert,
)
from orderfit_mobile.services.decision_reports import (
    confirm_caas_charge,
    get_caas_charge,
    list_purchases,
    paid_report,
    read_purchase,
    start_caas_charge,
)
from orderfit_mobile.services.identity import authenticate, set_scope
from orderfit_mobile.services.pro_activation import (
    get_subscription,
    request_subscription_otp,
    verify_subscription_otp,
)
from orderfit_mobile.services.pro_cancellation import cancel_subscription
from orderfit_mobile.services.pro_verification import verify_subscription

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


@dataclass(frozen=True)
class SignupIdentity:
    user_id: UUID
    business_id: UUID


def _signup_owner(
    digest: BearerDigest,
    engine: Database,
    business_header: Annotated[UUID | None, Header(alias="X-Business-Id")] = None,
) -> SignupIdentity:
    # Release the session touch and connection before waiting for the carrier.
    with engine.begin() as db:
        ctx = _business_context(Actor(db, authenticate(db, digest)), business_header)
        if ctx.role != "owner":
            raise ApiError(
                403, "APPLINK_FORBIDDEN", "Only a business owner may perform this action."
            )
        return SignupIdentity(ctx.user_id, ctx.business_id)


SignupOwner = Annotated[SignupIdentity, Depends(_signup_owner)]


@dataclass(frozen=True)
class AlertCaller:
    user_id: UUID
    business_id: UUID


def _alert_caller(
    digest: BearerDigest,
    engine: Database,
    business_header: Annotated[UUID | None, Header(alias="X-Business-Id")] = None,
) -> AlertCaller:
    with engine.begin() as db:
        ctx = _business_context(Actor(db, authenticate(db, digest)), business_header)
        _require_manager(ctx)
        return AlertCaller(ctx.user_id, ctx.business_id)


AlertManager = Annotated[AlertCaller, Depends(_alert_caller)]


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
    return get_subscription(
        ctx.db,
        ctx.business_id,
        _applink_settings(request),
        owner_id=ctx.user_id if ctx.role == "owner" else None,
    )


@router.post("/subscription/verify", response_model=SubscriptionView)
def verify_existing_subscription(
    body: SubscriptionVerifyRequest,
    key: CommandKey,
    ctx: SignupOwner,
    engine: Database,
    request: Request,
) -> SubscriptionView:
    peer = request.client.host if request.client else "unknown"
    return verify_subscription(
        engine,
        business_id=ctx.business_id,
        user_id=ctx.user_id,
        command_key=key,
        body=body,
        peer=peer,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.post("/subscription/otp", response_model=OtpAttemptView, status_code=201)
def create_subscription_otp(
    body: SubscriptionOtpRequest,
    key: CommandKey,
    ctx: SignupOwner,
    engine: Database,
    request: Request,
) -> OtpAttemptView:
    peer = request.client.host if request.client else "unknown"
    return request_subscription_otp(
        engine,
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
    ctx: SignupOwner,
    engine: Database,
    request: Request,
) -> SubscriptionView:
    return verify_subscription_otp(
        engine,
        business_id=ctx.business_id,
        user_id=ctx.user_id,
        command_key=key,
        body=body,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.post("/subscription/cancel", response_model=SubscriptionView)
def cancel_subscription_route(
    key: CommandKey,
    ctx: ApplinkActor,
    request: Request,
    body: CancelSubscriptionRequest | None = None,
) -> SubscriptionView:
    if ctx.role != "owner":
        raise ApiError(403, "APPLINK_FORBIDDEN", "Only a business owner may cancel Pro.")
    return cancel_subscription(
        ctx.db,
        business_id=ctx.business_id,
        owner_id=ctx.user_id,
        command_key=key,
        settings=_applink_settings(request),
    )


@router.get("/reports", response_model=list[ReportPurchaseSummary])
def read_reports(ctx: ApplinkActor) -> list[ReportPurchaseSummary]:
    return list_purchases(ctx.db, ctx.business_id)


@router.get("/reports/{evaluation_id}", response_model=ReportPurchaseView)
def read_report(evaluation_id: UUID, ctx: ApplinkActor, request: Request) -> ReportPurchaseView:
    return read_purchase(
        ctx.db,
        ctx.business_id,
        evaluation_id,
        owner=ctx.role == "owner",
        settings=_applink_settings(request),
    )


@router.get(
    "/reports/{evaluation_id}/pdf",
    response_class=Response,
    responses={
        "200": {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def download_report(evaluation_id: UUID, ctx: ApplinkActor) -> Response:
    return Response(
        paid_report(ctx.db, ctx.business_id, evaluation_id),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="decision-report-{evaluation_id}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/charges", response_model=ChargeView, status_code=201)
def create_charge(
    body: ChargeStartRequest,
    key: CommandKey,
    ctx: SignupOwner,
    engine: Database,
    request: Request,
) -> ChargeView:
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
    ctx: SignupOwner,
    engine: Database,
    request: Request,
) -> ChargeView:
    return confirm_caas_charge(
        engine,
        business_id=ctx.business_id,
        user_id=ctx.user_id,
        charge_id=charge_id,
        command_key=key,
        body=body,
        settings=_applink_settings(request),
        client=_applink_client(request),
    )


@router.get("/charges/{charge_id}", response_model=ChargeView)
def read_charge(charge_id: str, ctx: ApplinkActor) -> ChargeView:
    return get_caas_charge(ctx.db, business_id=ctx.business_id, charge_id=charge_id)


@router.post(
    "/alerts/sms",
    response_model=SmsAlertResultView,
    responses={502: {"model": ErrorEnvelope}},
)
def send_sms_alert(
    body: SmsAlertRequest,
    key: CommandKey,
    caller: AlertManager,
    engine: Database,
    request: Request,
) -> SmsAlertResultView:
    if not allows_direct_sms(_applink_settings(request).sms_send_url):
        raise ApiError(
            409,
            "APPLINK_UNAVAILABLE",
            "Direct SMS is not configured for an approved endpoint.",
        )
    return send_reserve_breach_alert(
        engine,
        business_id=caller.business_id,
        user_id=caller.user_id,
        command_key=key,
        message=body.message,
        client=_applink_client(request),
    )


@router.get("/alerts/sms/commands", response_model=list[SmsCommandView])
def read_unresolved_sms_commands(caller: AlertManager, engine: Database) -> list[SmsCommandView]:
    return list_unresolved_sms_commands(
        engine, business_id=caller.business_id, user_id=caller.user_id
    )
