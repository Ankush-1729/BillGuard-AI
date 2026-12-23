from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HardwareEvent(Base):
    """Deduplicated Raspberry Pi edge detection, visitor, and staff events."""
    __tablename__ = "hardware_events"
    __table_args__ = (
        UniqueConstraint("device_id", "external_event_id", name="uq_hw_device_event_dedup"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    external_event_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    track_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)  # person_detection | visitor_entry | visitor_exit | staff_entry | staff_exit
    person_category: Mapped[str] = mapped_column(String(30), nullable=False, default="visitor")  # visitor | staff | anonymous
    pseudonymous_visitor_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    staff_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    visit_session_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    raw_payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OccupancySnapshot(Base):
    """Server-reconciled live visitor and staff occupancy per location."""
    __tablename__ = "occupancy_snapshots"
    __table_args__ = (
        UniqueConstraint("account_id", "location_id", "is_demo", name="uq_occ_account_loc_demo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    visitor_occupancy: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    staff_occupancy: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_occupancy: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_entries: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_exits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DeviceHealthLog(Base):
    """Raspberry Pi 5 + Hailo AI accelerator hardware health telemetry."""
    __tablename__ = "device_health_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Online")
    cpu_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_usage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    ram_usage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    camera_connected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    hailo_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    error_message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class DeviceConnectionLog(Base):
    """Audit trail of device registration, activation, reconnects, and revocations."""
    __tablename__ = "device_connection_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    details: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
