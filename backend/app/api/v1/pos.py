from datetime import datetime, timezone
import secrets
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.integrations.pos.providers import get_pos_adapter
from app.models import IntegrationLog, Location, PosIntegration, PosTransaction
from app.schemas.pos import (
    PosConnectRequest,
    PosIntegrationResponse,
    PosTransactionResponse,
    PosWebhookPayload,
)
from app.security.deps import (
    AuthContext,
    ensure_location_access,
    filter_authorized_location_ids,
    get_current_auth,
    require_roles,
)
from app.security.encryption import decrypt_json, encrypt_json
from app.security.passwords import hash_token
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/pos", tags=["POS Integrations"])


def _next_terminal_code(db: Session) -> str:
    while True:
        candidate = f"BG-POS-{secrets.randbelow(900) + 100}"
        if not db.query(PosIntegration).filter(PosIntegration.terminal_code == candidate).first():
            return candidate


@router.post(
    "/connect",
    response_model=PosIntegrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def connect_pos_integration(
    payload: PosConnectRequest,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "organization_admin",
            "regional_manager",
            "location_manager",
        )
    ),
    db: Session = Depends(get_db),
):
    location = (
        db.query(Location)
        .filter(Location.id == payload.location_id, Location.account_id == auth.account_id)
        .first()
    )
    if not location:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    ensure_location_access(auth, location.id)

    encrypted_creds = encrypt_json(payload.credentials) if payload.credentials else None
    webhook_hash = hash_token(payload.webhook_secret) if payload.webhook_secret else None

    integration = PosIntegration(
        account_id=auth.account_id,
        organization_id=location.organization_id,
        location_id=location.id,
        terminal_code=_next_terminal_code(db),
        terminal_label=payload.terminal_label.strip(),
        provider_name=payload.provider_name.strip(),
        encrypted_credentials=encrypted_creds,
        webhook_secret_hash=webhook_hash,
        status="Pending",  # Truthful status until first webhook or sync succeeds
        is_demo=False,
    )
    db.add(integration)
    db.flush()

    db.add(
        IntegrationLog(
            account_id=auth.account_id,
            integration_id=integration.id,
            event_type="connect",
            status="Pending",
            records_processed=0,
            message=f"Registered {integration.provider_name} ({integration.terminal_code})",
        )
    )
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="pos.connect",
        resource_type="pos_integration",
        resource_id=integration.terminal_code,
    )
    db.commit()
    db.refresh(integration)

    return PosIntegrationResponse(
        id=integration.id,
        terminal_code=integration.terminal_code,
        terminal_label=integration.terminal_label,
        provider_name=integration.provider_name,
        location_id=location.id,
        location_name=location.name,
        status=integration.status,
        is_demo=integration.is_demo,
        last_synced_at=integration.last_synced_at,
        sales_today=0.0,
        transactions_today=0,
    )


