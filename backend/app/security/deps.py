from dataclasses import dataclass
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.analytics_billing import Subscription
from app.models.identity import Account, AccountMember, User
from app.security.jwt import decode_token

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {
    "platform_super_admin": 100,
    "customer_account_owner": 80,
    "fleet_owner": 80,
    "fleet_admin": 65,
    "organization_admin": 60,
    "route_manager": 45,
    "regional_manager": 40,
    "bus_manager": 30,
    "location_manager": 20,
    "driver": 15,
    "conductor": 15,
    "viewer": 10,
}

ALL_ROLES = tuple(ROLE_HIERARCHY.keys())


@dataclass
class AuthContext:
    user: User
    membership: AccountMember
    account_id: int
    role: str
    allowed_organization_ids: list[int] | None
    allowed_location_ids: list[int] | None


def get_current_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id = int(payload["sub"])
        account_id = int(payload["account_id"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")

    membership = (
        db.query(AccountMember)
        .filter(AccountMember.user_id == user.id, AccountMember.account_id == account_id)
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not belong to the requested tenant account.",
        )

    if not user.is_super_admin and membership.role != "platform_super_admin":
        account = db.query(Account).filter(Account.id == membership.account_id).first()
        if not account or account.approval_status != "approved" or membership.status != "Active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your workspace is pending Super Admin approval or has been suspended.",
            )
        active_sub = (
            db.query(Subscription)
            .filter(Subscription.account_id == account.id, Subscription.status == "active")
            .first()
        )
        if not active_sub:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="An active approved subscription is required to access BillGuard AI.",
            )

    return AuthContext(
        user=user,
        membership=membership,
        account_id=membership.account_id,
        role=membership.role,
        allowed_organization_ids=membership.allowed_organization_ids,
        allowed_location_ids=membership.allowed_location_ids,
    )


def require_roles(*allowed_roles: str):
    """Dependency enforcing role-based access control."""

    def _checker(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if auth.user.is_super_admin or auth.role == "platform_super_admin":
            return auth
        if auth.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{auth.role}' is not authorized for this action.",
            )
        return auth

    return _checker


def ensure_location_access(auth: AuthContext, location_id: int) -> None:
    """Enforce that restricted managers can only access their authorized locations."""
    if auth.user.is_super_admin or auth.role in ("platform_super_admin", "customer_account_owner", "fleet_owner", "organization_admin"):
        return
    if auth.allowed_location_ids is not None and location_id not in auth.allowed_location_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this business location.",
        )


def filter_authorized_location_ids(auth: AuthContext, candidate_ids: list[int]) -> list[int]:
    if auth.user.is_super_admin or auth.role in ("platform_super_admin", "customer_account_owner", "fleet_owner", "organization_admin"):
        return candidate_ids
    if auth.allowed_location_ids is None:
        return candidate_ids
    allowed = set(auth.allowed_location_ids)
    return [lid for lid in candidate_ids if lid in allowed]


from dataclasses import dataclass as _admin_dataclass
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session as _AdminSession
from app.database.session import get_db as _admin_get_db
from app.models.identity import User as _AdminUser
from app.security.jwt import decode_token as _admin_decode_token

_admin_bearer = HTTPBearer(auto_error=False)


@_admin_dataclass
class AdminAuthContext:
    user: _AdminUser
    portal: str  # "super_admin" | "admin_tech"
    assigned_project_ids: list[int] | None = None
    team_member_id: int | None = None


def _extract_admin_payload(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
        )
    return _admin_decode_token(credentials.credentials, expected_type="access")


def require_super_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_admin_bearer),
    db: _AdminSession = Depends(_admin_get_db),
) -> AdminAuthContext:
    """Strictly enforce platform Super Admin authorization (rejects ordinary customers)."""
    payload = _extract_admin_payload(credentials)
    if payload.get("portal") != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin portal token is required.",
        )
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication subject.",
        )
    user = db.query(_AdminUser).filter(_AdminUser.id == user_id, _AdminUser.is_active.is_(True)).first()
    if not user or not user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Super Admin privileges required.",
        )
    return AdminAuthContext(user=user, portal="super_admin", assigned_project_ids=None)


def require_admin_or_tech(
    credentials: HTTPAuthorizationCredentials | None = Depends(_admin_bearer),
    db: _AdminSession = Depends(_admin_get_db),
) -> AdminAuthContext:
    """Allow Super Admins or active Technical Team members scoped to assigned projects."""
    from app.models.admin import TechnicalTeamMember

    payload = _extract_admin_payload(credentials)
    portal = payload.get("portal")
    if portal not in ("super_admin", "admin_tech"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin or Technical Team portal token is required.",
        )
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication subject.",
        )
    user = db.query(_AdminUser).filter(_AdminUser.id == user_id, _AdminUser.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Active user not found.")

    if portal == "super_admin" and user.is_super_admin:
        return AdminAuthContext(user=user, portal="super_admin", assigned_project_ids=None)

    if portal == "admin_tech":
        member = (
            db.query(TechnicalTeamMember)
            .filter(TechnicalTeamMember.user_id == user.id, TechnicalTeamMember.is_active.is_(True))
            .first()
        )
        if not member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Active technical team assignment required.",
            )
        assigned = [int(pid) for pid in (member.assigned_project_ids or [])]
        return AdminAuthContext(
            user=user,
            portal="admin_tech",
            assigned_project_ids=assigned,
            team_member_id=member.id,
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Platform Admin or Technical Team authorization required.",
    )


def ensure_project_access(ctx: AdminAuthContext, project_id: int) -> None:
    """Restrict technical team members to their explicitly assigned projects."""
    if ctx.portal == "super_admin" and ctx.user.is_super_admin:
        return
    allowed = set(ctx.assigned_project_ids or [])
    if project_id not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are only authorized for your assigned projects.",
        )
