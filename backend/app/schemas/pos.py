from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class PosConnectRequest(BaseModel):
    location_id: int
    terminal_label: str = Field(..., min_length=2, max_length=120)
    provider_name: str = Field(..., min_length=2, max_length=100)
    credentials: dict[str, Any] | None = None
    webhook_secret: str | None = Field(default=None, min_length=8, max_length=200)


class PosIntegrationResponse(BaseModel):
    id: int
    terminal_code: str
    terminal_label: str
    provider_name: str
    location_id: int
    location_name: str
    status: str
    is_demo: bool
    last_synced_at: datetime | None = None
    sales_today: float = 0.0
    transactions_today: int = 0


class PosWebhookPayload(BaseModel):
    external_tx_id: str = Field(..., min_length=2, max_length=128)
    gross_amount: float = Field(..., ge=0)
    refunded_amount: float = Field(default=0.0, ge=0)
    currency: str = Field(default="INR", max_length=10)
    payment_method: str = Field(default="UPI", max_length=40)
    status: str = Field(
        default="completed",
        pattern="^(completed|pending|refunded|cancelled|voided)$",
    )
    occurred_at: datetime | None = None


class PosTransactionResponse(BaseModel):
    id: int
    external_tx_id: str
    integration_id: int
    terminal_label: str
    provider_name: str
    location_id: int
    gross_amount: float
    refunded_amount: float
    net_amount: float
    currency: str
    payment_method: str
    status: str
    is_demo: bool
    occurred_at: datetime
