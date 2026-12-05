from __future__ import annotations

from app.modules.providers.simulator import SimulatedPositionProvider


def test_simulator_generates_profile_specific_capabilities() -> None:
    veh = SimulatedPositionProvider(profile_kind="vehicle")
    assert [c.field_id for c in veh.get_capabilities()] == ["battery_pct"]
    u_veh = veh.build_next_update()
    assert u_veh.position.altitude is None
    assert u_veh.telemetry["battery_pct"] is not None

    minimal = SimulatedPositionProvider(profile_kind="minimal_lat_lon")
    assert minimal.get_capabilities() == []
    u_min = minimal.build_next_update()
    assert u_min.kinematics is None
    assert u_min.telemetry == {}

    rpi = SimulatedPositionProvider(profile_kind="rpi_visual_ins")
    assert {c.field_id for c in rpi.get_capabilities()} == {"battery_pct", "signal_dbm"}
    u_rpi = rpi.build_next_update()
    assert u_rpi.position.altitude == 42.0
