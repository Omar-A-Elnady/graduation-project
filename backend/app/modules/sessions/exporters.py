from __future__ import annotations

import json
from typing import Any

import gpxpy
import gpxpy.gpx

from app.persistence.models import PositionRecordORM


def export_gpx(session_name: str, records: list[PositionRecordORM]) -> str:
    """Export position records to standard GPX 1.1 XML."""
    gpx = gpxpy.gpx.GPX()
    track = gpxpy.gpx.GPXTrack(name=session_name)
    gpx.tracks.append(track)
    segment = gpxpy.gpx.GPXTrackSegment()
    track.segments.append(segment)

    for rec in records:
        segment.points.append(
            gpxpy.gpx.GPXTrackPoint(
                latitude=rec.latitude,
                longitude=rec.longitude,
                elevation=rec.altitude,
                time=rec.timestamp,
            )
        )
    return gpx.to_xml()


def export_geojson(session_id: str, records: list[PositionRecordORM]) -> str:
    """Export position records to a GeoJSON FeatureCollection."""
    coords: list[list[float]] = []
    features: list[dict[str, Any]] = []

    for rec in records:
        pt = [rec.longitude, rec.latitude]
        if rec.altitude is not None:
            pt.append(rec.altitude)
        coords.append(pt)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": pt},
                "properties": {
                    "timestamp": rec.timestamp.isoformat(),
                    "heading_deg": rec.heading_deg,
                    "speed_mps": rec.speed_mps,
                    "telemetry": json.loads(rec.telemetry_json or "{}"),
                },
            }
        )

    if len(coords) >= 2:
        features.insert(
            0,
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": coords},
                "properties": {"session_id": session_id},
            },
        )

    return json.dumps({"type": "FeatureCollection", "features": features}, indent=2)
