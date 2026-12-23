from datetime import datetime
from pydantic import BaseModel, Field


class StaffEnrollRequest(BaseModel):
    display_name: str = Field(..., min_length=2, max_length=150)
    role_title: str = Field(default="Store Staff", max_length=100)
    authorized_location_ids: list[int] | None = None
    consent_granted: bool = True
    retention_days: int = Field(default=365, ge=1, le=3650)
    # Accepts base64/data URL images by angle ('front', 'left', 'right') and/or raw vectors
    angle_images: dict[str, str] | None = None
    embedding_vectors: dict[str, list[float]] | None = None


class FrameDetectionItem(BaseModel):
    external_event_id: str = Field(..., min_length=2, max_length=128)
    track_id: str = Field(..., min_length=1, max_length=64)
    direction: str = Field(default="entry", pattern="^(entry|exit|unknown)$")
    center_y_ratio: float = Field(default=0.6, ge=0.0, le=1.0)
    consent_biometric: bool = True
    face_image_b64: str | None = None
    embedding_vector: list[float] | None = None
    quality_score: float | None = Field(default=None, ge=0.0, le=1.0)
    occupancy_estimate: int | None = Field(default=None, ge=0)
    occurred_at: datetime | None = None


class FrameEventsRequest(BaseModel):
    device_code: str
    detections: list[FrameDetectionItem] = Field(..., min_length=1, max_length=100)


class ReclassifyEventRequest(BaseModel):
    new_classification: str = Field(..., pattern="^(staff|visitor)$")
    staff_code: str | None = None
    reason: str = Field(default="Manager manual review correction", max_length=255)


class ConsentWithdrawRequest(BaseModel):
    subject_code: str = Field(..., min_length=3, max_length=32)  # VIS-xxxx or STF-xxxx
    reason: str = Field(default="Consent withdrawn by subject", max_length=255)


class VisitorRematchRequest(BaseModel):
    image_b64: str = Field(..., min_length=16)
    threshold: float | None = Field(default=None, ge=0.2, le=0.99)


class ResolveMatchEventRequest(BaseModel):
    action: str = Field(..., pattern="^(confirm_existing|create_new|reject)$")
    visitor_code: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=255)


class MergeVisitorsRequest(BaseModel):
    source_visitor_code: str = Field(..., min_length=3, max_length=32)
    target_visitor_code: str = Field(..., min_length=3, max_length=32)
    reason: str = Field(default="Admin confirmed same visitor identity", max_length=255)


class SplitVisitorRequest(BaseModel):
    visit_ids: list[int] = Field(default_factory=list)
    photo_ids: list[int] = Field(default_factory=list)
    reason: str = Field(default="Admin separated distinct visitor identity", max_length=255)