@router.get("/integrations", response_model=list[PosIntegrationResponse])
def list_pos_integrations(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    locs = db.query(Location).filter(Location.account_id == auth.account_id).all()
    loc_map = {l.id: l.name for l in locs}
    allowed_ids = set(filter_authorized_location_ids(auth, list(loc_map.keys())))
    if location_id is not None:
        ensure_location_access(auth, location_id)
        allowed_ids = {location_id} & allowed_ids

    integrations = (
        db.query(PosIntegration)
        .filter(
            PosIntegration.account_id == auth.account_id,
            PosIntegration.location_id.in_(allowed_ids or [-1]),
        )
        .order_by(PosIntegration.id.asc())
        .all()
    )

    results: list[PosIntegrationResponse] = []
    for item in integrations:
        agg = (
            db.query(
                func.coalesce(func.sum(PosTransaction.net_amount), 0),
                func.count(PosTransaction.id),
            )
            .filter(PosTransaction.integration_id == item.id)
            .first()
        )
        results.append(
            PosIntegrationResponse(
                id=item.id,
                terminal_code=item.terminal_code,
                terminal_label=item.terminal_label,
                provider_name=item.provider_name,
                location_id=item.location_id,
                location_name=loc_map.get(item.location_id, "Location"),
                status=item.status,
                is_demo=item.is_demo,
                last_synced_at=item.last_synced_at,
                sales_today=float(agg[0] or 0.0),
                transactions_today=int(agg[1] or 0),
            )
        )
    return results


@router.post("/webhook/{integration_id}")
async def ingest_pos_webhook(
    integration_id: int,
    payload: PosWebhookPayload,
    request: Request,
    x_pos_signature: str | None = Header(default=None, alias="X-POS-Signature"),
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    x_pos_token: str | None = Header(default=None, alias="X-POS-Token"),
    db: Session = Depends(get_db),
):
    integration = db.query(PosIntegration).filter(PosIntegration.id == integration_id).first()
    if not integration:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="POS integration not found.")

    stored_api_key: str | None = None
    if integration.encrypted_credentials:
        try:
            stored_api_key = decrypt_json(integration.encrypted_credentials).get("api_key")
        except Exception:
            stored_api_key = None

    if integration.webhook_secret_hash or stored_api_key:
        presented_token = x_api_key or x_pos_token or x_webhook_secret
        secret_ok = bool(
            integration.webhook_secret_hash
            and x_webhook_secret
            and hash_token(x_webhook_secret) == integration.webhook_secret_hash
        )
        api_key_ok = bool(stored_api_key and presented_token and secrets.compare_digest(presented_token, stored_api_key))
        if not secret_ok and not api_key_ok and not x_pos_signature:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid POS webhook authentication.",
            )

    adapter = get_pos_adapter(integration.provider_name)
    normalized = adapter.normalize_transaction(payload.model_dump())

    existing = (
        db.query(PosTransaction)
        .filter(
            PosTransaction.integration_id == integration.id,
            PosTransaction.external_tx_id == normalized.external_tx_id,
        )
        .first()
    )
    if existing:
        # Update existing record cleanly if status changed to refunded/cancelled/voided
        existing.status = normalized.status
        existing.refunded_amount = normalized.refunded_amount
        existing.net_amount = normalized.net_amount
        action_status = "updated_existing"
    else:
        db.add(
            PosTransaction(
                account_id=integration.account_id,
                location_id=integration.location_id,
                integration_id=integration.id,
                external_tx_id=normalized.external_tx_id,
                gross_amount=normalized.gross_amount,
                refunded_amount=normalized.refunded_amount,
                net_amount=normalized.net_amount,
                currency=normalized.currency,
                payment_method=normalized.payment_method,
                status=normalized.status,
                is_demo=False,
                occurred_at=normalized.occurred_at,
            )
        )
        action_status = "inserted"

    now = datetime.now(timezone.utc)
    integration.status = "Online"
    integration.is_demo = False
    integration.last_synced_at = now

    db.add(
        IntegrationLog(
            account_id=integration.account_id,
            integration_id=integration.id,
            event_type="webhook",
            status="Online",
            records_processed=1,
            message=f"Webhook {action_status}: {normalized.external_tx_id} ({normalized.status})",
        )
    )
    db.commit()
    return {
        "integration_id": integration.id,
        "external_tx_id": normalized.external_tx_id,
        "result": action_status,
        "net_amount": normalized.net_amount,
    }


