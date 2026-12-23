from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PersonProfile(Base):
    """Pseudonymous base identity across visitors, staff, and anonymous tracks."""
    __tablename__ = "person_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    person_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="visitor")  # visitor | staff | anonymous
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    embeddings: Mapped[list["FaceEmbedding"]] = relationship(back_populates="person", cascade="all, delete-orphan")


class VisitorProfile(Base):
    """Pseudonymous visitor record (never stores real names for ordinary visitors)."""
    __tablename__ = "visitor_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    person_profile_id: Mapped[int] = mapped_column(ForeignKey("person_profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
    visitor_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)  # e.g. VIS-0001
    visit_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_returning: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    photo_storage_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    photo_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    photo_status: Mapped[str] = mapped_column(String(32), default="none", nullable=False)  # none | active | delete_failed | deleted
    photo_delete_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    photo_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    photo_last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)  # verified | pending_review | merged
    merged_into_visitor_id: Mapped[int | None] = mapped_column(ForeignKey("visitor_profiles.id", ondelete="SET NULL"), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StaffProfile(Base):
    """Authorized enrolled staff profile excluded from visitor statistics."""
    __tablename__ = "staff_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    person_profile_id: Mapped[int] = mapped_column(ForeignKey("person_profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
    account_member_id: Mapped[int | None] = mapped_column(ForeignKey("account_members.id", ondelete="SET NULL"), nullable=True)
    staff_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)  # e.g. STF-0001
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role_title: Mapped[str] = mapped_column(String(100), nullable=False, default="Store Staff")
    authorized_location_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exclude_from_visitor_stats: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FaceEmbedding(Base):
    """Fernet-encrypted numerical face embedding vectors and optional encrypted image refs."""
    __tablename__ = "face_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    person_profile_id: Mapped[int] = mapped_column(ForeignKey("person_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    angle_label: Mapped[str] = mapped_column(String(30), nullable=False, default="front")  # front | left | right | auto
    encrypted_embedding: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_image_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, default="billguard-facenet-128d")
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.95)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    person: Mapped["PersonProfile"] = relationship(back_populates="embeddings")


class PersonDetectionEvent(Base):
    """Track-level detection event separating tracking/detection from recognition & counting."""
    __tablename__ = "person_detection_events"
    __table_args__ = (UniqueConstraint("camera_id", "external_event_id", name="uq_person_detect_dedup"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    track_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    external_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    direction: Mapped[str] = mapped_column(String(20), nullable=False, default="entry")  # entry | exit | unknown
    classification: Mapped[str] = mapped_column(String(30), nullable=False, default="unknown")  # staff | visitor | anonymous | unknown
    person_profile_id: Mapped[int | None] = mapped_column(ForeignKey("person_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    processing_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="recognized")  # recognized | anonymous_counting
    corrected_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class VisitorVisit(Base):
    """Individual entry/exit visit linked to a pseudonymous visitor profile."""
    __tablename__ = "visitor_visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    visitor_profile_id: Mapped[int] = mapped_column(ForeignKey("visitor_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    entry_event_id: Mapped[int | None] = mapped_column(ForeignKey("person_detection_events.id", ondelete="SET NULL"), nullable=True)
    exit_event_id: Mapped[int | None] = mapped_column(ForeignKey("person_detection_events.id", ondelete="SET NULL"), nullable=True)
    visit_type: Mapped[str] = mapped_column(String(20), nullable=False, default="first_time")  # first_time | returning
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    exited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class StaffAttendanceEvent(Base):
    """Staff entry/exit attendance log; never contributes to visitor metrics."""
    __tablename__ = "staff_attendance_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_profile_id: Mapped[int] = mapped_column(ForeignKey("staff_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    detection_event_id: Mapped[int | None] = mapped_column(ForeignKey("person_detection_events.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False, default="entry")  # entry | exit
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    corrected_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class RecognitionLog(Base):
    """Audit trail of recognition accuracy, unmatched frames, and threshold decisions."""
    __tablename__ = "recognition_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    track_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # matched_staff | matched_visitor | new_visitor | unmatched_low_confidence | anonymous_fallback | error
    outcome: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    threshold_used: Mapped[float] = mapped_column(Float, nullable=False, default=0.68)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ConsentRecord(Base):
    """Biometric consent & retention tracking supporting withdrawal and deletion."""
    __tablename__ = "consent_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    person_profile_id: Mapped[int | None] = mapped_column(ForeignKey("person_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    subject_type: Mapped[str] = mapped_column(String(30), nullable=False, default="visitor")  # visitor | staff
    scope: Mapped[str] = mapped_column(String(50), nullable=False, default="biometric_recognition")  # biometric_recognition | photo_storage | anonymous_counting
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"), nullable=True, index=True)
    consent_status: Mapped[str] = mapped_column(String(30), nullable=False, default="granted")  # granted | withdrawn | declined_anonymous
    notice_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0")
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VisitorPhoto(Base):
    """Encrypted per-visit visitor face photo record linked to one permanent VisitorProfile."""
    __tablename__ = "visitor_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    visitor_profile_id: Mapped[int] = mapped_column(ForeignKey("visitor_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("visitor_visits.id", ondelete="SET NULL"), nullable=True, index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    photo_storage_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)  # active | delete_failed | deleted
    delete_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quality_score: Mapped[float] = mapped_column(Float, default=0.85, nullable=False)
    liveness_score: Mapped[float] = mapped_column(Float, default=0.85, nullable=False)
    liveness_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    detector_model: Mapped[str] = mapped_column(String(64), default="yunet_2023mar", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FaceMatchEvent(Base):
    """Audit and review record of face matching confidence, spoofing rejections, and pending verifications."""
    __tablename__ = "face_match_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"), nullable=True, index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    track_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    external_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    matched_visitor_id: Mapped[int | None] = mapped_column(ForeignKey("visitor_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    candidate_visitor_id: Mapped[int | None] = mapped_column(ForeignKey("visitor_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("visitor_visits.id", ondelete="SET NULL"), nullable=True)
    # matched_existing | new_visitor | pending_verification | rejected_spoof | rejected_invalid_face | rejected_no_consent | admin_approved_match | admin_created_new | admin_merged | admin_split
    decision: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    # verified | pending_verification | rejected | resolved
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified", index=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    second_best_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    threshold_used: Mapped[float] = mapped_column(Float, nullable=False, default=0.42)
    liveness_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    probe_photo_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    probe_embedding_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
