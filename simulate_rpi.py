"""Standalone Raspberry Pi Position Provider Simulator.

Sends live LocationUpdate v1.0 packets to the local backend every 1 second
so you can watch the tracked entity move live on http://localhost:5173.
"""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

BASE_URL = "http://127.0.0.1:8000"
API_KEY = "local-dev-key-123"
ENTITY_ID = "ent_rpi_01"
SOURCE_ID = "src_rpi_visual_ins_01"


def post_json(path: str, payload: dict[str, object], headers: dict[str, str] | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    print(f"Registering entity {ENTITY_ID}...")
    try:
        post_json(
            "/api/v1/entities",
            {
                "id": ENTITY_ID,
                "name": "RPi Visual-INS Unit 01",
                "profile_id": "prof_rpi_vins",
                "entity_type": "generic",
                "capabilities": [
                    {"field_id": "battery_pct", "display_name": "Battery", "unit": "%"},
                    {"field_id": "signal_dbm", "display_name": "Signal", "unit": "dBm"},
                ],
            },
        )
    except urllib.error.HTTPError as exc:
        print(f"Entity registration note: {exc.code}")

    center_lat, center_lon = 29.0661, 31.0994
    prev_lat, prev_lon = center_lat, center_lon + 0.002
    seq = 0
    print(f"Streaming live RPi coordinates to {BASE_URL}/api/v1/ingest/position (Ctrl+C to stop)...")
    while True:
        seq += 1
        angle = seq * 0.15
        lat = center_lat + 0.002 * math.sin(angle)
        lon = center_lon + 0.002 * math.cos(angle)
        d_lat = lat - prev_lat
        d_lon = (lon - prev_lon) * math.cos(math.radians(lat))
        heading = (math.degrees(math.atan2(d_lon, d_lat)) + 360.0) % 360.0
        dist_m = math.hypot(d_lat * 111_320.0, d_lon * 111_320.0)
        prev_lat, prev_lon = lat, lon

        payload = {
            "schema_version": "1.0",
            "entity_id": ENTITY_ID,
            "source_id": SOURCE_ID,
            "sequence_number": seq,
            "timestamp": datetime.now(UTC).isoformat(),
            "crs": "EPSG:4326",
            "position": {
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "altitude": 42.5,
                "altitude_reference": "AGL",
            },
            "kinematics": {
                "heading_deg": round(heading, 1),
                "speed_mps": round(dist_m, 1),
            },
            "telemetry": {
                "battery_pct": max(15.0, round(92.0 - (seq * 0.2), 1)),
                "signal_dbm": -62,
            },
        }
        res = post_json("/api/v1/ingest/position", payload, headers={"X-API-Key": API_KEY})
        print(f"[{seq}] lat={lat:.6f}, lon={lon:.6f} -> {res['status']}")
        time.sleep(1.0)


if __name__ == "__main__":
    main()
