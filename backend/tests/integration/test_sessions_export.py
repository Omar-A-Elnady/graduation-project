from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_session_lifecycle_and_gpx_geojson_export(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "sess_test.db")
    with TestClient(app) as client:
        client.post(
            "/api/v1/entities",
            json={"id": "ent_1", "name": "Unit-1", "profile_id": "prof_1"},
        )
        res = client.post(
            "/api/v1/sessions",
            json={"id": "ses_1", "entity_id": "ent_1", "name": "Field Run 1"},
        )
        assert res.status_code == 201

        gpx = client.get("/api/v1/sessions/ses_1/export?format=gpx")
        assert gpx.status_code == 200
        assert "<gpx" in gpx.text

        geo = client.get("/api/v1/sessions/ses_1/export?format=geojson")
        assert geo.status_code == 200
        assert json.loads(geo.text)["type"] == "FeatureCollection"

        stopped = client.post("/api/v1/sessions/ses_1/stop")
        assert stopped.status_code == 200
        assert stopped.json()["status"] == "COMPLETED"
