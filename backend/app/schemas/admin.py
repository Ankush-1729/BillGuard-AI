from datetime import date, datetime
from pydantic import BaseModel, EmailStr, Field


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class AdminRefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class AdminUserProfile(BaseModel):
    id: int
    email: str
    full_name: str
    portal: str  # "super_admin" | "admin_tech"
    is_super_admin: bool
    assigned_project_ids: list[int] | None = None


class AdminTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    admin: AdminUserProfile


class CustomerApprovalActionRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(pending|approved|rejected|suspended)$")
    notes: str | None = Field(default=None, max_length=255)


class AdminOrderCreateRequest(BaseModel):
    account_id: int
    order_type: str = Field(default="hardware_kit", max_length=50)
    description: str = Field(..., min_length=3, max_length=255)
    amount_inr: float = Field(..., ge=0)
    payment_status: str = Field(default="pending", pattern="^(paid|pending|overdue)$")
    order_status: str = Field(default="pending", pattern="^(pending|approved|in_progress|fulfilled|cancelled)$")


class AdminOrderUpdateRequest(BaseModel):
    payment_status: str | None = Field(default=None, pattern="^(paid|pending|overdue)$")
    order_status: str | None = Field(default=None, pattern="^(pending|approved|in_progress|fulfilled|cancelled)$")
    description: str | None = Field(default=None, min_length=3, max_length=255)


class AdminExpenseCreateRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    vendor: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=3, max_length=255)
    amount_inr: float = Field(..., gt=0)
    incurred_date: date
    status: str = Field(default="paid", pattern="^(paid|scheduled)$")


class AdminPaymentRecordRequest(BaseModel):
    account_id: int
    invoice_id: int | None = None
    amount_inr: float = Field(..., gt=0)
    provider: str = Field(default="Razorpay / Manual", max_length=40)
    status: str = Field(default="succeeded", pattern="^(succeeded|pending|failed)$")


class TechnicalTeamCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    specialty: str = Field(..., min_length=2, max_length=120)
    lead_name: str = Field(..., min_length=2, max_length=120)


class TechnicalTeamMemberCreateRequest(BaseModel):
    team_id: int
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    role_title: str = Field(default="Deployment Engineer", max_length=100)
    assigned_project_ids: list[int] = Field(default_factory=list)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class TechnicalTeamMemberProjectsRequest(BaseModel):
    assigned_project_ids: list[int]


class AdminProjectCreateRequest(BaseModel):
    account_id: int
    assigned_team_id: int | None = None
    title: str = Field(..., min_length=3, max_length=150)
    scope_summary: str = Field(..., min_length=3, max_length=255)
    status: str = Field(default="planned", pattern="^(planned|in_progress|blocked|completed)$")
    target_date: str | None = Field(default=None, max_length=32)


class AdminProjectUpdateRequest(BaseModel):
    assigned_team_id: int | None = None
    status: str | None = Field(default=None, pattern="^(planned|in_progress|blocked|completed)$")
    scope_summary: str | None = Field(default=None, min_length=3, max_length=255)
    target_date: str | None = Field(default=None, max_length=32)


class AdminSubscriptionUpdateRequest(BaseModel):
    plan_name: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, pattern="^(trialing|active|past_due|cancelled)$")
    max_locations: int | None = Field(default=None, ge=1)
    max_cameras: int | None = Field(default=None, ge=1)
    max_buses: int | None = Field(default=None, ge=1)
    monthly_price_inr: float | None = Field(default=None, ge=0)


class SupportTicketCreateRequest(BaseModel):
    account_id: int
    assigned_team_id: int | None = None
    subject: str = Field(..., min_length=3, max_length=200)
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")


class SupportTicketUpdateRequest(BaseModel):
    assigned_team_id: int | None = None
    priority: str | None = Field(default=None, pattern="^(low|medium|high|critical)$")
    status: str | None = Field(default=None, pattern="^(open|in_progress|resolved|closed)$")


class PlatformSettingUpdateRequest(BaseModel):
    value_json: dict
    description: str | None = Field(default=None, max_length=255)
