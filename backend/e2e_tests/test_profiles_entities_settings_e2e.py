from __future__ import annotations

import httpx
import pytest

from app.contracts import (
    AppSettings,
    EntityProfile,
    EntityProfileListResponse,
    ErrorResponse,
    TrackedEntity,
    TrackedEntityDetail,
    TrackedEntityListResponse,
)
from e2e_tests.helpers import create_profile_and_entity


@pytest.mark.tier1
async def test_create_and_list_entity_profiles_with_dynamic_capabilities(
    api_client: httpx.AsyncClient,
) -> None:
    payload = {
        "name": "Field Rover Profile",
        "entity_type": "robot",
        "icon_key": "rover_icon",
        "capabilities": [
            {
                "field_id": "battery_pct",
                "display_name": "Battery",
                "data_type": "number",
                "unit": "%",
                "availability": "required",
                "display_config": {
                    "widget": "gauge",
                    "min": 0.0,
                    "max": 100.0,
                    "warn_below": 15.0,
                    "decimals": 1,
                },
            },
            {
                "field_id": "nav_mode_label",
                "display_name": "Mode Label",
                "data_type": "string",
                "unit": None,
                "availability": "optional",
                "display_config": {"widget": "badge"},
            },
            {
                "field_id": "emergency_stop",
                "display_name": "E-Stop Active",
                "data_type": "boolean",
                "unit": None,
                "availability": "required",
                "display_config": {"widget": "badge"},
            },
        ],
    }
    create_resp = await api_client.post("/api/v1/profiles", json=payload)
    assert create_resp.status_code == 201
    created = EntityProfile.model_validate(create_resp.json())
    assert created.name == "Field Rover Profile"
    assert created.entity_type == "robot"
    assert [cap.field_id for cap in created.capabilities] == [
        "battery_pct",
        "nav_mode_label",
        "emergency_stop",
    ]

    list_resp = await api_client.get("/api/v1/profiles")
    assert list_resp.status_code == 200
    listed = EntityProfileListResponse.model_validate(list_resp.json())
    assert any(item.id == created.id for item in listed.items)


@pytest.mark.tier1
async def test_create_and_list_tracked_entities(
    api_client: httpx.AsyncClient,
) -> None:
    profile, entity = await create_profile_and_entity(
        api_client,
        entity_type="vehicle",
        entity_name="Logistics Truck 04",
        source_id="src_gnss_truck_04",
    )
    assert entity.profile_id == profile.id
    assert entity.source_id == "src_gnss_truck_04"
    assert entity.is_active is True
    assert entity.created_at.tzinfo is not None

    list_resp = await api_client.get("/api/v1/entities")
    assert list_resp.status_code == 200
    listed = TrackedEntityListResponse.model_validate(list_resp.json())
    assert any(item.id == entity.id for item in listed.items)


@pytest.mark.tier1
async def test_get_entity_detail_includes_profile_capabilities_and_null_latest_position(
    api_client: httpx.AsyncClient,
) -> None:
    profile, entity = await create_profile_and_entity(
        api_client,
        entity_type="robot",
        entity_name="Inspection Unit 01",
    )

    detail_resp = await api_client.get(f"/api/v1/entities/{entity.id}")
    assert detail_resp.status_code == 200
    detail = TrackedEntityDetail.model_validate(detail_resp.json())
    assert detail.entity.id == entity.id
    assert detail.profile.id == profile.id
    assert [c.field_id for c in detail.capabilities] == [c.field_id for c in profile.capabilities]
    assert detail.latest_position is None


@pytest.mark.tier1
async def test_patch_entity_updates_name_and_source_id(
    api_client: httpx.AsyncClient,
) -> None:
    _, entity = await create_profile_and_entity(
        api_client,
        entity_name="Old Name",
        source_id="src_old_01",
    )

    patch_resp = await api_client.patch(
        f"/api/v1/entities/{entity.id}",
        json={"name": "Renamed Unit", "source_id": "src_new_01"},
    )
    assert patch_resp.status_code == 200
    updated = TrackedEntity.model_validate(patch_resp.json())
    assert updated.name == "Renamed Unit"
    assert updated.source_id == "src_new_01"

    detail_resp = await api_client.get(f"/api/v1/entities/{entity.id}")
    assert detail_resp.status_code == 200
    detail = TrackedEntityDetail.model_validate(detail_resp.json())
    assert detail.entity.name == "Renamed Unit"
    assert detail.entity.source_id == "src_new_01"


