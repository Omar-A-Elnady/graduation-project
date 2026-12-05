from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_navigation_direct_line_route(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "nav_test.db")
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/navigation/route",
            json={
                "profile_mode": "ground_robot",
                "default_speed_mps": 2.0,
                "waypoints": [
                    {"latitude": 30.0444, "longitude": 31.2357},
                    {"latitude": 30.0454, "longitude": 31.2357},
                ],
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total_distance_m"] > 100.0
        assert data["estimated_duration_sec"] > 50.0
        assert data["geometry"]["type"] == "LineString"
