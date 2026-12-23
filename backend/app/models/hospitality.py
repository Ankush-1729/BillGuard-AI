from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Room(Base):
    """Hotel / Hospitality room or billable unit mapped to corridor & reception cameras."""

    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("location_id", "room_number", name="uq_location_room_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    room_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    room_tier: Mapped[str] = mapped_column(String(64), nullable=False, default="Standard")  # Standard | Deluxe | Premium | Suite
    expected_nightly_rate: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=2000.0)
    corridor_camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    reception_camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CameraZoneRule(Base):
    """Maps a camera to a hospitality zone (reception, room corridor, or restricted staff-only zone)."""

    __tablename__ = "camera_zone_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    zone_name: Mapped[str] = mapped_column(String(120), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(40), nullable=False, default="corridor_room")  # reception | corridor_room | restricted_staff_only | general
    mapped_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True, index=True)
    restricted_start_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0..23 local hour; None => 24/7
    restricted_end_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)    # 0..23 local hour
    alert_on_non_staff: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BookingRecord(Base):
    """Hotel PMS / register booking entry used for reconciliation against CCTV activity."""

    __tablename__ = "booking_records"
    __table_args__ = (UniqueConstraint("account_id", "booking_ref", name="uq_account_booking_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    booking_ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    guest_label: Mapped[str] = mapped_column(String(120), nullable=False, default="Registered Guest")
    booked_tier: Mapped[str] = mapped_column(String(64), nullable=False, default="Standard")
    logged_nightly_rate: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=2000.0)
    logged_total_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=2000.0)
    payment_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="Cash")
    check_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    check_out_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    logged_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="checked_in")  # checked_in | checked_out | cancelled
    pos_transaction_id: Mapped[int | None] = mapped_column(ForeignKey("pos_transactions.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvidenceClip(Base):
    """Short timestamped MP4 video clip captured around a fault or intrusion event."""

    __tablename__ = "evidence_clips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    clip_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    camera_label: Mapped[str] = mapped_column(String(120), nullable=False)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=4.0)
    fps: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=640)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=360)
    mime_type: Mapped[str] = mapped_column(String(40), nullable=False, default="video/mp4")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class RoomActivityEvent(Base):
    """CCTV-observed guest or intruder activity at reception, corridor room doors, or restricted areas."""

    __tablename__ = "room_activity_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True, index=True)
    person_profile_id: Mapped[int | None] = mapped_column(ForeignKey("person_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    track_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    activity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # reception_checkin | key_handover | room_entry | room_exit | reception_checkout | restricted_intrusion
    person_classification: Mapped[str] = mapped_column(String(30), nullable=False, default="visitor")  # visitor | staff | unknown
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.9)
    clip_id: Mapped[int | None] = mapped_column(ForeignKey("evidence_clips.id", ondelete="SET NULL"), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class FaultAlert(Base):
    """Detected BillGuard discrepancy or security fault across Cases 1–4."""

    __tablename__ = "fault_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True, index=True)
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("booking_records.id", ondelete="SET NULL"), nullable=True, index=True)
    alert_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # stay_duration_mismatch | price_tier_mismatch | unregistered_guest | restricted_intrusion
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="high")  # critical | high | medium
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open", index=True)  # open | acknowledged | resolved | dismissed
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    observed_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    logged_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expected_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    logged_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    unaccounted_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    timeline_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    evidence_clip_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    primary_camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
