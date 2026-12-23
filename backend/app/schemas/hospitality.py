from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


CaseType = Literal[
    "stay_duration_mismatch",
    "price_tier_mismatch",
    "unregistered_guest",
    "restricted_intrusion",
]

AlertStatus = Literal["open", "acknowledged", "resolved", "dismissed"]


class RoomCreateRequest(BaseModel):
    location_id: int
    room_number: str = Field(min_length=1, max_length=32)
    room_tier: str = Field(default="Standard", min_length=1, max_length=64)
    expected_nightly_rate: float = Field(gt=0)
    corridor_camera_id: int | None = None
    reception_camera_id: int | None = None


class RoomResponse(BaseModel):
    id: int
    location_id: int
    location_name: str
    room_number: str
    room_tier: str
    expected_nightly_rate: float
    corridor_camera_id: int | None = None
    corridor_camera_name: str | None = None
    reception_camera_id: int | None = None
    reception_camera_name: str | None = None
    is_active: bool
    is_demo: bool


class CameraZoneRuleCreateRequest(BaseModel):
    location_id: int
    camera_id: int
    zone_name: str = Field(min_length=2, max_length=120)
    zone_type: Literal["reception", "corridor_room", "restricted_staff_only", "general"]
    mapped_room_id: int | None = None
    restricted_start_hour: int | None = Field(default=None, ge=0, le=23)
    restricted_end_hour: int | None = Field(default=None, ge=0, le=23)
    alert_on_non_staff: bool = True


class CameraZoneRuleResponse(BaseModel):
    id: int
    location_id: int
    camera_id: int
    camera_name: str
    device_code: str
    zone_name: str
    zone_type: str
    mapped_room_id: int | None = None
    mapped_room_number: str | None = None
    restricted_start_hour: int | None = None
    restricted_end_hour: int | None = None
    alert_on_non_staff: bool
    is_active: bool
    is_demo: bool


class BookingCreateRequest(BaseModel):
    location_id: int
    room_id: int
    booking_ref: str | None = Field(default=None, max_length=64)
    guest_label: str = Field(default="Walk-in Guest", min_length=1, max_length=120)
    booked_tier: str = Field(default="Standard", min_length=1, max_length=64)
    logged_nightly_rate: float = Field(ge=0)
    logged_total_amount: float | None = Field(default=None, ge=0)
    payment_mode: str = Field(default="Cash", min_length=1, max_length=40)
    check_in_at: datetime
    check_out_at: datetime
    logged_days: int | None = Field(default=None, ge=1)
    notes: str | None = Field(default=None, max_length=255)


class BookingResponse(BaseModel):
    id: int
    location_id: int
    location_name: str
    room_id: int
    room_number: str
    room_tier: str
    expected_nightly_rate: float
    booking_ref: str
    guest_label: str
    booked_tier: str
    logged_nightly_rate: float
    logged_total_amount: float
    payment_mode: str
    check_in_at: datetime
    check_out_at: datetime
    logged_days: int
    status: str
    notes: str | None = None
    is_demo: bool


class RoomActivityIngestRequest(BaseModel):
    location_id: int
    camera_id: int | None = None
    room_id: int | None = None
    activity_type: Literal[
        "reception_checkin",
        "key_handover",
        "room_entry",
        "room_exit",
        "reception_checkout",
        "restricted_intrusion",
    ]
    person_classification: Literal["visitor", "staff", "unknown"] = "visitor"
    confidence_score: float = Field(default=0.92, ge=0.0, le=1.0)
    track_id: str | None = None
    occurred_at: datetime | None = None
    metadata: dict | None = None


class HardwareZoneActivityRequest(BaseModel):
    device_code: str
    location_id: int | None = None
    room_number: str | None = None
    activity_type: Literal[
        "reception_checkin",
        "key_handover",
        "room_entry",
        "room_exit",
        "reception_checkout",
        "restricted_intrusion",
    ]
    person_classification: Literal["visitor", "staff", "unknown"] = "visitor"
    confidence_score: float = Field(default=0.92, ge=0.0, le=1.0)
    track_id: str | None = None
    occurred_at: datetime | None = None


class EvidenceClipResponse(BaseModel):
    id: int
    clip_code: str
    camera_id: int | None = None
    camera_label: str
    duration_sec: float
    fps: float
    width: int
    height: int
    captured_at: datetime
    stream_url: str
    thumbnail_url: str
    video_url: str


class FaultAlertUpdateRequest(BaseModel):
    status: AlertStatus
    resolution_note: str | None = Field(default=None, max_length=255)


class FaultAlertResponse(BaseModel):
    id: int
    alert_code: str
    location_id: int
    location_name: str
    room_id: int | None = None
    room_number: str | None = None
    room_tier: str | None = None
    booking_id: int | None = None
    booking_ref: str | None = None
    case_type: str
    severity: str
    status: str
    title: str
    summary: str
    observed_days: int | None = None
    logged_days: int | None = None
    expected_amount: float | None = None
    logged_amount: float | None = None
    unaccounted_amount: float | None = None
    timeline: dict | None = None
    primary_camera_id: int | None = None
    primary_camera_code: str | None = None
    primary_camera_name: str | None = None
    clips: list[EvidenceClipResponse] = []
    detected_at: datetime
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    is_demo: bool


class HospitalitySummaryResponse(BaseModel):
    open_alerts: int
    critical_alerts: int
    stay_duration_count: int
    price_tier_count: int
    unregistered_guest_count: int
    restricted_intrusion_count: int
    total_unaccounted_amount: float
    total_rooms: int
    active_bookings: int
    evidence_clips_count: int


class SimulateCaseRequest(BaseModel):
    case_type: CaseType
    location_id: int | None = None
