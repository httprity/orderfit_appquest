import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from orderfit_mobile.api.main import create_app
from orderfit_mobile.config import Settings


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_liveness_and_readiness_without_database(monkeypatch):
    monkeypatch.delenv("ORDERFIT_MOBILE_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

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
    with pytest.raises(ValidationError, match="sslmode=verify-full") as error:
        Settings()
    assert "private" not in str(error.value)
    monkeypatch.setenv("ORDERFIT_MOBILE_DATABASE_URL", url + "?sslmode=verify-full")
    assert Settings().database_url is not None


@pytest.mark.anyio
async def test_render_docs_and_preflight(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("ORDERFIT_MOBILE_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("ORDERFIT_MOBILE_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("ALLOWED_ORIGINS", '["http://localhost:8081"]')
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert (await client.get(path)).status_code == 404
        headers = {"Origin": "http://localhost:8081", "Access-Control-Request-Method": "GET"}
        preflight = await client.options("/health", headers=headers)
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == headers["Origin"]
        headers["Origin"] = "https://unlisted.invalid"
        denied = await client.options("/health", headers=headers)
        assert denied.status_code == 400
        assert "access-control-allow-origin" not in denied.headers
    monkeypatch.delenv("RENDER")
    assert create_app().openapi_url == "/openapi.json"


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


@pytest.mark.anyio
async def test_mobile_origin_setting_keeps_authenticated_write_preflight(monkeypatch):
    origin = "https://mobile.example"
    monkeypatch.setenv("ORDERFIT_MOBILE_CORS_ORIGINS", '["https://mobile.example"]')
    monkeypatch.setenv("ALLOWED_ORIGINS", '["https://unused.example"]')
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.options("/api/v1/orders", headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type, Idempotency-Key",
        })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
