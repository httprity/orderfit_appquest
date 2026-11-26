from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from orderfit_mobile.config import Settings


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = None
        if config.database_url is not None:
            engine = create_engine(
                config.database_url.get_secret_value(),
                connect_args={"connect_timeout": 2},
                pool_timeout=2,
                hide_parameters=True,
            )

            @event.listens_for(engine, "begin")
            def limit_statements(connection: Connection) -> None:
                # Neon transaction pooling rejects statement_timeout in startup options.
                connection.exec_driver_sql("SET LOCAL statement_timeout = 2000")
        app.state.engine = engine
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(
        title="OrderFit Mobile API", version="0.1.0", lifespan=lifespan,
        openapi_url=None if config.on_render else "/openapi.json",
    )
    if config.allowed_origins:
        app.add_middleware(CORSMiddleware, allow_origins=config.allowed_origins)

    @app.get("/health", response_model=Liveness)
    def health() -> Liveness:
        return Liveness()

    @app.get("/ready", response_model=Readiness, responses={503: {"model": Readiness}})
    def ready(request: Request) -> Readiness | JSONResponse:
        engine = request.app.state.engine
        if engine is not None:
            try:
                with engine.connect() as connection:
                    usable = connection.scalar(text("""
                        SELECT to_regnamespace('mobile') IS NOT NULL
                            AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb)
                            AND NOT pg_has_role(current_user, datdba, 'MEMBER')
                        FROM pg_catalog.pg_roles, pg_catalog.pg_database
                        WHERE rolname = current_user AND datname = current_database()
                    """))
                if usable:
                    return Readiness(status="ready")
            except SQLAlchemyError:
                pass
        body = Readiness(status="unavailable")
        return JSONResponse(status_code=503, content=body.model_dump())

    return app


app = create_app()
