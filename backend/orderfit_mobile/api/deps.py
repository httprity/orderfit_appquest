from collections.abc import Iterator
from dataclasses import dataclass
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
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> bytes:
    if (
        credentials is None
        or len(credentials.credentials) != 43
        or not credentials.credentials.isascii()
    ):
        raise ApiError(
            401, "SESSION_INVALID", "Sign in to continue.", {"WWW-Authenticate": "Bearer"}
        )
    return token_digest(credentials.credentials)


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
