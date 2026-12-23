from pydantic import BaseModel, EmailStr, Field


class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    industry: str = Field(default="Retail", max_length=80)
    region: str | None = Field(default=None, max_length=100)


class OrganizationResponse(BaseModel):
    id: int
    account_id: int
    name: str
    industry: str
    region: str | None

    model_config = {"from_attributes": True}


class LocationCreate(BaseModel):
    organization_id: int
    name: str = Field(..., min_length=2, max_length=150)
    industry: str = Field(default="Retail", max_length=80)
    city: str = Field(..., min_length=2, max_length=100)
    address: str = Field(..., min_length=2, max_length=255)
    pincode: str | None = Field(default=None, min_length=4, max_length=16)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    occupancy_capacity: int = Field(default=100, ge=1, le=50000)


class LocationResponse(BaseModel):
    id: int
    account_id: int
    organization_id: int
    name: str
    industry: str
    city: str
    address: str
    pincode: str | None = None
    timezone: str
    occupancy_capacity: int
    cameras_count: int = 0
    pos_terminals_count: int = 0

    model_config = {"from_attributes": True}


class TeamMemberCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(default="TempPass@2026", min_length=8, max_length=128)
    role: str = Field(default="location_manager")
    allowed_location_ids: list[int] | None = None
    reference_photos: dict[str, str] | None = None


class TeamMemberResponse(BaseModel):
    id: int
    user_id: int
    full_name: str
    email: str
    role: str
    allowed_location_ids: list[int] | None
    status: str
    has_reference_photos: bool
    reference_photos: dict[str, str] | None = None
