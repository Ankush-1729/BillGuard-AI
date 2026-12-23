from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    approval_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)  # approved | pending | rejected | suspended
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_retention_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    embedding_retention_mode: Mapped[str] = mapped_column(String(16), default="mode_b", nullable=False)  # mode_b | mode_a
    biometric_policy_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    privacy_notice_version: Mapped[str] = mapped_column(String(32), default="v1.0", nullable=False)
    privacy_notice_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    privacy_notice_accepted_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_retention_cleanup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_retention_cleanup_status: Mapped[str] = mapped_column(String(40), default="idle", nullable=False)
    last_retention_cleanup_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    total_expired_photos_deleted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_expired_embeddings_deleted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    members: Mapped[list["AccountMember"]] = relationship(back_populates="account", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_super_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    password_reset_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    password_reset_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    memberships: Mapped[list["AccountMember"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AccountMember(Base):
    __tablename__ = "account_members"
    __table_args__ = (UniqueConstraint("account_id", "user_id", name="uq_account_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # Hierarchy: platform_super_admin, customer_account_owner, organization_admin,
    # regional_manager, location_manager, viewer
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="viewer")
    allowed_organization_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    allowed_location_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    reference_photos: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    account: Mapped["Account"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(back_populates="memberships")