@pytest.mark.tier1
async def test_delete_entity_soft_deactivates_and_is_active_filter_works(
    api_client: httpx.AsyncClient,
) -> None:
    _, active_entity = await create_profile_and_entity(api_client, entity_name="Active Unit")
    _, target_entity = await create_profile_and_entity(api_client, entity_name="Deactivated Unit")

    del_resp = await api_client.delete(f"/api/v1/entities/{target_entity.id}")
    assert del_resp.status_code == 200
    deactivated = TrackedEntity.model_validate(del_resp.json())
    assert deactivated.id == target_entity.id
    assert deactivated.is_active is False

    active_list = TrackedEntityListResponse.model_validate(
        (await api_client.get("/api/v1/entities", params={"is_active": "true"})).json()
    )
    active_ids = {item.id for item in active_list.items}
    assert active_entity.id in active_ids
    assert target_entity.id not in active_ids

    inactive_list = TrackedEntityListResponse.model_validate(
        (await api_client.get("/api/v1/entities", params={"is_active": "false"})).json()
    )
    inactive_ids = {item.id for item in inactive_list.items}
    assert target_entity.id in inactive_ids
    assert active_entity.id not in inactive_ids

    reactivate_resp = await api_client.patch(
        f"/api/v1/entities/{target_entity.id}",
        json={"is_active": True},
    )
    assert reactivate_resp.status_code == 200
    reactivated = TrackedEntity.model_validate(reactivate_resp.json())
    assert reactivated.id == target_entity.id
    assert reactivated.is_active is True

    relisted_active = TrackedEntityListResponse.model_validate(
        (await api_client.get("/api/v1/entities", params={"is_active": "true"})).json()
    )
    assert target_entity.id in {item.id for item in relisted_active.items}


@pytest.mark.tier1
async def test_get_and_patch_settings_persists_partial_updates(
    api_client: httpx.AsyncClient,
) -> None:
    get_resp = await api_client.get("/api/v1/settings")
    assert get_resp.status_code == 200
    initial = AppSettings.model_validate(get_resp.json())
    assert initial.stale_threshold_sec == 10
    assert initial.speed_unit == "mps"
    assert initial.trail_length_limit == 500
    assert initial.max_session_age_days is None

    patch_resp = await api_client.patch("/api/v1/settings", json={"speed_unit": "kmh"})
    assert patch_resp.status_code == 200
    patched = AppSettings.model_validate(patch_resp.json())
    assert patched.speed_unit == "kmh"
    assert patched.stale_threshold_sec == initial.stale_threshold_sec
    assert patched.trail_length_limit == initial.trail_length_limit

    confirm_resp = await api_client.get("/api/v1/settings")
    assert confirm_resp.status_code == 200
    assert AppSettings.model_validate(confirm_resp.json()) == patched


@pytest.mark.tier2
async def test_create_profile_rejects_display_config_min_greater_than_max(
    api_client: httpx.AsyncClient,
) -> None:
    bad_payload = {
        "name": "Invalid Range Profile",
        "entity_type": "generic",
        "icon_key": "generic_icon",
        "capabilities": [
            {
                "field_id": "temp_c",
                "display_name": "Temperature",
                "data_type": "number",
                "unit": "C",
                "availability": "optional",
                "display_config": {
                    "widget": "gauge",
                    "min": 100.0,
                    "max": 0.0,
                },
            }
        ],
    }
    bad_resp = await api_client.post("/api/v1/profiles", json=bad_payload)
    assert bad_resp.status_code == 422
    ErrorResponse.model_validate(bad_resp.json())

    # Boundary: min == max must be accepted.
    equal_payload = {
        **bad_payload,
        "name": "Equal Range Profile",
        "capabilities": [
            {
                **bad_payload["capabilities"][0],
                "display_config": {"widget": "gauge", "min": 50.0, "max": 50.0},
            }
        ],
    }
    ok_resp = await api_client.post("/api/v1/profiles", json=equal_payload)
    assert ok_resp.status_code == 201
    EntityProfile.model_validate(ok_resp.json())


@pytest.mark.tier2
async def test_create_profile_rejects_duplicate_capability_field_ids(
    api_client: httpx.AsyncClient,
) -> None:
    dup_payload = {
        "name": "Duplicate Field Profile",
        "entity_type": "asset",
        "icon_key": "asset_icon",
        "capabilities": [
            {
                "field_id": "battery_pct",
                "display_name": "Battery Primary",
                "data_type": "number",
                "unit": "%",
                "availability": "required",
            },
            {
                "field_id": "battery_pct",
                "display_name": "Battery Secondary",
                "data_type": "number",
                "unit": "%",
                "availability": "optional",
            },
        ],
    }
    resp = await api_client.post("/api/v1/profiles", json=dup_payload)
    assert resp.status_code == 422
    ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_create_entity_with_unknown_profile_returns_404(
    api_client: httpx.AsyncClient,
) -> None:
    resp = await api_client.post(
        "/api/v1/entities",
        json={
            "name": "Missing Profile Entity",
            "profile_id": "prof_does_not_exist",
            "source_id": "src_001",
            "is_active": True,
        },
    )
    assert resp.status_code == 404
    ErrorResponse.model_validate(resp.json())

    _, valid_entity = await create_profile_and_entity(
        api_client,
        entity_name="Valid Entity Missing Profile Patch",
    )
    patch_resp = await api_client.patch(
        f"/api/v1/entities/{valid_entity.id}",
        json={"profile_id": "prof_missing_999"},
    )
    assert patch_resp.status_code == 404
    ErrorResponse.model_validate(patch_resp.json())


