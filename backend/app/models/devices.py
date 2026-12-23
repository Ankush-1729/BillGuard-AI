from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    device_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)  # camera | pos | raspberry_pi | laptop_webcam
    device_type: Mapped[str] = mapped_column(String(80), nullable=False)
    connection_method: Mapped[str] = mapped_column(String(40), nullable=False, default="ip_cctv_stream")
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    network_access_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)  # direct | vpn_tunnel | edge_gateway
    camera_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Honest lifecycle status: Pending | Online | Offline | Error
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending")
    hardware_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    installation_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    bus_id: Mapped[int | None] = mapped_column(ForeignKey("buses.id", ondelete="SET NULL"), nullable=True, index=True)
    registration_code_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    registration_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    camera: Mapped["Camera | None"] = relationship(back_populates="device", uselist=False, cascade="all, delete-orphan")
    tokens: Mapped[list["DeviceAuthToken"]] = relationship(back_populates="device", cascade="all, delete-orphan")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), unique=True, nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    zone: Mapped[str] = mapped_column(String(120), nullable=False, default="Main Entrance")
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, default="IP Camera (RTSP/ONVIF)")
    rtsp_endpoint_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    rtsp_credentials_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    supports_occupancy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    device: Mapped["Device"] = relationship(back_populates="camera")
    health_logs: Mapped[list["CameraHealth"]] = relationship(back_populates="camera", cascade="all, delete-orphan")


class DeviceAuthToken(Base):
    __tablename__ = "device_auth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    device: Mapped["Device"] = relationship(back_populates="tokens")


class CameraHealth(Base):
    __tablename__ = "camera_health"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cpu_usage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    camera: Mapped["Camera"] = relationship(back_populates="health_logs")


class VisitorEvent(Base):
    __tablename__ = "visitor_events"
    __table_args__ = (UniqueConstraint("camera_id", "external_event_id", name="uq_camera_event_dedup"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    external_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    entries_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exits_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    occupancy_estimate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
