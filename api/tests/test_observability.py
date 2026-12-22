import logging

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from opendpp.observability import install_observability


async def test_metrics_hide_raw_urls_and_tokens(tmp_path, monkeypatch, caplog):
    token = tmp_path / "metrics_token"
    token.write_text("test-metrics-secret")
    monkeypatch.setenv("METRICS_TOKEN_FILE", str(token))
    app = FastAPI()

    @app.get("/records/{record_id}")
    async def record(record_id: str):
        return {"ok": True}

    @app.get("/failure")
    async def failure():
        raise ValueError("never-log-secret-value")

    install_observability(app)
    caplog.set_level(logging.INFO, logger="opendpp.requests")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        result = await client.get(
            "/records/private-record?code=secret", headers={"cookie": "session=secret"}
        )
        assert len(result.headers["x-request-id"]) == 32
        error = await client.get("/failure")
        assert error.status_code == 500
        assert error.json()["request_id"] == error.headers["x-request-id"]
        assert (await client.get("/internal/metrics")).status_code == 401
        metrics = await client.get(
            "/internal/metrics", headers={"authorization": "Bearer test-metrics-secret"}
        )
        assert metrics.status_code == 200
        assert 'route="/records/{record_id}"' in metrics.text
        assert 'status="500"' in metrics.text
        assert "private-record" not in metrics.text
        assert "never-log-secret-value" not in error.text
    assert "private-record" not in caplog.text
    assert "never-log-secret-value" not in caplog.text
    assert "code=secret" not in caplog.text
    assert "session=secret" not in caplog.text

async def test_readiness_reports_database_failure():
    from unittest.mock import AsyncMock

    from opendpp.db import get_session

    app = FastAPI()
    session = AsyncMock()

    async def database():
        yield session

    app.dependency_overrides[get_session] = database
    install_observability(app)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/readyz")).json() == {"status": "ready"}
        session.execute.side_effect = RuntimeError("secret-database-url")
        result = await client.get("/readyz")
        assert result.status_code == 503
        assert "secret-database-url" not in result.text
