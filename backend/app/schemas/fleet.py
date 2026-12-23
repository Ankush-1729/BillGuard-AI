from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class FleetSetupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    code: str | None = Field(default=None, max_length=50)
    organization_id: int | None = None


class BusCreateRequest(BaseModel):
    fleet_id: int | None = None
    registration_number: str = Field(..., min_length=3, max_length=40)
    bus_name: str = Field(..., min_length=2, max_length=150)
    bus_type: str = Field(default="AC City Coach", max_length=60)
    seating_capacity: int = Field(default=45, ge=8, le=120)
    assigned_route_id: int | None = None
    gps_device_code: str | None = Field(default=None, max_length=64)
    camera_device_code: str | None = Field(default=None, max_length=64)
    pos_terminal_code: str | None = Field(default=None, max_length=64)
    operational_status: str = Field(
        default="active", pattern="^(active|maintenance|inactive|deactivated)$"
    )


class BulkBusRegisterRequest(BaseModel):
    fleet_id: int | None = None
    count: int = Field(..., ge=1, le=200)
    registration_prefix: str = Field(default="KA-01-BG-", min_length=2, max_length=20)
    start_number: int = Field(default=1001, ge=1)
    bus_name_prefix: str = Field(default="BillGuard Transit Coach", max_length=80)
    bus_type: str = Field(default="AC Electric City Bus", max_length=60)
    seating_capacity: int = Field(default=45, ge=8, le=120)
    assigned_route_id: int | None = None


class BusUpdateRequest(BaseModel):
    bus_name: str | None = Field(default=None, min_length=2, max_length=150)
    bus_type: str | None = Field(default=None, max_length=60)
    seating_capacity: int | None = Field(default=None, ge=8, le=120)
    assigned_route_id: int | None = None
    gps_device_code: str | None = Field(default=None, max_length=64)
    camera_device_code: str | None = Field(default=None, max_length=64)
    pos_terminal_code: str | None = Field(default=None, max_length=64)
    operational_status: str | None = Field(
        default=None, pattern="^(active|maintenance|inactive|deactivated)$"
    )


class DriverCreateRequest(BaseModel):
    employee_id: str = Field(..., min_length=2, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=150)
    contact_number: str = Field(..., min_length=6, max_length=30)
    license_number: str = Field(..., min_length=4, max_length=64)
    license_expiry: str | None = Field(default=None, max_length=32)


class ConductorCreateRequest(BaseModel):
    employee_id: str = Field(..., min_length=2, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=150)
    contact_number: str = Field(..., min_length=6, max_length=30)
    badge_number: str | None = Field(default=None, max_length=64)


class CrewAssignmentRequest(BaseModel):
    bus_id: int
    trip_id: int | None = None
    driver_id: int | None = None
    conductor_id: int | None = None
    notes: str | None = Field(default=None, max_length=255)


class GpsDeviceRegisterRequest(BaseModel):
    bus_id: int | None = None
    provider: str = Field(default="Hardware GPS Tracker", max_length=80)
    imei_or_serial: str = Field(..., min_length=4, max_length=100)


class GpsPingRequest(BaseModel):
    bus_id: int
    gps_device_code: str | None = None
    trip_id: int | None = None
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    speed_kmph: float | None = Field(default=None, ge=0.0, le=180.0)
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    movement_status: str = Field(default="running", pattern="^(running|stopped|offline)$")
    source_type: str = Field(
        default="gps_device", pattern="^(gps_device|mobile_app|simulated_demo)$"
    )


class RouteStopInput(BaseModel):
    stop_order: int = Field(..., ge=1)
    stop_name: str = Field(..., min_length=2, max_length=150)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    eta_offset_min: int = Field(default=0, ge=0)


class RouteCreateRequest(BaseModel):
    fleet_id: int | None = None
    route_number: str = Field(..., min_length=1, max_length=40)
    origin: str = Field(..., min_length=2, max_length=120)
    destination: str = Field(..., min_length=2, max_length=120)
    planned_duration_min: int = Field(default=60, ge=5, le=1440)
    distance_km: float = Field(default=20.0, ge=0.5, le=5000.0)
    stops: list[RouteStopInput] = Field(default_factory=list)


class TripCreateRequest(BaseModel):
    route_id: int
    bus_id: int
    driver_id: int | None = None
    conductor_id: int | None = None
    planned_departure: datetime
    planned_arrival: datetime


class TripStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(scheduled|running|completed|cancelled)$")


class BusPassengerEventRequest(BaseModel):
    bus_id: int
    trip_id: int | None = None
    person_role: str = Field(default="passenger", pattern="^(passenger|driver|conductor)$")
    event_type: str = Field(default="board", pattern="^(board|alight|shift_check)$")
    count: int = Field(default=1, ge=1, le=60)
    person_ref_code: str | None = Field(default=None, max_length=64)
    is_demo: bool = False


class BusPosConnectRequest(BaseModel):
    bus_id: int
    provider_name: str = Field(..., min_length=2, max_length=100)
    sync_mode: str = Field(default="API / Webhook", max_length=40)


class BusTicketTransactionRequest(BaseModel):
    bus_id: int
    trip_id: int | None = None
    gross_amount_inr: float = Field(..., gt=0)
    refund_amount_inr: float = Field(default=0.0, ge=0.0)
    ticket_count: int = Field(default=1, ge=1, le=100)
    status: str = Field(default="completed", pattern="^(completed|refunded|cancelled)$")
    payment_method: str = Field(default="UPI / SmartCard", max_length=40)
    is_demo: bool = False


class FleetTeamMemberCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(
        ...,
        pattern="^(fleet_admin|route_manager|bus_manager|driver|conductor|viewer)$",
    )
    employee_id: str | None = Field(default=None, max_length=64)
    contact_number: str | None = Field(default="9800000000", max_length=30)
    license_number: str | None = Field(default=None, max_length=64)
