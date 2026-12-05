from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.contracts import ErrorResponse, HealthResponse
from e2e_tests.conftest import E2EPaths, run_alembic_cli
from e2e_tests.helpers import (
    EXPECTED_CORE_TABLES,
    EXPECTED_POSITION_INDEXES,
    create_profile_and_entity,
    inspect_sqlite_schema,
)


@pytest.mark.tier1
def test_alembic_upgrade_head_creates_all_12_tables_and_indexes(
    e2e_paths: E2EPaths,
    e2e_api_key: str,
) -> None:
    run_alembic_cli(["upgrade", "head"], e2e_paths, e2e_api_key)
    snapshot = inspect_sqlite_schema(e2e_paths.db_path)

    missing_tables = EXPECTED_CORE_TABLES - snapshot.tables
    assert not missing_tables, f"Missing expected core tables: {missing_tables}"
    assert "alembic_version" in snapshot.tables

    missing_indexes = EXPECTED_POSITION_INDEXES - snapshot.indexes
    assert not missing_indexes, f"Missing expected position indexes: {missing_indexes}"
    assert "entity_profiles" in snapshot.tracked_entities_fk_tables
    assert "position_sources" in snapshot.tracked_entities_fk_tables


@pytest.mark.tier1
async def test_health_endpoint_reports_ok_wal_db_disk_providers_and_metrics(
    api_client: httpx.AsyncClient,
) -> None:
    resp = await api_client.get("/api/v1/health")
    assert resp.status_code == 200

    health = HealthResponse.model_validate(resp.json())
    assert health.status == "ok"
    assert health.version
    assert health.timestamp.tzinfo is not None
    assert health.database.status == "ok"
    assert health.database.db_size_bytes is not None
    assert health.database.db_size_bytes > 0
    assert isinstance(health.providers, list)
    assert health.disk is not None
    assert health.disk.total_bytes >= health.disk.free_bytes >= 0
    assert health.metrics is not None


@pytest.mark.tier1
async def test_sqlite_wal_mode_and_foreign_keys_active_at_runtime(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(api_client, entity_name="WAL Probe Unit")
    assert entity.id

    snapshot = inspect_sqlite_schema(live_server.paths.db_path)
    assert snapshot.journal_mode == "wal"

    # Runtime FK integrity: creating an entity with an unknown profile_id must be rejected.
    bad_entity_resp = await api_client.post(
        "/api/v1/entities",
        json={
            "name": "Orphan Entity",
            "profile_id": "prof_nonexistent_fk_check",
            "source_id": "src_fk_check",
            "is_active": True,
        },
    )
    assert bad_entity_resp.status_code in {404, 422}
    ErrorResponse.model_validate(bad_entity_resp.json())


@pytest.mark.tier1
def test_structured_logging_auto_creates_logs_dir_and_writes_entries(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    sync_client_factory: Any,
) -> None:
    assert not migrated_paths.logs_dir.exists()

    with sync_client_factory(migrated_paths, e2e_api_key) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        bad = client.post("/api/v1/ingest/position", json={})
        assert bad.status_code == 401

    assert migrated_paths.logs_dir.is_dir()
    log_files = [p for p in migrated_paths.logs_dir.iterdir() if p.is_file()]
    assert log_files, f"Expected at least one log file in {migrated_paths.logs_dir}"
    combined_logs = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in log_files)
    assert combined_logs.strip()
    today_utc = datetime.now(tz=UTC).strftime("%Y-%m-%d")
    assert today_utc in combined_logs