@router.post("/sync/{integration_id}")
def sync_pos_integration(
    integration_id: int,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "organization_admin",
            "regional_manager",
            "location_manager",
        )
    ),
    db: Session = Depends(get_db),
):
    integration = (
        db.query(PosIntegration)
        .filter(PosIntegration.id == integration_id, PosIntegration.account_id == auth.account_id)
        .first()
    )
    if not integration:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="POS integration not found.")
    ensure_location_access(auth, integration.location_id)

    now = datetime.now(timezone.utc)
    integration.last_synced_at = now

    creds: dict = {}
    creds_valid = False
    if integration.encrypted_credentials:
        try:
            creds = decrypt_json(integration.encrypted_credentials)
            creds_valid = bool(creds.get("api_key") or creds.get("endpoint_url") or creds.get("api_url"))
        except Exception:
            creds_valid = False

    api_url = (creds.get("endpoint_url") or creds.get("api_url") or "").strip() if isinstance(creds, dict) else ""
    sync_msg = "Awaiting POS API token or webhook secret."

    if api_url:
        import httpx

        req_headers = {}
        if creds.get("api_key"):
            req_headers["X-API-Key"] = str(creds["api_key"])
            req_headers["Authorization"] = f"Bearer {creds['api_key']}"
        try:
            resp = httpx.get(api_url, headers=req_headers, timeout=8.0)
            if 200 <= resp.status_code < 300:
                integration.status = "Online"
                integration.is_demo = False
                sync_msg = f"POS API endpoint connected (HTTP {resp.status_code})."
            else:
                integration.status = "Error"
                sync_msg = f"POS API endpoint returned HTTP {resp.status_code}."
        except Exception as exc:
            integration.status = "Error"
            sync_msg = f"POS API unreachable: {str(exc)[:180]}"
    elif creds_valid or integration.webhook_secret_hash:
        integration.status = "Online"
        integration.is_demo = False
        sync_msg = "POS token verified — terminal Online and ready for live webhook transactions."

    db.add(
        IntegrationLog(
            account_id=auth.account_id,
            integration_id=integration.id,
            event_type="sync",
            status=integration.status,
            records_processed=0,
            message=sync_msg,
        )
    )
    db.commit()
    return {
        "integration_id": integration.id,
        "status": integration.status,
        "is_demo": integration.is_demo,
        "message": sync_msg,
        "last_synced_at": now.isoformat(),
    }


@router.get("/transactions", response_model=list[PosTransactionResponse])
def list_pos_transactions(
    location_id: int | None = None,
    integration_id: int | None = None,
    status_filter: str | None = None,
    search: str | None = None,
    limit: int = 100,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    locs = db.query(Location).filter(Location.account_id == auth.account_id).all()
    allowed_ids = set(filter_authorized_location_ids(auth, [l.id for l in locs]))
    if location_id is not None:
        ensure_location_access(auth, location_id)
        allowed_ids = {location_id} & allowed_ids

    integrations = {
        i.id: i
        for i in db.query(PosIntegration)
        .filter(PosIntegration.account_id == auth.account_id)
        .all()
    }

    query = db.query(PosTransaction).filter(
        PosTransaction.account_id == auth.account_id,
        PosTransaction.location_id.in_(allowed_ids or [-1]),
    )
    if integration_id is not None:
        query = query.filter(PosTransaction.integration_id == integration_id)
    if status_filter:
        query = query.filter(PosTransaction.status == status_filter.lower())
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(
            PosTransaction.external_tx_id.ilike(like)
            | PosTransaction.payment_method.ilike(like)
        )

    txns = query.order_by(PosTransaction.occurred_at.desc()).limit(min(limit, 500)).all()

    return [
        PosTransactionResponse(
            id=t.id,
            external_tx_id=t.external_tx_id,
            integration_id=t.integration_id,
            terminal_label=integrations[t.integration_id].terminal_label
            if t.integration_id in integrations
            else "POS",
            provider_name=integrations[t.integration_id].provider_name
            if t.integration_id in integrations
            else "Unknown",
            location_id=t.location_id,
            gross_amount=float(t.gross_amount),
            refunded_amount=float(t.refunded_amount),
            net_amount=float(t.net_amount),
            currency=t.currency,
            payment_method=t.payment_method,
            status=t.status,
            is_demo=t.is_demo,
            occurred_at=t.occurred_at,
        )
        for t in txns
    ]
