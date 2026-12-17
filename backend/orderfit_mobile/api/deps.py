import hmac
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Connection, Engine, text

from orderfit_mobile.errors import ApiError
from orderfit_mobile.services.identity import authenticate, token_digest

bearer = HTTPBearer(auto_error=False)


def database(request: Request) -> Engine:
    engine = request.app.state.engine
    if engine is None:
        raise ApiError(503, "DATABASE_UNAVAILABLE", "The service is temporarily unavailable.")
    return engine


Database = Annotated[Engine, Depends(database)]


def bearer_digest(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> bytes:
    token: str | None = None
    cookie_session = False
    if credentials is not None:
        token = credentials.credentials
    else:
        cookie_name = (
            "__Host-orderfit_session"
            if request.app.state.settings.web_session_secure
            else "orderfit_session"
        )
        token = request.cookies.get(cookie_name)
        cookie_session = token is not None
    if (
        token is None
        or len(token) != 43
        or not token.isascii()
    ):
        raise ApiError(
            401, "SESSION_INVALID", "Sign in to continue.", {"WWW-Authenticate": "Bearer"}
        )
    if cookie_session:
        settings = request.app.state.settings
        key = settings.web_session_csrf_key
        if key is None:
            raise ApiError(503, "WEB_SESSION_UNAVAILABLE", "Browser sign-in is unavailable.")
        origin = request.headers.get("origin")
        if origin:
            if origin not in settings.cors_origins:
                raise ApiError(403, "ORIGIN_INVALID", "This request could not be verified.")
        elif request.headers.get("sec-fetch-site") != "same-origin":
            raise ApiError(403, "ORIGIN_INVALID", "This request could not be verified.")
        if request.method.upper() in {"POST", "PATCH", "PUT", "DELETE"}:
            if not origin and request.headers.get("sec-fetch-site") != "same-origin":
                raise ApiError(403, "CSRF_INVALID", "This request could not be verified.")
            expected = hmac.new(
                bytes.fromhex(key.get_secret_value()),
                b"orderfit-web-csrf:" + token.encode("ascii"),
                sha256,
            ).hexdigest()
            supplied = request.headers.get("x-csrf-token", "")
            if not hmac.compare_digest(expected, supplied):
                raise ApiError(403, "CSRF_INVALID", "This request could not be verified.")
        request.state.web_session_token = token
    return token_digest(token)


BearerDigest = Annotated[bytes, Depends(bearer_digest)]


@dataclass(frozen=True)
class Actor:
    db: Connection
    user_id: UUID


def actor(digest: BearerDigest, engine: Database) -> Iterator[Actor]:
    with engine.begin() as db:
        yield Actor(db=db, user_id=authenticate(db, digest))


SignedIn = Annotated[Actor, Depends(actor, scope="function")]


@dataclass(frozen=True)
class BusinessAccess:
    db: Connection
    user_id: UUID
    business_id: UUID
    role: str


def access(business_id: UUID, session: SignedIn) -> BusinessAccess:
    role = session.db.execute(
        text("""
        SELECT role, set_config('mobile.business_id', business_id::text, true)
        FROM mobile.membership WHERE user_id = :user AND business_id = :business
    """),
        {"user": session.user_id, "business": business_id},
    ).scalar_one_or_none()
    if role is None:
        raise ApiError(403, "BUSINESS_FORBIDDEN", "Business access is unavailable.")
    return BusinessAccess(session.db, session.user_id, business_id, role)


Business = Annotated[BusinessAccess, Depends(access, scope="function")]
