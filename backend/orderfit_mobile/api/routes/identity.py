import hmac
from hashlib import sha256

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from orderfit_mobile.api.deps import BearerDigest, Database, SignedIn
from orderfit_mobile.contracts.identity import (
    MobileSession,
    SessionView,
    SignIn,
    SignUp,
    StepUpRequest,
    StepUpView,
    WebSession,
)
from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import session_view, signin, signup, step_up, token_digest

router = APIRouter(prefix="/auth", tags=["identity"])
SESSION_TTL_SECONDS = 8 * 60 * 60


def _session_cookie_name(request: Request) -> str:
    if request.app.state.settings.web_session_secure:
        return "__Host-orderfit_session"
    return "orderfit_session"


def _web_csrf_token(request: Request, token: str) -> str:
    key = request.app.state.settings.web_session_csrf_key
    if key is None:
        raise ApiError(503, "WEB_SESSION_UNAVAILABLE", "Browser sign-in is unavailable.")
    return hmac.new(
        bytes.fromhex(key.get_secret_value()),
        b"orderfit-web-csrf:" + token.encode("ascii"),
        sha256,
    ).hexdigest()


def _require_web_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin or origin not in request.app.state.settings.cors_origins:
        raise ApiError(403, "ORIGIN_INVALID", "This request could not be verified.")
    if request.app.state.settings.web_session_csrf_key is None:
        raise ApiError(503, "WEB_SESSION_UNAVAILABLE", "Browser sign-in is unavailable.")


@router.post("/mobile/signup", response_model=SessionView, status_code=201)
def mobile_signup(body: SignUp, request: Request, engine: Database) -> SessionView:
    peer = request.client.host if request.client else "unknown"
    return signup(engine, body, peer)


@router.post("/mobile/signin", response_model=MobileSession)
def mobile_signin(body: SignIn, request: Request, engine: Database) -> MobileSession:
    peer = request.client.host if request.client else "unknown"
    return signin(engine, body, peer)


@router.post(
    "/web/signin",
    response_model=WebSession,
    openapi_extra={
        "parameters": [
            {"name": "Origin", "in": "header", "required": True, "schema": {"type": "string"}}
        ]
    },
)
def web_signin(body: SignIn, request: Request, response: Response, engine: Database) -> WebSession:
    _require_web_origin(request)
    result = signin(engine, body, request.client.host if request.client else "unknown")
    settings = request.app.state.settings
    csrf = _web_csrf_token(request, result.token)
    response.set_cookie(
        _session_cookie_name(request),
        result.token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=settings.web_session_secure,
        samesite="none" if settings.web_session_secure else "lax",
        path="/",
    )
    return WebSession(session=result.session, csrf_token=csrf)


@router.get(
    "/web/session",
    response_model=WebSession,
    openapi_extra={"security": [{"webSessionCookie": []}]},
)
def web_session(request: Request, session: SignedIn) -> WebSession:
    token = request.cookies.get(_session_cookie_name(request))
    if not token:
        raise ApiError(401, "SESSION_INVALID", "Sign in to continue.")
    return WebSession(
        session=session_view(session.db, session.user_id),
        csrf_token=_web_csrf_token(request, token),
    )


@router.post(
    "/web/signout",
    status_code=204,
    openapi_extra={
        "security": [{"webSessionCookie": []}],
        "parameters": [
            {
                "name": "X-CSRF-Token",
                "in": "header",
                "required": True,
                "schema": {"type": "string"},
            }
        ],
    },
)
def web_signout(request: Request, response: Response, session: SignedIn) -> Response:
    token = request.cookies.get(_session_cookie_name(request))
    if not token:
        raise ApiError(401, "SESSION_INVALID", "Sign in to continue.")
    session.db.execute(
        text("DELETE FROM mobile.session WHERE token_digest = :digest"),
        {"digest": token_digest(token)},
    )
    response.delete_cookie(
        _session_cookie_name(request),
        path="/",
        secure=request.app.state.settings.web_session_secure,
        httponly=True,
        samesite="none" if request.app.state.settings.web_session_secure else "lax",
    )
    response.status_code = 204
    return response


@router.get("/me", response_model=SessionView)
def me(session: SignedIn) -> SessionView:
    return session_view(session.db, session.user_id)


@router.post("/signout", status_code=204)
def signout(digest: BearerDigest, engine: Database) -> Response:
    with engine.begin() as db:
        db.execute(
            text("DELETE FROM mobile.session WHERE token_digest = :digest"),
            {
                "digest": digest,
            },
        )
    return Response(status_code=204)


@router.post("/step-up", response_model=StepUpView, status_code=201)
def create_step_up(body: StepUpRequest, digest: BearerDigest, engine: Database) -> StepUpView:
    return step_up(engine, digest, body)
