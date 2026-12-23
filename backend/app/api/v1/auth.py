from datetime import datetime, timedelta, timezone
import re
from fastapi import APIRouter, Depends, HTTPException, Request, status
import jwt
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.database.session import get_db
from app.models import Account, AccountMember, Organization, Subscription, User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.security.deps import AuthContext, get_current_auth
from app.security.jwt import create_access_token, create_refresh_token, decode_token
from app.security.passwords import (
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.services.audit_service import record_audit_log
from app.services.seed_service import ensure_demo_workspace

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return base[:60]


PLAN_CATALOG: dict[str, dict] = {
    "starter": {"plan_name": "Starter", "max_locations": 3, "max_cameras": 6, "max_buses": 10, "monthly_price_inr": 1000},
    "growth multi-site": {"plan_name": "Growth Multi-Site", "max_locations": 10, "max_cameras": 24, "max_buses": 50, "monthly_price_inr": 14999},
    "enterprise": {"plan_name": "Enterprise", "max_locations": 100, "max_cameras": 250, "max_buses": 300, "monthly_price_inr": 39999},
}


def _resolve_plan(raw_name: str | None) -> dict:
    key = (raw_name or "Starter").strip().lower()
    return PLAN_CATALOG.get(key, PLAN_CATALOG["starter"])


def _subscription_status(db: Session, account_id: int) -> str:
    active = (
        db.query(Subscription)
        .filter(Subscription.account_id == account_id, Subscription.status == "active")
        .first()
    )
    if active:
        return "active"
    latest = (
        db.query(Subscription)
        .filter(Subscription.account_id == account_id)
        .order_by(Subscription.id.desc())
        .first()
    )
    return latest.status if latest else "none"


def _issue_tokens(db: Session, user: User, membership: AccountMember) -> TokenResponse:
    account = db.query(Account).filter(Account.id == membership.account_id).first()
    app_status = account.approval_status if account else "pending"
    sub_status = _subscription_status(db, membership.account_id)
    claims = {
        "account_id": membership.account_id,
        "role": membership.role,
    }
    access = create_access_token(str(user.id), claims)
    refresh = create_refresh_token(str(user.id), claims)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        requires_approval=False,
        approval_status=app_status,
        subscription_status=sub_status,
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            account_id=membership.account_id,
            account_name=account.name if account else "Workspace",
            role=membership.role,
            approval_status=app_status,
            subscription_status=sub_status,
            allowed_location_ids=membership.allowed_location_ids,
        ),
    )


def _enforce_workspace_approved_and_subscribed(db: Session, account: Account | None, membership: AccountMember) -> None:
    if not account:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace not found.")
    if account.approval_status in ("suspended", "rejected") or membership.status in ("Suspended", "Rejected"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your business workspace is suspended or rejected. Contact BillGuard AI support.",
        )
    if account.approval_status != "approved" or membership.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your workspace and subscription are pending Super Admin approval. Only the homepage is accessible until approved.",
        )
    active_sub = (
        db.query(Subscription)
        .filter(Subscription.account_id == account.id, Subscription.status == "active")
        .first()
    )
    if not active_sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active approved subscription is required to access the dashboard.",
        )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    base_slug = _slugify(payload.company_name)
    slug = base_slug
    suffix = 1
    while db.query(Account).filter(Account.slug == slug).first():
        suffix += 1
        slug = f"{base_slug}-{suffix}"

    account = Account(
        name=payload.company_name.strip(),
        slug=slug,
        approval_status="pending",
    )
    db.add(account)
    db.flush()

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    membership = AccountMember(
        account_id=account.id,
        user_id=user.id,
        role="customer_account_owner",
        status="Pending",
    )
    db.add(membership)

    default_org = Organization(
        account_id=account.id,
        name=payload.company_name.strip(),
        industry=payload.industry,
    )
    db.add(default_org)

    plan = _resolve_plan(payload.plan_name)
    default_sub = Subscription(
        account_id=account.id,
        plan_name=plan["plan_name"],
        status="pending",
        max_locations=plan["max_locations"],
        max_cameras=plan["max_cameras"],
        max_buses=plan["max_buses"],
        monthly_price_inr=plan["monthly_price_inr"],
    )
    db.add(default_sub)

    record_audit_log(
        db,
        account_id=account.id,
        actor_user_id=user.id,
        action="auth.register_pending_approval",
        resource_type="account",
        resource_id=str(account.id),
        details={"plan_name": plan["plan_name"], "approval_status": "pending"},
        ip_address=request.client.host if request.client else None,
    )

    db.commit()
    db.refresh(user)
    db.refresh(membership)
    return TokenResponse(
        access_token=None,
        refresh_token=None,
        requires_approval=True,
        approval_status="pending",
        subscription_status="pending",
        message=(
            f"Workspace '{account.name}' and '{plan['plan_name']}' subscription request submitted. "
            "Dashboard access is locked until approved by the Super Admin."
        ),
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            account_id=account.id,
            account_name=account.name,
            role=membership.role,
            approval_status="pending",
            subscription_status="pending",
            allowed_location_ids=membership.allowed_location_ids,
        ),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )

    membership = db.query(AccountMember).filter(AccountMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active workspace membership found.",
        )

    account = db.query(Account).filter(Account.id == membership.account_id).first()
    _enforce_workspace_approved_and_subscribed(db, account, membership)

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        account_id=membership.account_id,
        actor_user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return _issue_tokens(db, user, membership)


@router.post("/demo-login", response_model=TokenResponse)
def demo_login(db: Session = Depends(get_db)):
    """Provision (if needed) and authenticate the Demo Workspace owner."""
    user, membership = ensure_demo_workspace(db)
    return _issue_tokens(db, user, membership)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = int(decoded["sub"])
        account_id = int(decoded["account_id"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    membership = (
        db.query(AccountMember)
        .filter(AccountMember.user_id == user_id, AccountMember.account_id == account_id)
        .first()
    )
    if not user or not membership:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session.")
    account = db.query(Account).filter(Account.id == membership.account_id).first()
    _enforce_workspace_approved_and_subscribed(db, account, membership)
    return _issue_tokens(db, user, membership)


@router.post("/logout")
def logout(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="auth.logout",
        resource_type="user",
        resource_id=str(auth.user.id),
    )
    db.commit()
    return {"message": "Signed out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    dev_preview_token = None
    if user:
        raw_token = generate_secure_token("reset")
        user.password_reset_token_hash = hash_token(raw_token)
        user.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        db.commit()
        if settings.APP_ENV == "development":
            dev_preview_token = raw_token

    response = {
        "message": "If an account exists for that email, password reset instructions have been prepared."
    }
    if dev_preview_token:
        response["dev_reset_token"] = dev_preview_token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.token)
    user = db.query(User).filter(User.password_reset_token_hash == token_hash).first()
    if not user or not user.password_reset_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token.")
    expires = user.password_reset_expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user.hashed_password = hash_password(payload.new_password)
    user.password_reset_token_hash = None
    user.password_reset_expires_at = None
    db.commit()
    return {"message": "Password reset successfully."}


@router.get("/me", response_model=UserProfileResponse)
def get_me(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.id == auth.account_id).first()
    return UserProfileResponse(
        id=auth.user.id,
        email=auth.user.email,
        full_name=auth.user.full_name,
        account_id=auth.account_id,
        account_name=account.name if account else "Workspace",
        role=auth.role,
        approval_status=account.approval_status if account else "pending",
        subscription_status=_subscription_status(db, auth.account_id),
        allowed_location_ids=auth.allowed_location_ids,
    )
