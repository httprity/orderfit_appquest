import logging

import pytest
from httpx import ASGITransport, AsyncClient

from orderfit_mobile.api.main import create_app
from orderfit_mobile.applink.callback_auth import install_log_redaction
from orderfit_mobile.config import Settings


def test_access_log_strips_private_query_values_and_callback_tokens(caplog):
    install_log_redaction()
    logger = logging.getLogger("uvicorn.access")
    line = '%s - "%s %s HTTP/%s" %d'
    with caplog.at_level(logging.INFO, logger=logger.name):
        logger.info(line, "localhost", "GET", "/api/v1/orders?q=Private%20Buyer", "1.1", 200)
        path = f"/applink/callback/{'a' * 64}?private=1"
        logger.info(line, "localhost", "POST", path, "1.1", 200)
    assert "/api/v1/orders HTTP/" in caplog.text
    assert "/applink/callback/<redacted> HTTP/" in caplog.text
    assert "Private%20Buyer" not in caplog.text
    assert "private=1" not in caplog.text


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_liveness_and_readiness_without_database(monkeypatch):
    monkeypatch.delenv("ORDERFIT_MOBILE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "legacy-url-must-be-ignored")

    app = create_app()
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        readiness = await client.get("/ready")
        assert readiness.status_code == 503
        assert readiness.json() == {"status": "unavailable"}


def test_runtime_url_fallback_and_precedence(monkeypatch):
    standard = "postgresql+psycopg://runtime@pooler/orderfit_mobile"
    explicit = "postgresql+psycopg://runtime@direct/orderfit_mobile"
    monkeypatch.delenv("ORDERFIT_MOBILE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", standard)
    assert Settings().database_url.get_secret_value() == standard
    monkeypatch.setenv("ORDERFIT_MOBILE_DATABASE_URL", explicit)
    assert Settings().database_url.get_secret_value() == explicit


@pytest.mark.anyio
@pytest.mark.parametrize("target", ["orderfit", "orderfit_mobile?dbname=orderfit"])
async def test_unrelated_platform_database_never_gets_an_engine(monkeypatch, target):
    monkeypatch.delenv("ORDERFIT_MOBILE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"postgresql+psycopg://runtime@db/{target}")
    app = create_app()
    async with app.router.lifespan_context(app):
        assert app.state.engine is None


def test_neon_requires_verified_tls(monkeypatch):
    url = "postgresql+psycopg://runtime:private@ep-example.neon.tech/orderfit_mobile"
    monkeypatch.setenv("ORDERFIT_MOBILE_DATABASE_URL", url + "?sslmode=require")
    with pytest.raises(ValueError, match="sslmode=verify-full"):
        Settings()
    monkeypatch.setenv("ORDERFIT_MOBILE_DATABASE_URL", url + "?sslmode=verify-full")
    assert "sslmode=verify-full" in Settings().database_url.get_secret_value()


@pytest.mark.anyio
async def test_render_hides_docs_and_allows_configured_cors_preflight(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("ALLOWED_ORIGINS", '["http://localhost:8081"]')

    app = create_app()
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        assert (await client.get("/docs")).status_code == 404
        assert (await client.get("/openapi.json")).status_code == 404
        preflight = await client.options(
            "/health",
            headers={
                "Origin": "http://localhost:8081",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == "http://localhost:8081"


@pytest.mark.anyio
async def test_database_failure_is_sanitized():
    app = create_app(
        Settings(
            database_url="postgresql+psycopg://mobile_runtime:secret@127.0.0.1:1/orderfit_mobile"
        )
    )
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        readiness = await client.get("/ready")
        assert readiness.status_code == 503
        assert readiness.json() == {"status": "unavailable"}
        assert (await client.get("/health")).status_code == 200
