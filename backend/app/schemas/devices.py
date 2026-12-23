from datetime import datetime
from pydantic import BaseModel, Field


class DeviceRegisterRequest(BaseModel):
    location_id: int
    name: str = Field(..., min_length=2, max_length=150)
    kind: str = Field(default="camera", pattern="^(camera|pos|raspberry_pi|laptop_webcam)$")
    connection_method: str | None = Field(
        default=None,
        pattern="^(raspberry_pi_agent|ip_cctv_stream|ip_cctv_rtsp|laptop_webcam_agent|pos_webhook)$",
    )
    device_type: str = Field(default="IP Camera", max_length=80)
    hardware_model: str | None = Field(default=None, max_length=120)
    installation_notes: str | None = Field(default=None, max_length=255)
    bus_id: int | None = None
    zone: str = Field(default="Main Entrance", max_length=120)
    model_name: str = Field(default="IP Camera (RTSP/ONVIF)", max_length=120)
    ip_address: str | None = Field(default=None, max_length=64)
    network_access_mode: str | None = Field(default=None, pattern="^(direct|vpn_tunnel|edge_gateway)$")
    camera_index: int | None = Field(default=None, ge=0, le=32)
    rtsp_url: str | None = Field(default=None, max_length=500)
    rtsp_username: str | None = Field(default=None, max_length=120)
    rtsp_password: str | None = Field(default=None, max_length=120)
    supports_occupancy: bool = True


class DeviceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    zone: str | None = Field(default=None, max_length=120)
    ip_address: str | None = Field(default=None, max_length=64)
    network_access_mode: str | None = Field(default=None, pattern="^(direct|vpn_tunnel|edge_gateway)$")
    camera_index: int | None = Field(default=None, ge=0, le=32)
    rtsp_url: str | None = Field(default=None, max_length=500)
    rtsp_username: str | None = Field(default=None, max_length=120)
    rtsp_password: str | None = Field(default=None, max_length=120)
    installation_notes: str | None = Field(default=None, max_length=255)


class DeviceResponse(BaseModel):
    id: int
    device_code: str
    camera_id: int | None = None
    camera_code: str | None = None
    name: str
    kind: str
    device_type: str
    connection_method: str = "ip_cctv_stream"
    ip_address: str | None = None
    network_access_mode: str | None = None
    camera_index: int | None = None
    is_private_ip: bool = False
    has_stream_configured: bool = False
    masked_stream_endpoint: str | None = None
    hardware_model: str | None = None
    installation_notes: str | None = None
    bus_id: int | None = None
    location_id: int
    location_name: str
    zone: str | None = None
    model_name: str | None = None
    status: str
    camera_status: str = "Unknown"
    ai_processing_status: str = "Pending"
    ai_fps: float | None = None
    is_demo: bool
    activated_at: datetime | None = None
    last_heartbeat_at: datetime | None = None
    created_at: datetime


class DeviceRegisterResponse(BaseModel):
    device: DeviceResponse
    registration_code: str  # One-time activation code for Raspberry Pi /devices/activate
    device_token: str  # Returned ONCE upon registration; stored only as SHA-256 hash


class DeviceActivateRequest(BaseModel):
    device_code: str = Field(..., min_length=3, max_length=64)
    registration_code: str = Field(..., min_length=6, max_length=64)
    hardware_model: str | None = Field(default="Raspberry Pi 5 (8GB) + Hailo AI", max_length=120)
    installation_notes: str | None = Field(default=None, max_length=255)


class DeviceActivateResponse(BaseModel):
    device: DeviceResponse
    device_token: str
    account_id: int
    organization_id: int
    location_id: int
    camera_id: int | None = None


class CameraHeartbeatRequest(BaseModel):
    device_code: str
    status: str = Field(default="Online", pattern="^(Online|Offline|Pending|Error)$")
    fps: float | None = Field(default=None, ge=0)
    latency_ms: int | None = Field(default=None, ge=0)
    cpu_usage_pct: float | None = Field(default=None, ge=0, le=100)
    message: str | None = Field(default=None, max_length=255)


class VisitorEventItem(BaseModel):
    external_event_id: str = Field(..., min_length=2, max_length=128)
    entries_count: int = Field(default=0, ge=0)
    exits_count: int = Field(default=0, ge=0)
    occupancy_estimate: int | None = Field(default=None, ge=0)
    occurred_at: datetime | None = None


class VisitorEventBatchRequest(BaseModel):
    device_code: str
    events: list[VisitorEventItem] = Field(..., min_length=1, max_length=200)


class StreamVerifyResponse(BaseModel):
    device_code: str
    reachable: bool
    status: str
    camera_status: str
    is_private_ip: bool
    network_access_mode: str | None = None
    host: str | None = None
    width: int | None = None
    height: int | None = None
    latency_ms: int | None = None
    detail: str


class StreamControlResponse(BaseModel):
    device_code: str
    running: bool
    status: str
    camera_status: str
    ai_processing_status: str
    fps: float | None = None
    detail: str
