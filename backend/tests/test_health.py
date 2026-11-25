import pytest
from httpx import ASGITransport, AsyncClient

from orderfit_mobile.api.main import create_app
from orderfit_mobile.config import Settings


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


@pytest.mark.anyio
async def test_database_failure_is_sanitized():
    app = create_app(
        Settings(database_url="postgresql+psycopg://mobile_runtime:secret@127.0.0.1:1/test")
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
