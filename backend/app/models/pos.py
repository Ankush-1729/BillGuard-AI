from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PosIntegration(Base):
    __tablename__ = "pos_integrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    terminal_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    terminal_label: Mapped[str] = mapped_column(String(120), nullable=False)  # e.g., POS Terminal 1, POS Terminal 2, POS Terminal N
    provider_name: Mapped[str] = mapped_column(String(100), nullable=False)
    encrypted_credentials: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Honest state: Pending | Online | Offline | Error
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    transactions: Mapped[list["PosTransaction"]] = relationship(back_populates="integration", cascade="all, delete-orphan")
    logs: Mapped[list["IntegrationLog"]] = relationship(back_populates="integration", cascade="all, delete-orphan")


class PosTransaction(Base):
    __tablename__ = "pos_transactions"
    __table_args__ = (UniqueConstraint("integration_id", "external_tx_id", name="uq_pos_tx_dedup"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("pos_integrations.id", ondelete="CASCADE"), nullable=False, index=True)
    external_tx_id: Mapped[str] = mapped_column(String(128), nullable=False)
    gross_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    refunded_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    net_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False, default="UPI")
    # completed | pending | refunded | cancelled | voided
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    integration: Mapped["PosIntegration"] = relationship(back_populates="transactions")


class IntegrationLog(Base):
    __tablename__ = "integration_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("pos_integrations.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # webhook | sync | connect | error
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    integration: Mapped["PosIntegration"] = relationship(back_populates="logs")
