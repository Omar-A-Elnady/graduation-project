from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_entities_api_and_websocket_live(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "api_test.db")
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200

        created = client.post(
            "/api/v1/entities",
            json={
                "id": "ent_rover_1",
                "name": "Rover 1",
                "profile_id": "prof_robot",
                "entity_type": "robot",
                "capabilities": [{"field_id": "battery_pct", "unit": "%"}],
            },
        )
        assert created.status_code == 201
        assert created.json()["id"] == "ent_rover_1"

        listed = client.get("/api/v1/entities")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        detail = client.get("/api/v1/entities/ent_rover_1")
        assert detail.status_code == 200
        assert detail.json()["capabilities"][0]["field_id"] == "battery_pct"

        with client.websocket_connect("/ws/v1/live") as ws:
            assert ws is not None