@pytest.mark.tier1
async def test_cors_allows_configured_local_origin_and_env_overrides(
    migrated_paths: E2EPaths,
    e2e_api_key: str,
    server_factory: Any,
) -> None:
    allowed_origin = "http://127.0.0.1:5173"
    async with server_factory(
        migrated_paths,
        e2e_api_key,
        stale_threshold_sec=25,
        cors_origins=[allowed_origin],
    ) as srv:
        assert srv.settings.stale_threshold_sec == 25
        async with httpx.AsyncClient(base_url=srv.base_url, timeout=5.0) as client:
            preflight = await client.options(
                "/api/v1/health",
                headers={
                    "Origin": allowed_origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert preflight.status_code in {200, 204}
            assert preflight.headers.get("access-control-allow-origin") == allowed_origin

            get_resp = await client.get(
                "/api/v1/health",
                headers={"Origin": allowed_origin},
            )
            assert get_resp.status_code == 200
            assert get_resp.headers.get("access-control-allow-origin") == allowed_origin

            settings_resp = await client.get("/api/v1/settings")
            assert settings_resp.status_code == 200
            assert settings_resp.json()["stale_threshold_sec"] == 25


@pytest.mark.tier1
def test_alembic_downgrade_base_and_reupgrade_round_trip(
    e2e_paths: E2EPaths,
    e2e_api_key: str,
) -> None:
    run_alembic_cli(["upgrade", "head"], e2e_paths, e2e_api_key)
    upgraded = inspect_sqlite_schema(e2e_paths.db_path)
    assert EXPECTED_CORE_TABLES <= upgraded.tables

    run_alembic_cli(["downgrade", "base"], e2e_paths, e2e_api_key)
    downgraded = inspect_sqlite_schema(e2e_paths.db_path)
    assert not (EXPECTED_CORE_TABLES & downgraded.tables)

    run_alembic_cli(["upgrade", "head"], e2e_paths, e2e_api_key)
    reupgraded = inspect_sqlite_schema(e2e_paths.db_path)
    assert EXPECTED_CORE_TABLES <= reupgraded.tables
    assert EXPECTED_POSITION_INDEXES <= reupgraded.indexes


@pytest.mark.tier2
def test_health_reports_degraded_when_db_is_unmigrated_or_corrupted(
    e2e_paths: E2EPaths,
    e2e_api_key: str,
    sync_client_factory: Any,
) -> None:
    e2e_paths.db_path.parent.mkdir(parents=True, exist_ok=True)
    # Create an unmigrated empty SQLite database with zero core tables.
    sqlite3.connect(e2e_paths.db_path).close()

    with sync_client_factory(e2e_paths, e2e_api_key) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        health = HealthResponse.model_validate(resp.json())
        assert health.status == "degraded"
        assert health.database.status == "degraded"

    # Also verify a corrupted non-SQLite file reports degraded without 500 traceback.
    corrupt_paths = E2EPaths(
        data_dir=e2e_paths.data_dir / "corrupt",
        db_path=e2e_paths.data_dir / "corrupt" / "db" / "bad.db",
        logs_dir=e2e_paths.data_dir / "corrupt" / "logs",
        maps_dir=e2e_paths.data_dir / "corrupt" / "maps",
        backups_dir=e2e_paths.data_dir / "corrupt" / "backups",
    )
    corrupt_paths.db_path.parent.mkdir(parents=True, exist_ok=True)
    corrupt_paths.db_path.write_bytes(b"corrupted-not-a-sqlite-header")
    with sync_client_factory(corrupt_paths, e2e_api_key) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        health = HealthResponse.model_validate(resp.json())
        assert health.status == "degraded"
        assert health.database.status == "degraded"


@pytest.mark.tier2
async def test_cors_blocks_unlisted_origin(
    api_client: httpx.AsyncClient,
) -> None:
    untrusted_origin = "https://untrusted.example"
    resp = await api_client.get(
        "/api/v1/health",
        headers={"Origin": untrusted_origin},
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") != untrusted_origin


@pytest.mark.tier2
async def test_unknown_route_and_method_not_allowed_do_not_leak_tracebacks(
    api_client: httpx.AsyncClient,
) -> None:
    missing_resp = await api_client.get("/api/v1/does-not-exist")
    assert missing_resp.status_code == 404
    missing_text = missing_resp.text
    assert "Traceback (most recent call last)" not in missing_text
    assert "site-packages" not in missing_text

    method_resp = await api_client.delete("/api/v1/health")
    assert method_resp.status_code == 405
    assert "Traceback (most recent call last)" not in method_resp.text


@pytest.mark.tier2
def test_settings_rejects_invalid_startup_values(
    e2e_paths: E2EPaths,
    e2e_api_key: str,
) -> None:
    from app.config import Settings  # lazy for collect-only safety

    invalid_cases: list[dict[str, Any]] = [
        {"stale_threshold_sec": 0},
        {"stale_threshold_sec": -5},
        {"port": -1},
        {"port": 70000},
        {"dedup_cache_size": 0},
        {"stale_watchdog_interval_sec": 0.0},
    ]
    for override in invalid_cases:
        with pytest.raises(ValidationError):
            Settings(
                data_dir=e2e_paths.data_dir,
                db_path=e2e_paths.db_path,
                logs_dir=e2e_paths.logs_dir,
                maps_dir=e2e_paths.maps_dir,
                backups_dir=e2e_paths.backups_dir,
                ingest_api_key=e2e_api_key,
                **override,
            )


@pytest.mark.tier2
async def test_ingest_api_key_is_never_leaked_in_logs_health_or_errors(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    secret = live_server.api_key
    unauth = await api_client.post(
        "/api/v1/ingest/position",
        headers={"X-API-Key": f"{secret}-wrong"},
        json={},
    )
    assert unauth.status_code == 401
    ErrorResponse.model_validate(unauth.json())
    assert secret not in unauth.text

    health = await api_client.get("/api/v1/health")
    assert health.status_code == 200
    assert secret not in health.text

    _, entity = await create_profile_and_entity(api_client, entity_name="Secret Audit Unit")
    ok = await api_client.post(
        "/api/v1/ingest/position",
        headers=live_server.auth_headers,
        json={
            "schema_version": "1.0",
            "entity_id": entity.id,
            "source_id": entity.source_id,
            "timestamp": datetime.now(tz=UTC).isoformat().replace("+00:00", "Z"),
            "crs": "EPSG:4326",
            "position": {"latitude": 30.0, "longitude": 31.0},
        },
    )
    assert ok.status_code == 200
    assert secret not in ok.text

    for log_file in live_server.paths.logs_dir.iterdir():
        if log_file.is_file():
            content = log_file.read_text(encoding="utf-8", errors="replace")
            assert secret not in content, f"API key leaked into log file {log_file}"


@pytest.mark.tier2
async def test_malformed_json_body_returns_422_without_traceback_or_log_crash(
    live_server: Any,
    api_client: httpx.AsyncClient,
) -> None:
    bad_resp = await api_client.post(
        "/api/v1/ingest/position",
        headers={**live_server.auth_headers, "Content-Type": "application/json"},
        content=b"{malformed-json",
    )
    assert bad_resp.status_code == 422
    ErrorResponse.model_validate(bad_resp.json())
    assert "Traceback (most recent call last)" not in bad_resp.text

    health_resp = await api_client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert HealthResponse.model_validate(health_resp.json()).status == "ok"
