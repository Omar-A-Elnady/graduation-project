from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.database import Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PositionSourceORM(Base):
    __tablename__ = "position_sources"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(64), nullable=False)
    connection_config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DISCONNECTED", nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NavigationProfileORM(Base):
    __tablename__ = "navigation_profiles"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mode: Mapped[str] = mapped_column(String(64), nullable=False)
    default_speed_mps: Mapped[float] = mapped_column(Float, nullable=False)
    constraints_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class EntityProfileORM(Base):
    __tablename__ = "entity_profiles"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    icon_key: Mapped[str] = mapped_column(String(64), default="generic", nullable=False)
    capabilities_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    default_nav_profile_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("navigation_profiles.id", ondelete="SET NULL")
    )


class TrackedEntityORM(Base):
    __tablename__ = "tracked_entities"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    profile_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entity_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("position_sources.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class LatestPositionORM(Base):
    __tablename__ = "latest_positions"

    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("tracked_entities.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    sequence_number: Mapped[int | None] = mapped_column(Integer)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    altitude: Mapped[float | None] = mapped_column(Float)
    altitude_ref: Mapped[str | None] = mapped_column(String(32))
    heading_deg: Mapped[float | None] = mapped_column(Float)
    speed_mps: Mapped[float | None] = mapped_column(Float)
    telemetry_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    quality_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="LIVE", nullable=False)


class TrackingSessionORM(Base):
    __tablename__ = "tracking_sessions"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("tracked_entities.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    point_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_distance_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class PositionRecordORM(Base):
    __tablename__ = "position_records"
    __table_args__ = (
        Index("ix_pos_session_ts", "session_id", "timestamp"),
        Index("ix_pos_entity_ts", "entity_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("tracking_sessions.id", ondelete="CASCADE")
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("tracked_entities.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    sequence_number: Mapped[int | None] = mapped_column(Integer)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    altitude: Mapped[float | None] = mapped_column(Float)
    heading_deg: Mapped[float | None] = mapped_column(Float)
    speed_mps: Mapped[float | None] = mapped_column(Float)
    telemetry_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    quality_json: Mapped[str | None] = mapped_column(Text)


class TelemetryRecordORM(Base):
    __tablename__ = "telemetry_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    position_record_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("position_records.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[str] = mapped_column(String(128), nullable=False)
    value_num: Mapped[float | None] = mapped_column(Float)
    value_text: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RouteORM(Base):
    __tablename__ = "routes"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    nav_profile_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("navigation_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    total_distance_m: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    geometry_geojson: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class WaypointORM(Base):
    __tablename__ = "waypoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    route_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    seq_order: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String(255))
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    altitude: Mapped[float | None] = mapped_column(Float)


class MapPackageORM(Base):
    __tablename__ = "map_packages"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[str] = mapped_column(String(32), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    bounds_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    min_zoom: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_zoom: Mapped[int] = mapped_column(Integer, default=18, nullable=False)
    attribution: Mapped[str] = mapped_column(
        String(255), default="© OpenStreetMap contributors", nullable=False
    )
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class AppSettingORM(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
