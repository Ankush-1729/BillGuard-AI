from sqlalchemy.orm import Session
from app.models.analytics_billing import AuditLog


def record_audit_log(
    db: Session,
    *,
    account_id: int | None,
    actor_user_id: int | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        account_id=account_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=details,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
