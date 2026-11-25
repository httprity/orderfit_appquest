from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from orderfit_mobile.config import Settings


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        config = settings if settings is not None else Settings()
        engine = None
        if config.database_url is not None:
            engine = create_engine(
                config.database_url.get_secret_value(),
                connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"},
                pool_timeout=2,
                hide_parameters=True,
            )
        app.state.engine = engine
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(title="OrderFit Mobile API", version="0.1.0", lifespan=lifespan)

    @app.get("/health", response_model=Liveness)
    def health() -> Liveness:
        return Liveness()

    @app.get("/ready", response_model=Readiness, responses={503: {"model": Readiness}})
    def ready(request: Request) -> Readiness | JSONResponse:
        engine = request.app.state.engine
        if engine is not None:
            try:
                with engine.connect() as connection:
                    connection.execute(text("SELECT 1"))
                return Readiness(status="ready")
            except SQLAlchemyError:
                pass
        body = Readiness(status="unavailable")
        return JSONResponse(status_code=503, content=body.model_dump())

    return app


app = create_app()
