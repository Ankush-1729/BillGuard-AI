from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import TechnicalTeamMember, User
from app.schemas.admin import (
    AdminLoginRequest,
    AdminRefreshRequest,
    AdminTokenResponse,
    AdminUserProfile,
)
from app.security.deps import AdminAuthContext, require_admin_or_tech
from app.security.jwt import create_access_token, create_refresh_token, decode_token
from app.security.passwords import verify_password
from app.services.admin_seed_service import SUPER_ADMIN_EMAIL, ensure_admin_seed
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/admin/auth", tags=["Super Admin Auth"])


def _issue_admin_tokens(
    user: User,
    portal: str,
    assigned_project_ids: list[int] | None = None,
) -> AdminTokenResponse:
    claims = {
        "portal": portal,
        "is_super_admin": bool(user.is_super_admin and portal == "super_admin"),
        "email": user.email,
    }
    if assigned_project_ids is not None:
        claims["assigned_project_ids"] = assigned_project_ids

    access_token = create_access_token(str(user.id), claims)
    refresh_token = create_refresh_token(str(user.id), {"portal": portal})
    return AdminTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        admin=AdminUserProfile(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            portal=portal,
            is_super_admin=bool(user.is_super_admin and portal == "super_admin"),
            assigned_project_ids=assigned_project_ids,
        ),
    )


@router.post("/login", response_model=AdminTokenResponse)
def super_admin_login(
    payload: AdminLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Dedicated login endpoint for platform Super Admins only."""
    ensure_admin_seed(db)
    normalized = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Super Admin credentials.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin account is inactive.")
    if not user.is_super_admin:
        record_audit_log(
            db,
            account_id=None,
            actor_user_id=user.id,
            action="admin.login_denied",
            resource_type="auth",
            details={"reason": "non_super_admin_attempted_admin_login", "email": normalized},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer accounts cannot access the Super Admin portal.",
        )

    record_audit_log(
        db,
        account_id=None,
        actor_user_id=user.id,
        action="admin.login",
        resource_type="auth",
        resource_id=str(user.id),
        details={"portal": "super_admin"},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return _issue_admin_tokens(user, portal="super_admin")


@router.post("/tech-login", response_model=AdminTokenResponse)
def technical_team_login(
    payload: AdminLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Dedicated login endpoint for assigned Technical Team engineers (project-scoped)."""
    ensure_admin_seed(db)
    normalized = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid technical team credentials.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")

    member = (
        db.query(TechnicalTeamMember)
        .filter(TechnicalTeamMember.user_id == user.id, TechnicalTeamMember.is_active.is_(True))
        .first()
    )
    if not member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active Technical Team assignment found for this account.",
        )

    assigned_ids = [int(pid) for pid in (member.assigned_project_ids or [])]
    record_audit_log(
        db,
        account_id=None,
        actor_user_id=user.id,
        action="admin_tech.login",
        resource_type="auth",
        resource_id=str(member.id),
        details={"assigned_project_ids": assigned_ids},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return _issue_admin_tokens(user, portal="admin_tech", assigned_project_ids=assigned_ids)


@router.post("/demo-login", response_model=AdminTokenResponse)
def demo_super_admin_login(request: Request, db: Session = Depends(get_db)):
    """Sign into the seeded local Super Admin account for interactive evaluation."""
    admin_user = ensure_admin_seed(db)
    if not admin_user or admin_user.email != SUPER_ADMIN_EMAIL or not admin_user.is_super_admin:
        raise HTTPException(status_code=500, detail="Failed to initialize Super Admin seed account.")

    record_audit_log(
        db,
        account_id=None,
        actor_user_id=admin_user.id,
        action="admin.demo_login",
        resource_type="auth",
        resource_id=str(admin_user.id),
        details={"portal": "super_admin", "is_demo": True},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return _issue_admin_tokens(admin_user, portal="super_admin")


@router.post("/refresh", response_model=AdminTokenResponse)
def refresh_admin_token(payload: AdminRefreshRequest, db: Session = Depends(get_db)):
    """Refresh Super Admin or Technical Team access token while re-checking privileges."""
    decoded = decode_token(payload.refresh_token, expected_type="refresh")
    portal = decoded.get("portal")
    if portal not in ("super_admin", "admin_tech"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin portal refresh token required.",
        )
    try:
        user_id = int(decoded["sub"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Active user not found.")

    if portal == "super_admin":
        if not user.is_super_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin privileges revoked.")
        return _issue_admin_tokens(user, portal="super_admin")

    member = (
        db.query(TechnicalTeamMember)
        .filter(TechnicalTeamMember.user_id == user.id, TechnicalTeamMember.is_active.is_(True))
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Technical team membership inactive.")
    return _issue_admin_tokens(
        user,
        portal="admin_tech",
        assigned_project_ids=[int(pid) for pid in (member.assigned_project_ids or [])],
    )


@router.get("/me", response_model=AdminUserProfile)
def get_admin_profile(ctx: AdminAuthContext = Depends(require_admin_or_tech)):
    return AdminUserProfile(
        id=ctx.user.id,
        email=ctx.user.email,
        full_name=ctx.user.full_name,
        portal=ctx.portal,
        is_super_admin=bool(ctx.user.is_super_admin and ctx.portal == "super_admin"),
        assigned_project_ids=ctx.assigned_project_ids,
    )


@router.post("/logout")
def admin_logout(
    request: Request,
    ctx: AdminAuthContext = Depends(require_admin_or_tech),
    db: Session = Depends(get_db),
):
    record_audit_log(
        db,
        account_id=None,
        actor_user_id=ctx.user.id,
        action=f"{ctx.portal}.logout",
        resource_type="auth",
        resource_id=str(ctx.user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Admin session closed cleanly."}