@pytest.mark.tier2
async def test_entity_crud_on_unknown_id_returns_404(
    api_client: httpx.AsyncClient,
) -> None:
    missing_id = "ent_does_not_exist"
    for method, kwargs in [
        ("GET", {}),
        ("PATCH", {"json": {"name": "New Name"}}),
        ("DELETE", {}),
    ]:
        resp = await api_client.request(method, f"/api/v1/entities/{missing_id}", **kwargs)
        assert resp.status_code == 404, f"{method} on missing entity returned {resp.status_code}"
        ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_entity_list_pagination_and_invalid_query_bounds(
    api_client: httpx.AsyncClient,
) -> None:
    for idx in range(5):
        await create_profile_and_entity(
            api_client,
            entity_name=f"Paged Unit {idx}",
            source_id=f"src_page_{idx}",
        )

    page1_resp = await api_client.get("/api/v1/entities", params={"limit": 2, "offset": 1})
    assert page1_resp.status_code == 200
    page1 = TrackedEntityListResponse.model_validate(page1_resp.json())
    assert len(page1.items) == 2
    assert page1.pagination is not None
    assert page1.pagination.total == 5
    assert page1.pagination.limit == 2
    assert page1.pagination.offset == 1
    assert page1.pagination.has_more is True

    last_page_resp = await api_client.get("/api/v1/entities", params={"limit": 2, "offset": 4})
    assert last_page_resp.status_code == 200
    last_page = TrackedEntityListResponse.model_validate(last_page_resp.json())
    assert len(last_page.items) == 1
    assert last_page.pagination is not None
    assert last_page.pagination.has_more is False

    for bad_params in [{"limit": 0}, {"limit": 1001}, {"offset": -1}]:
        bad_resp = await api_client.get("/api/v1/entities", params=bad_params)
        assert bad_resp.status_code == 422, (
            f"Expected 422 for {bad_params}, got {bad_resp.status_code}"
        )
        ErrorResponse.model_validate(bad_resp.json())


@pytest.mark.tier2
async def test_patch_settings_rejects_invalid_bounds_bools_and_extra_fields(
    api_client: httpx.AsyncClient,
) -> None:
    invalid_updates = [
        {"stale_threshold_sec": 0},
        {"stale_threshold_sec": True},
        {"speed_unit": "mph"},
        {"trail_length_limit": -1},
        {"max_session_age_days": 0},
        {"unknown_setting": 123},
    ]
    for payload in invalid_updates:
        resp = await api_client.patch("/api/v1/settings", json=payload)
        assert resp.status_code == 422, f"Expected 422 for {payload}, got {resp.status_code}"
        ErrorResponse.model_validate(resp.json())


@pytest.mark.tier2
async def test_create_profile_and_entity_rejects_invalid_types_and_extra_fields(
    api_client: httpx.AsyncClient,
) -> None:
    invalid_profiles = [
        {
            "name": "Bad Type",
            "entity_type": "submarine",
            "icon_key": "sub",
            "capabilities": [],
        },
        {
            "name": "",
            "entity_type": "vehicle",
            "icon_key": "car",
            "capabilities": [],
        },
        {
            "name": "Extra Key",
            "entity_type": "vehicle",
            "icon_key": "car",
            "capabilities": [],
            "unexpected": True,
        },
    ]
    for payload in invalid_profiles:
        resp = await api_client.post("/api/v1/profiles", json=payload)
        assert resp.status_code == 422, f"Expected 422 for profile {payload}"
        ErrorResponse.model_validate(resp.json())

    profile, _ = await create_profile_and_entity(api_client)
    invalid_entities = [
        {"name": "", "profile_id": profile.id, "source_id": "src_x"},
        {"name": "Valid", "profile_id": profile.id, "source_id": "", "is_active": True},
        {
            "name": "Extra",
            "profile_id": profile.id,
            "source_id": "src_x",
            "extra_field": "forbidden",
        },
    ]
    for payload in invalid_entities:
        resp = await api_client.post("/api/v1/entities", json=payload)
        assert resp.status_code == 422, f"Expected 422 for entity {payload}"
        ErrorResponse.model_validate(resp.json())
