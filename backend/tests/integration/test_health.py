from __future__ import annotations

from httpx import ASGITransport, AsyncClient

from app.contracts import HealthResponse
from app.main import create_app


async def test_get_health_returns_valid_contract_payload() -> None:
    application = create_app()
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    health = HealthResponse.model_validate(response.json())
    assert health.status == "ok"
    assert health.database.status == "not_initialized"
    assert health.database.db_size_bytes is None
    assert health.providers == []
