from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import create_app


def _secured_settings() -> Settings:
    return Settings(
        _env_file=None,
        ingest_api_key="device-ingest-secret",
        local_auth_enabled=True,
        ui_passcode="test-pass-1234",
        session_secret="test-session-signing-secret-xyz",
    )


def test_passcode_login_protects_http_and_ws_while_device_uses_api_key(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "auth_test.db", settings=_secured_settings())

    with TestClient(app) as client:
        # Unauthenticated status check
        status_res = client.get("/api/v1/auth/status")
        assert status_res.status_code == 200
        assert status_res.json() == {
            "auth_enabled": True,
            "authenticated": False,
            "local_bypass": False,
        }

        # Protected HTTP endpoints reject unauthenticated callers
        assert client.get("/api/v1/entities").status_code == 401
        assert client.get("/api/v1/sessions").status_code == 401
        assert client.get("/api/v1/maps").status_code == 401
        assert (
            client.post(
                "/api/v1/navigation/route",
                json={
                    "waypoints": [
                        {"latitude": 29.0, "longitude": 31.0},
                        {"latitude": 29.1, "longitude": 31.1},
                    ]
                },
            ).status_code
            == 401
        )

        # Protected WebSocket rejects unauthenticated connections
        with pytest.raises(WebSocketDisconnect) as ws_exc:
            with client.websocket_connect("/ws/v1/live"):
                pass
        assert ws_exc.value.code == 1008

        # Wrong passcode fails with 401
        bad_login = client.post("/api/v1/auth/login", json={"passcode": "wrong"})
        assert bad_login.status_code == 401

        # Valid passcode sets HttpOnly cookie and grants UI + WS access
        good_login = client.post("/api/v1/auth/login", json={"passcode": "test-pass-1234"})
        assert good_login.status_code == 200
        assert good_login.json() == {"auth_enabled": True, "authenticated": True}
        assert "tnp_session=" in (good_login.headers.get("set-cookie") or "")

        assert client.get("/api/v1/auth/status").json() == {
            "auth_enabled": True,
            "authenticated": True,
            "local_bypass": False,
        }
        assert client.get("/api/v1/entities").status_code == 200

        with client.websocket_connect("/ws/v1/live") as ws:
            assert ws is not None

        # UI cookie alone cannot spoof GPS ingestion without device X-API-Key
        ingest_without_key = client.post(
            "/api/v1/ingest/position",
            json={
                "schema_version": "1.0",
                "entity_id": "ent_pi_1",
                "source_id": "src_pi_1",
                "timestamp": datetime.now(UTC).isoformat(),
                "crs": "EPSG:4326",
                "position": {"latitude": 29.0661, "longitude": 31.0994},
            },
        )
        assert ingest_without_key.status_code == 401

        # Device with X-API-Key can register entity and ingest positions
        ent_res = client.post(
            "/api/v1/entities",
            headers={"X-API-Key": "device-ingest-secret"},
            json={"id": "ent_pi_1", "name": "Pi 1", "profile_id": "prof_pi"},
        )
        assert ent_res.status_code == 201
        ingest_with_key = client.post(
            "/api/v1/ingest/position",
            headers={"X-API-Key": "device-ingest-secret"},
            json={
                "schema_version": "1.0",
                "entity_id": "ent_pi_1",
                "source_id": "src_pi_1",
                "timestamp": datetime.now(UTC).isoformat(),
                "crs": "EPSG:4326",
                "position": {"latitude": 29.0661, "longitude": 31.0994},
            },
        )
        assert ingest_with_key.status_code == 200
        assert ingest_with_key.json()["status"] == "accepted"

        # Logout clears cookie and revokes access
        out = client.post("/api/v1/auth/logout")
        assert out.status_code == 200
        assert client.get("/api/v1/entities").status_code == 401


def test_loopback_bypass_allows_pc_without_passcode_while_blocking_lan(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        ingest_api_key="device-ingest-secret",
        local_auth_enabled=True,
        allow_loopback_without_auth=True,
        ui_passcode="test-pass-1234",
        session_secret="test-session-signing-secret-xyz",
    )
    app = create_app(db_path=tmp_path / "loopback_test.db", settings=settings)

    with TestClient(app, client=("127.0.0.1", 50000)) as pc_client:
        status_res = pc_client.get(
            "/api/v1/auth/status",
            headers={
                "host": "127.0.0.1:8000",
                "x-forwarded-for": "127.0.0.1",
                "x-forwarded-host": "localhost:5173",
            },
        )
        assert status_res.status_code == 200
        assert status_res.json() == {
            "auth_enabled": True,
            "authenticated": True,
            "local_bypass": True,
        }
        assert (
            pc_client.get(
                "/api/v1/entities",
                headers={
                    "host": "127.0.0.1:8000",
                    "x-forwarded-for": "127.0.0.1",
                    "x-forwarded-host": "127.0.0.1:5173",
                },
            ).status_code
            == 200
        )
        # Even from PC loopback, device ingestion still requires X-API-Key
        assert (
            pc_client.post(
                "/api/v1/ingest/position",
                headers={"host": "127.0.0.1:8000"},
                json={
                    "schema_version": "1.0",
                    "entity_id": "ent_pi_1",
                    "source_id": "src_pi_1",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "crs": "EPSG:4326",
                    "position": {"latitude": 29.0661, "longitude": 31.0994},
                },
            ).status_code
            == 401
        )

    # Proxied LAN client (192.168.1.50 via Vite) is rejected until passcode login
    with TestClient(app, client=("127.0.0.1", 50001)) as lan_via_proxy:
        lan_headers = {
            "host": "127.0.0.1:8000",
            "x-forwarded-for": "192.168.1.50",
            "x-forwarded-host": "192.168.1.9:5173",
        }
        assert lan_via_proxy.get("/api/v1/auth/status", headers=lan_headers).json() == {
            "auth_enabled": True,
            "authenticated": False,
            "local_bypass": False,
        }
        assert lan_via_proxy.get("/api/v1/entities", headers=lan_headers).status_code == 401
        with pytest.raises(WebSocketDisconnect) as ws_exc:
            with lan_via_proxy.websocket_connect("/ws/v1/live", headers=lan_headers):
                pass
        assert ws_exc.value.code == 1008
