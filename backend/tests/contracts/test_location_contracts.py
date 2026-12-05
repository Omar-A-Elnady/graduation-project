from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.contracts import LocationUpdate

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def test_vehicle_fixture_validates_without_zero_coercion() -> None:
    payload = _load_fixture("vehicle.json")
    update = LocationUpdate.model_validate(payload)

    assert update.schema_version == "1.0"
    assert update.message_id == "msg_veh_8821"
    assert update.entity_id == "ent_truck_04"
    assert update.source_id == "src_gnss_veh_04"
    assert update.session_id == "ses_20261202_01"
    assert update.sequence_number == 412
    assert update.crs == "EPSG:4326"
    assert update.position.latitude == pytest.approx(30.044420)
    assert update.position.longitude == pytest.approx(31.235712)
    assert update.position.altitude is None
    assert update.position.altitude_reference is None
    assert update.kinematics is not None
    assert update.kinematics.heading_deg == pytest.approx(92.4)
    assert update.kinematics.speed_mps == pytest.approx(11.8)
    assert update.kinematics.velocity is None
    assert update.telemetry == {"battery_pct": 76.5}
    assert update.quality is None
    assert update.metadata is None


def test_rpi_visual_ins_fixture_validates_all_nested_fields() -> None:
    payload = _load_fixture("rpi_visual_ins.json")
    update = LocationUpdate.model_validate(payload)

    assert update.entity_id == "ent_unit_01"
    assert update.position.altitude == pytest.approx(42.5)
    assert update.position.altitude_reference == "AGL"
    assert update.kinematics is not None
    assert update.kinematics.velocity is not None
    assert update.kinematics.velocity.vx == pytest.approx(-0.3)
    assert update.kinematics.velocity.vy == pytest.approx(-3.38)
    assert update.kinematics.velocity.vz == pytest.approx(0.05)
    assert update.telemetry is not None
    assert update.telemetry["battery_pct"] == pytest.approx(84.0)
    assert update.telemetry["signal_dbm"] == -62
    assert isinstance(update.telemetry["signal_dbm"], int)
    assert update.telemetry["board_temp_c"] == pytest.approx(48.2)
    assert update.quality is not None
    assert update.quality.horizontal_accuracy_m == pytest.approx(0.6)
    assert update.quality.confidence == pytest.approx(0.96)
    assert update.quality.fix_type == "visual_ins"


def test_minimal_lat_lon_fixture_keeps_all_optionals_none() -> None:
    payload = _load_fixture("minimal_lat_lon.json")
    update = LocationUpdate.model_validate(payload)

    assert update.entity_id == "ent_beacon_09"
    assert update.source_id == "src_lora_09"
    assert update.message_id is None
    assert update.session_id is None
    assert update.sequence_number is None
    assert update.position.altitude is None
    assert update.position.altitude_reference is None
    assert update.kinematics is None
    assert update.telemetry is None
    assert update.quality is None
    assert update.metadata is None


def test_zero_altitude_is_preserved_and_distinct_from_none() -> None:
    payload_zero = _load_fixture("minimal_lat_lon.json")
    payload_zero["position"]["altitude"] = 0.0
    update_zero = LocationUpdate.model_validate(payload_zero)

    payload_none = _load_fixture("minimal_lat_lon.json")
    update_none = LocationUpdate.model_validate(payload_none)

    assert update_zero.position.altitude == 0.0
    assert update_zero.position.altitude is not None
    assert update_none.position.altitude is None


def test_telemetry_preserves_bool_int_float_str_none_types() -> None:
    payload = _load_fixture("minimal_lat_lon.json")
    payload["telemetry"] = {
        "armed_relay": True,
        "sat_count": 1,
        "temp_c": 22.5,
        "mode_label": "nominal",
        "optional_sensor": None,
    }
    update = LocationUpdate.model_validate(payload)
    assert update.telemetry is not None
    assert update.telemetry["armed_relay"] is True
    assert type(update.telemetry["armed_relay"]) is bool
    assert update.telemetry["sat_count"] == 1
    assert type(update.telemetry["sat_count"]) is int
    assert update.telemetry["temp_c"] == pytest.approx(22.5)
    assert update.telemetry["mode_label"] == "nominal"
    assert update.telemetry["optional_sensor"] is None


@pytest.mark.parametrize(
    "mutator",
    [
        lambda p: p["position"].__setitem__("latitude", float("nan")),
        lambda p: p["position"].__setitem__("longitude", float("inf")),
        lambda p: p["position"].__setitem__("altitude", float("-inf")),
        lambda p: p["position"].__setitem__("latitude", 90.0001),
        lambda p: p["position"].__setitem__("latitude", -90.0001),
        lambda p: p["position"].__setitem__("longitude", 180.0001),
        lambda p: p["position"].__setitem__("longitude", -180.0001),
        lambda p: p["position"].__setitem__("latitude", True),
        lambda p: p["position"].__setitem__("longitude", False),
        lambda p: p["position"].__setitem__("altitude", True),
        lambda p: p.__setitem__("sequence_number", True),
        lambda p: p.__setitem__("sequence_number", -1),
        lambda p: p.__setitem__("kinematics", {"heading_deg": 360.0}),
        lambda p: p.__setitem__("kinematics", {"heading_deg": -0.1}),
        lambda p: p.__setitem__("kinematics", {"speed_mps": -0.01}),
        lambda p: p.__setitem__("kinematics", {"velocity": {"vx": float("nan")}}),
        lambda p: p.__setitem__("quality", {"horizontal_accuracy_m": -1.0}),
        lambda p: p.__setitem__("quality", {"confidence": 1.01}),
        lambda p: p.__setitem__("quality", {"confidence": -0.01}),
        lambda p: p.__setitem__("timestamp", "2026-12-02T21:30:05"),  # naive timestamp
        lambda p: p.__setitem__("timestamp", "not-a-timestamp"),
        lambda p: p.__setitem__("schema_version", "2.0"),
        lambda p: p.__setitem__("crs", "EPSG:3857"),
        lambda p: p.__setitem__("entity_id", ""),
        lambda p: p.__setitem__("source_id", ""),
        lambda p: p.__setitem__("telemetry", {"bad": float("nan")}),
        lambda p: p.__setitem__("telemetry", {"nested": {"not": "allowed"}}),
        lambda p: p.__setitem__("unknown_field", 123),
    ],
)
def test_invalid_location_update_is_rejected(mutator: Any) -> None:
    payload = _load_fixture("minimal_lat_lon.json")
    mutator(payload)
    with pytest.raises(ValidationError):
        LocationUpdate.model_validate(payload)


def test_metadata_rejects_excessive_nesting_depth_and_non_finite_numbers() -> None:
    payload = _load_fixture("minimal_lat_lon.json")
    # Depth 8 should pass (root dict = depth 1)
    ok_meta: dict[str, Any] = {"leaf": 1}
    for _ in range(6):
        ok_meta = {"nested": ok_meta}
    payload["metadata"] = ok_meta
    assert LocationUpdate.model_validate(payload).metadata is not None

    # Depth 9 should fail
    too_deep = {"nested": ok_meta}
    payload["metadata"] = too_deep
    with pytest.raises(ValidationError):
        LocationUpdate.model_validate(payload)

    # Non-finite nested number should fail
    payload["metadata"] = {"nested": {"bad": float("inf")}}
    with pytest.raises(ValidationError):
        LocationUpdate.model_validate(payload)
