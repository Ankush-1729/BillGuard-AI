from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    company_name: str = Field(..., min_length=2, max_length=150)
    industry: str = Field(default="Retail", max_length=80)
    plan_name: str = Field(default="Starter", max_length=60)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


class UserProfileResponse(BaseModel):
    id: int
    email: str
    full_name: str
    account_id: int
    account_name: str
    role: str
    approval_status: str = "approved"
    subscription_status: str = "active"
    allowed_location_ids: list[int] | None = None


class TokenResponse(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    requires_approval: bool = False
    approval_status: str = "approved"
    subscription_status: str = "active"
    message: str | None = None
    user: UserProfileResponse
