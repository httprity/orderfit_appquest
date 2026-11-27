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
)
from orderfit_mobile.services.identity import session_view, signin, signup, step_up

router = APIRouter(prefix="/auth", tags=["identity"])


@router.post("/mobile/signup", response_model=SessionView, status_code=201)
def mobile_signup(body: SignUp, request: Request, engine: Database) -> SessionView:
    peer = request.client.host if request.client else "unknown"
    return signup(engine, body, peer)


@router.post("/mobile/signin", response_model=MobileSession)
def mobile_signin(body: SignIn, request: Request, engine: Database) -> MobileSession:
    peer = request.client.host if request.client else "unknown"
    return signin(engine, body, peer)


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
