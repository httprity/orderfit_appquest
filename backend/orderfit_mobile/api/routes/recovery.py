from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response
from sqlalchemy import text

from orderfit_mobile.api.deps import BearerDigest, Database, SignedIn
from orderfit_mobile.contracts.recovery import (
    AccountMailAccepted,
    EmailVerification,
    LinkConfirmation,
    ResetConfirmation,
    ResetRequest,
    VerificationRequest,
)
from orderfit_mobile.errors import ErrorEnvelope
from orderfit_mobile.services import recovery

router = APIRouter(prefix="/auth", tags=["identity"])
Command = Annotated[UUID, Header(alias="Idempotency-Key")]
LINK_ERRORS = {400: {"model": ErrorEnvelope}}


def _peer(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/email-verification", response_model=EmailVerification)
def verification_status(session: SignedIn) -> EmailVerification:
    verified = session.db.scalar(
        text("""
        SELECT email_verified_at IS NOT NULL FROM mobile.app_user WHERE id = :user
    """),
        {"user": session.user_id},
    )
    return EmailVerification(verified=bool(verified))


@router.post("/email-verification/request", response_model=AccountMailAccepted, status_code=202)
def request_verification(
    body: VerificationRequest,
    request: Request,
    engine: Database,
    session: BearerDigest,
    command: Command,
) -> AccountMailAccepted:
    recovery.request_verification(
        engine, request.app.state.account_mail_settings, body, command, session, _peer(request)
    )
    return AccountMailAccepted()


@router.post("/email-verification/confirm", status_code=204, responses=LINK_ERRORS)
def confirm_verification(
    body: LinkConfirmation,
    request: Request,
    engine: Database,
    session: BearerDigest,
    command: Command,
) -> Response:
    recovery.verify_email(
        engine,
        request.app.state.account_mail_settings,
        body.token.get_secret_value(),
        command,
        session,
        _peer(request),
    )
    return Response(status_code=204)


@router.post("/password-reset/request", response_model=AccountMailAccepted, status_code=202)
def request_password_reset(
    body: ResetRequest,
    request: Request,
    engine: Database,
    command: Command,
) -> AccountMailAccepted:
    recovery.request_password_reset(
        engine, request.app.state.account_mail_settings, body, command, _peer(request)
    )
    return AccountMailAccepted()


@router.post("/password-reset/confirm", status_code=204, responses=LINK_ERRORS)
def confirm_password_reset(
    body: ResetConfirmation,
    request: Request,
    engine: Database,
    command: Command,
) -> Response:
    recovery.reset_password(
        engine, request.app.state.account_mail_settings, body, command, _peer(request)
    )
    return Response(status_code=204)
