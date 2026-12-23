from datetime import datetime
from pydantic import BaseModel, Field


class HardwareDetectionEventItem(BaseModel):
    event_id: str = Field(..., min_length=2, max_length=128)
    track_id: str | None = Field(default=None, max_length=64)
    event_type: str = Field(
        default="person_detection",
        pattern="^(person_detection|visitor_entry|visitor_exit|staff_entry|staff_exit)$",
    )
    person_category: str = Field(default="visitor", pattern="^(visitor|staff|anonymous)$")
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    pseudonymous_visitor_id: str | None = Field(default=None, max_length=64)
    staff_id: str | None = Field(default=None, max_length=64)
    visit_session_id: str | None = Field(default=None, max_length=80)
    consent_granted: bool = True
    face_image_b64: str | None = None
    timestamp: datetime | None = None


class HardwareCameraEventsRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    camera_id: str | None = Field(default=None, max_length=64)
    location_id: int | None = None
    events: list[HardwareDetectionEventItem] = Field(..., min_length=1, max_length=200)


class HardwareHeartbeatRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    camera_id: str | None = Field(default=None, max_length=64)
    location_id: int | None = None
    status: str = Field(default="Online", pattern="^(Online|Offline|Pending|Error)$")
    ai_fps: float | None = Field(default=None, ge=0.0, le=240.0)
    hailo_status: str = Field(default="Active", max_length=40)
    camera_connected: bool = True
    message: str | None = Field(default=None, max_length=255)


class HardwareVisitorEventRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    camera_id: str | None = Field(default=None, max_length=64)
    location_id: int | None = None
    event_id: str = Field(..., min_length=2, max_length=128)
    track_id: str | None = Field(default=None, max_length=64)
    pseudonymous_visitor_id: str | None = Field(default=None, max_length=64)
    visit_session_id: str | None = Field(default=None, max_length=80)
    consent_granted: bool = True
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    face_image_b64: str | None = None
    timestamp: datetime | None = None


class HardwareStaffEventItem(BaseModel):
    event_id: str = Field(..., min_length=2, max_length=128)
    staff_id: str = Field(..., min_length=2, max_length=64)
    event_type: str = Field(..., pattern="^(staff_entry|staff_exit|entry|exit)$")
    track_id: str | None = Field(default=None, max_length=64)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    timestamp: datetime | None = None


class HardwareStaffEventsRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    camera_id: str | None = Field(default=None, max_length=64)
    location_id: int | None = None
    events: list[HardwareStaffEventItem] = Field(..., min_length=1, max_length=100)


class HardwareHealthRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    location_id: int | None = None
    status: str = Field(default="Online", pattern="^(Online|Offline|Pending|Error)$")
    cpu_temp_c: float | None = Field(default=None, ge=0.0, le=130.0)
    cpu_usage_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    ram_usage_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    ai_fps: float | None = Field(default=None, ge=0.0, le=240.0)
    camera_connected: bool = True
    hailo_status: str = Field(default="Active", max_length=40)
    error_message: str | None = Field(default=None, max_length=255)
    recorded_at: datetime | None = None
