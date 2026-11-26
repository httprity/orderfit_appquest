from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from orderfit_mobile.api.routes import bundles, cash_settings, evaluations, identity, orders
from orderfit_mobile.config import Settings
from orderfit_mobile.errors import ApiError, ErrorEnvelope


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
    errors = {status: {"model": ErrorEnvelope} for status in (401, 403, 404, 409, 422, 429, 503)}
    app.include_router(identity.router, prefix="/api/v1", responses=errors)
    app.include_router(cash_settings.router, prefix="/api/v1", responses=errors)
    app.include_router(orders.router, prefix="/api/v1", responses=errors)
    app.include_router(evaluations.router, prefix="/api/v1", responses=errors)
    app.include_router(bundles.router, prefix="/api/v1", responses=errors)

    @app.middleware("http")
    async def private_api(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    if config.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
            expose_headers=["Retry-After"],
        )

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, error: ApiError) -> JSONResponse:
        body = ErrorEnvelope(error=error.detail)
        return JSONResponse(
            status_code=error.status, content=body.model_dump(), headers=error.headers
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _error: RequestValidationError) -> JSONResponse:
        return await api_error(request, ApiError(422, "INVALID_INPUT", "Invalid request fields."))

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, _error: SQLAlchemyError) -> JSONResponse:
        return await api_error(
            request,
            ApiError(503, "DATABASE_UNAVAILABLE", "The service is temporarily unavailable."),
        )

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
