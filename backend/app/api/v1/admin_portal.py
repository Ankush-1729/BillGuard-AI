from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import (
    Account,
    AccountMember,
    AdminExpense,
    AdminOrder,
    AdminProject,
    AuditLog,
    Bus,
    Camera,
    Fleet,
    Invoice,
    Location,
    Payment,
    PlatformSetting,
    Subscription,
    SupportTicket,
    TechnicalTeam,
    TechnicalTeamMember,
    User,
)
from app.schemas.admin import (
    AdminExpenseCreateRequest,
    AdminOrderCreateRequest,
    AdminOrderUpdateRequest,
    AdminPaymentRecordRequest,
    AdminProjectCreateRequest,
    AdminProjectUpdateRequest,
    AdminSubscriptionUpdateRequest,
    CustomerApprovalActionRequest,
    PlatformSettingUpdateRequest,
    SupportTicketCreateRequest,
    SupportTicketUpdateRequest,
    TechnicalTeamCreateRequest,
    TechnicalTeamMemberCreateRequest,
    TechnicalTeamMemberProjectsRequest,
)
from app.security.deps import (
    AdminAuthContext,
    ensure_project_access,
    require_admin_or_tech,
    require_super_admin,
)
from app.security.passwords import hash_password
from app.services.admin_seed_service import ensure_admin_seed
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/admin", tags=["Super Admin Portal"])

DEMO_ACCOUNT_SLUGS = {"apex-demo-group", "metro-bus-pending"}


def _account_name_map(db: Session) -> dict[int, str]:
    return {acc.id: acc.name for acc in db.query(Account).all()}


def _is_demo_account(account: Account | None) -> bool:
    return bool(account and account.slug in DEMO_ACCOUNT_SLUGS)


@router.get("/dashboard/summary")
def get_admin_dashboard_summary(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)

    accounts = db.query(Account).all()
    subscriptions = db.query(Subscription).all()
    orders = db.query(AdminOrder).order_by(AdminOrder.created_at.desc()).all()
    invoices = db.query(Invoice).all()
    payments = db.query(Payment).all()
    expenses = db.query(AdminExpense).all()

    total_customers = len(accounts)
    pending_approvals = sum(1 for a in accounts if a.approval_status == "pending")
    active_subscriptions = sum(1 for s in subscriptions if s.status == "active")
    total_orders = len(orders)
    pending_orders = sum(1 for o in orders if o.order_status in ("pending", "approved", "in_progress"))

    mrr_inr = sum(float(s.monthly_price_inr) for s in subscriptions if s.status == "active")
    collected_sub_payments = sum(float(p.amount_inr) for p in payments if p.status == "succeeded")
    collected_order_revenue = sum(float(o.amount_inr) for o in orders if o.payment_status == "paid")
    collected_revenue_inr = collected_sub_payments + collected_order_revenue

    outstanding_invoices = sum(float(inv.amount_inr) for inv in invoices if inv.status.lower() != "paid")
    outstanding_orders = sum(
        float(o.amount_inr)
        for o in orders
        if o.payment_status != "paid" and o.order_status != "cancelled"
    )
    outstanding_payments_inr = outstanding_invoices + outstanding_orders

    total_expenses_inr = sum(float(e.amount_inr) for e in expenses)
    net_profit_inr = collected_revenue_inr - total_expenses_inr

    name_map = {a.id: a.name for a in accounts}
    has_demo_data = (
        any(_is_demo_account(a) for a in accounts)
        or any(o.is_demo for o in orders)
        or any(e.is_demo for e in expenses)
    )

    recent_audit = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )

    return {
        "has_demo_data": has_demo_data,
        "kpis": {
            "total_customers": total_customers,
            "pending_approvals": pending_approvals,
            "active_subscriptions": active_subscriptions,
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "monthly_recurring_revenue_inr": round(mrr_inr, 2),
            "collected_revenue_inr": round(collected_revenue_inr, 2),
            "outstanding_payments_inr": round(outstanding_payments_inr, 2),
            "total_expenses_inr": round(total_expenses_inr, 2),
            "net_profit_inr": round(net_profit_inr, 2),
            "total_buses": int(db.query(func.count(Bus.id)).scalar() or 0),
            "running_buses": int(db.query(func.count(Bus.id)).filter(Bus.tracking_status == "running").scalar() or 0),
        },
        "breakdown": {
            "collected_subscription_payments_inr": round(collected_sub_payments, 2),
            "collected_order_revenue_inr": round(collected_order_revenue, 2),
            "outstanding_invoices_inr": round(outstanding_invoices, 2),
            "outstanding_orders_inr": round(outstanding_orders, 2),
        },
        "pending_accounts": [
            {
                "id": a.id,
                "name": a.name,
                "slug": a.slug,
                "approval_status": a.approval_status,
                "notes": a.notes,
                "is_demo": _is_demo_account(a),
                "created_at": a.created_at,
            }
            for a in accounts
            if a.approval_status == "pending"
        ],
        "recent_orders": [
            {
                "id": o.id,
                "order_code": o.order_code,
                "account_id": o.account_id,
                "customer_name": name_map.get(o.account_id, f"Account #{o.account_id}"),
                "order_type": o.order_type,
                "description": o.description,
                "amount_inr": float(o.amount_inr),
                "payment_status": o.payment_status,
                "order_status": o.order_status,
                "is_demo": o.is_demo,
                "created_at": o.created_at,
            }
            for o in orders[:5]
        ],
        "recent_audit_logs": [
            {
                "id": log.id,
                "action": log.action,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "created_at": log.created_at,
            }
            for log in recent_audit
        ],
    }


@router.get("/customers")
def list_customers(
    approval_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    q = db.query(Account).order_by(Account.created_at.desc())
    if approval_status:
        q = q.filter(Account.approval_status == approval_status)
    accounts = q.all()

    subscriptions = {s.account_id: s for s in db.query(Subscription).all()}
    loc_counts = dict(
        db.query(Location.account_id, func.count(Location.id)).group_by(Location.account_id).all()
    )
    cam_counts = dict(
        db.query(Camera.account_id, func.count(Camera.id)).group_by(Camera.account_id).all()
    )
    bus_counts = dict(
        db.query(Bus.account_id, func.count(Bus.id)).group_by(Bus.account_id).all()
    )

    owners: dict[int, tuple[str, str]] = {}
    owner_rows = (
        db.query(AccountMember, User)
        .join(User, AccountMember.user_id == User.id)
        .filter(AccountMember.role == "customer_account_owner")
        .all()
    )
    for member, user in owner_rows:
        owners[member.account_id] = (user.full_name, user.email)

    search_lower = search.lower().strip() if search else None
    items = []
    for acc in accounts:
        owner_name, owner_email = owners.get(acc.id, ("Unassigned", ""))
        if search_lower and (
            search_lower not in acc.name.lower()
            and search_lower not in acc.slug.lower()
            and search_lower not in owner_email.lower()
            and search_lower not in owner_name.lower()
        ):
            continue
        sub = subscriptions.get(acc.id)
        items.append(
            {
                "id": acc.id,
                "name": acc.name,
                "slug": acc.slug,
                "approval_status": acc.approval_status,
                "notes": acc.notes,
                "owner_name": owner_name,
                "owner_email": owner_email,
                "plan_name": sub.plan_name if sub else "No Subscription",
                "subscription_status": sub.status if sub else "none",
                "monthly_price_inr": float(sub.monthly_price_inr) if sub else 0.0,
                "locations_count": int(loc_counts.get(acc.id, 0)),
                "cameras_count": int(cam_counts.get(acc.id, 0)),
                "buses_count": int(bus_counts.get(acc.id, 0)),
                "max_buses": int(sub.max_buses) if sub else 150,
                "is_demo": _is_demo_account(acc),
                "created_at": acc.created_at,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/approvals")
def list_approvals(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    return list_customers(approval_status=None, search=None, ctx=ctx, db=db)


@router.patch("/approvals/{account_id}")
def update_customer_approval(
    account_id: int,
    payload: CustomerApprovalActionRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer account not found.")

    previous_status = account.approval_status
    account.approval_status = payload.approval_status
    if payload.notes is not None:
        account.notes = payload.notes

    member_status_map = {
        "approved": "Active",
        "pending": "Pending",
        "rejected": "Rejected",
        "suspended": "Suspended",
    }
    owners = (
        db.query(AccountMember)
        .filter(AccountMember.account_id == account_id, AccountMember.role == "customer_account_owner")
        .all()
    )
    for owner in owners:
        owner.status = member_status_map[payload.approval_status]

    # Sync Subscription status with Super Admin approval decision
    sub_status_map = {
        "approved": "active",
        "pending": "pending",
        "rejected": "cancelled",
        "suspended": "suspended",
    }
    subs = db.query(Subscription).filter(Subscription.account_id == account_id).all()
    if subs:
        for sub in subs:
            sub.status = sub_status_map[payload.approval_status]
    elif payload.approval_status == "approved":
        db.add(
            Subscription(
                account_id=account_id,
                plan_name="Starter",
                status="active",
                max_locations=3,
                max_cameras=6,
                monthly_price_inr=1000,
            )
        )

    record_audit_log(
        db,
        account_id=account.id,
        actor_user_id=ctx.user.id,
        action=f"admin.customer_{payload.approval_status}",
        resource_type="account",
        resource_id=str(account.id),
        details={
            "previous_status": previous_status,
            "new_status": payload.approval_status,
            "notes": account.notes,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(account)
    return {
        "id": account.id,
        "name": account.name,
        "approval_status": account.approval_status,
        "notes": account.notes,
    }


@router.get("/orders")
def list_orders(
    order_status: str | None = Query(default=None),
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    name_map = _account_name_map(db)
    q = db.query(AdminOrder).order_by(AdminOrder.created_at.desc())
    if order_status:
        q = q.filter(AdminOrder.order_status == order_status)
    rows = q.all()
    return {
        "items": [
            {
                "id": o.id,
                "order_code": o.order_code,
                "account_id": o.account_id,
                "customer_name": name_map.get(o.account_id, f"Account #{o.account_id}"),
                "order_type": o.order_type,
                "description": o.description,
                "amount_inr": float(o.amount_inr),
                "payment_status": o.payment_status,
                "order_status": o.order_status,
                "is_demo": o.is_demo,
                "created_at": o.created_at,
                "updated_at": o.updated_at,
            }
            for o in rows
        ]
    }


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    payload: AdminOrderCreateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == payload.account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer account not found.")

    code = f"ORD-{uuid.uuid4().hex[:6].upper()}"
    order = AdminOrder(
        order_code=code,
        account_id=account.id,
        order_type=payload.order_type,
        description=payload.description,
        amount_inr=payload.amount_inr,
        payment_status=payload.payment_status,
        order_status=payload.order_status,
        is_demo=False,
    )
    db.add(order)
    db.flush()

    record_audit_log(
        db,
        account_id=account.id,
        actor_user_id=ctx.user.id,
        action="admin.order_created",
        resource_type="admin_order",
        resource_id=order.order_code,
        details={"amount_inr": payload.amount_inr, "order_type": payload.order_type},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(order)
    return {
        "id": order.id,
        "order_code": order.order_code,
        "account_id": order.account_id,
        "customer_name": account.name,
        "order_type": order.order_type,
        "description": order.description,
        "amount_inr": float(order.amount_inr),
        "payment_status": order.payment_status,
        "order_status": order.order_status,
        "is_demo": order.is_demo,
        "created_at": order.created_at,
    }


@router.patch("/orders/{order_id}")
def update_order(
    order_id: int,
    payload: AdminOrderUpdateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    order = db.query(AdminOrder).filter(AdminOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    changes = {}
    if payload.order_status is not None and payload.order_status != order.order_status:
        changes["order_status"] = {"from": order.order_status, "to": payload.order_status}
        order.order_status = payload.order_status
    if payload.payment_status is not None and payload.payment_status != order.payment_status:
        changes["payment_status"] = {"from": order.payment_status, "to": payload.payment_status}
        order.payment_status = payload.payment_status
    if payload.description is not None:
        order.description = payload.description
        changes["description"] = payload.description

    record_audit_log(
        db,
        account_id=order.account_id,
        actor_user_id=ctx.user.id,
        action="admin.order_updated",
        resource_type="admin_order",
        resource_id=order.order_code,
        details=changes,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(order)
    return {
        "id": order.id,
        "order_code": order.order_code,
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "description": order.description,
        "updated_at": order.updated_at,
    }


@router.get("/revenue")
def get_revenue_overview(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    name_map = _account_name_map(db)
    invoices = db.query(Invoice).order_by(Invoice.issued_at.desc()).all()
    payments = db.query(Payment).order_by(Payment.paid_at.desc()).all()
    orders = db.query(AdminOrder).all()

    collected_payments = sum(float(p.amount_inr) for p in payments if p.status == "succeeded")
    collected_orders = sum(float(o.amount_inr) for o in orders if o.payment_status == "paid")
    outstanding_invoices = sum(float(i.amount_inr) for i in invoices if i.status.lower() != "paid")
    outstanding_orders = sum(
        float(o.amount_inr) for o in orders if o.payment_status != "paid" and o.order_status != "cancelled"
    )

    return {
        "summary": {
            "collected_revenue_inr": round(collected_payments + collected_orders, 2),
            "collected_payments_inr": round(collected_payments, 2),
            "collected_orders_inr": round(collected_orders, 2),
            "outstanding_payments_inr": round(outstanding_invoices + outstanding_orders, 2),
        },
        "invoices": [
            {
                "id": inv.id,
                "account_id": inv.account_id,
                "customer_name": name_map.get(inv.account_id, f"Account #{inv.account_id}"),
                "invoice_number": inv.invoice_number,
                "period_label": inv.period_label,
                "amount_inr": float(inv.amount_inr),
                "status": inv.status,
                "is_demo": inv.invoice_number.startswith("INV-DEMO") or inv.status == "Demo Invoice",
                "issued_at": inv.issued_at,
            }
            for inv in invoices
        ],
        "payments": [
            {
                "id": p.id,
                "account_id": p.account_id,
                "customer_name": name_map.get(p.account_id, f"Account #{p.account_id}"),
                "invoice_id": p.invoice_id,
                "payment_ref": p.payment_ref,
                "amount_inr": float(p.amount_inr),
                "method": p.method,
                "status": p.status,
                "is_demo": p.payment_ref.startswith("PAY-DEMO"),
                "paid_at": p.paid_at,
            }
            for p in payments
        ],
    }


@router.post("/revenue/payments", status_code=status.HTTP_201_CREATED)
def record_payment(
    payload: AdminPaymentRecordRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == payload.account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer account not found.")

    invoice = None
    if payload.invoice_id is not None:
        invoice = db.query(Invoice).filter(Invoice.id == payload.invoice_id, Invoice.account_id == account.id).first()
    else:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.account_id == account.id, Invoice.status != "Paid")
            .order_by(Invoice.issued_at.desc())
            .first()
        )
        if not invoice:
            invoice = (
                db.query(Invoice)
                .filter(Invoice.account_id == account.id)
                .order_by(Invoice.issued_at.desc())
                .first()
            )
    if not invoice:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No invoice found for this account to attach payment.",
        )

    payment = Payment(
        account_id=account.id,
        invoice_id=invoice.id,
        payment_ref=f"PAY-{uuid.uuid4().hex[:8].upper()}",
        amount_inr=payload.amount_inr,
        method=payload.provider,
        status=payload.status,
    )
    db.add(payment)
    if payload.status == "succeeded":
        invoice.status = "Paid"

    record_audit_log(
        db,
        account_id=account.id,
        actor_user_id=ctx.user.id,
        action="admin.payment_recorded",
        resource_type="payment",
        resource_id=payment.payment_ref,
        details={"invoice_id": invoice.id, "amount_inr": payload.amount_inr, "status": payload.status},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(payment)
    return {
        "id": payment.id,
        "payment_ref": payment.payment_ref,
        "invoice_id": invoice.id,
        "invoice_status": invoice.status,
        "amount_inr": float(payment.amount_inr),
        "status": payment.status,
    }


@router.get("/expenses")
def list_expenses(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    rows = db.query(AdminExpense).order_by(AdminExpense.incurred_date.desc(), AdminExpense.id.desc()).all()
    total_inr = sum(float(e.amount_inr) for e in rows)
    return {
        "total_expenses_inr": round(total_inr, 2),
        "items": [
            {
                "id": e.id,
                "expense_code": e.expense_code,
                "category": e.category,
                "vendor": e.vendor,
                "description": e.description,
                "amount_inr": float(e.amount_inr),
                "incurred_date": e.incurred_date,
                "status": e.status,
                "is_demo": e.is_demo,
            }
            for e in rows
        ],
    }


@router.post("/expenses", status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: AdminExpenseCreateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    expense = AdminExpense(
        expense_code=f"EXP-{uuid.uuid4().hex[:6].upper()}",
        category=payload.category,
        vendor=payload.vendor,
        description=payload.description,
        amount_inr=payload.amount_inr,
        incurred_date=payload.incurred_date,
        status=payload.status,
        is_demo=False,
    )
    db.add(expense)
    db.flush()
    record_audit_log(
        db,
        account_id=None,
        actor_user_id=ctx.user.id,
        action="admin.expense_created",
        resource_type="admin_expense",
        resource_id=expense.expense_code,
        details={"category": payload.category, "amount_inr": payload.amount_inr},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(expense)
    return {
        "id": expense.id,
        "expense_code": expense.expense_code,
        "category": expense.category,
        "vendor": expense.vendor,
        "description": expense.description,
        "amount_inr": float(expense.amount_inr),
        "incurred_date": expense.incurred_date,
        "status": expense.status,
        "is_demo": expense.is_demo,
    }


@router.get("/teams")
def list_technical_teams(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    teams = db.query(TechnicalTeam).order_by(TechnicalTeam.id.asc()).all()
    members = db.query(TechnicalTeamMember).order_by(TechnicalTeamMember.id.asc()).all()
    projects = {p.id: {"id": p.id, "project_code": p.project_code, "title": p.title} for p in db.query(AdminProject).all()}

    members_by_team: dict[int, list[dict]] = {}
    for m in members:
        proj_ids = [int(pid) for pid in (m.assigned_project_ids or [])]
        members_by_team.setdefault(m.team_id, []).append(
            {
                "id": m.id,
                "team_id": m.team_id,
                "user_id": m.user_id,
                "full_name": m.full_name,
                "email": m.email,
                "role_title": m.role_title,
                "assigned_project_ids": proj_ids,
                "assigned_projects": [projects[pid] for pid in proj_ids if pid in projects],
                "is_active": m.is_active,
            }
        )

    return {
        "teams": [
            {
                "id": t.id,
                "name": t.name,
                "specialty": t.specialty,
                "lead_name": t.lead_name,
                "is_active": t.is_active,
                "is_demo": t.is_demo,
                "members": members_by_team.get(t.id, []),
            }
            for t in teams
        ]
    }


@router.post("/teams", status_code=status.HTTP_201_CREATED)
def create_technical_team(
    payload: TechnicalTeamCreateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    if db.query(TechnicalTeam).filter(TechnicalTeam.name == payload.name).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Technical team name already exists.")
    team = TechnicalTeam(
        name=payload.name,
        specialty=payload.specialty,
        lead_name=payload.lead_name,
        is_active=True,
        is_demo=False,
    )
    db.add(team)
    db.flush()
    record_audit_log(
        db,
        account_id=None,
        actor_user_id=ctx.user.id,
        action="admin.team_created",
        resource_type="technical_team",
        resource_id=str(team.id),
        details={"name": team.name},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(team)
    return {"id": team.id, "name": team.name, "specialty": team.specialty, "lead_name": team.lead_name}


@router.post("/teams/members", status_code=status.HTTP_201_CREATED)
def add_technical_team_member(
    payload: TechnicalTeamMemberCreateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    team = db.query(TechnicalTeam).filter(TechnicalTeam.id == payload.team_id).first()
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Technical team not found.")

    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user and payload.password:
        user = User(
            email=normalized_email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            is_active=True,
            is_super_admin=False,
        )
        db.add(user)
        db.flush()

    member = TechnicalTeamMember(
        team_id=team.id,
        user_id=user.id if user else None,
        full_name=payload.full_name,
        email=normalized_email,
        role_title=payload.role_title,
        assigned_project_ids=payload.assigned_project_ids,
        is_active=True,
    )
    db.add(member)
    db.flush()
    record_audit_log(
        db,
        account_id=None,
        actor_user_id=ctx.user.id,
        action="admin.team_member_added",
        resource_type="technical_team_member",
        resource_id=str(member.id),
        details={"team_id": team.id, "assigned_project_ids": payload.assigned_project_ids},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(member)
    return {
        "id": member.id,
        "team_id": member.team_id,
        "full_name": member.full_name,
        "email": member.email,
        "assigned_project_ids": member.assigned_project_ids or [],
    }


@router.patch("/teams/members/{member_id}/projects")
def assign_member_projects(
    member_id: int,
    payload: TechnicalTeamMemberProjectsRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    member = db.query(TechnicalTeamMember).filter(TechnicalTeamMember.id == member_id).first()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found.")
    member.assigned_project_ids = payload.assigned_project_ids
    record_audit_log(
        db,
        account_id=None,
        actor_user_id=ctx.user.id,
        action="admin.team_member_projects_updated",
        resource_type="technical_team_member",
        resource_id=str(member.id),
        details={"assigned_project_ids": payload.assigned_project_ids},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": member.id, "assigned_project_ids": member.assigned_project_ids}


@router.get("/projects")
def list_projects(
    ctx: AdminAuthContext = Depends(require_admin_or_tech),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    name_map = _account_name_map(db)
    team_map = {t.id: t.name for t in db.query(TechnicalTeam).all()}

    q = db.query(AdminProject).order_by(AdminProject.created_at.desc())
    if ctx.portal == "admin_tech":
        allowed = ctx.assigned_project_ids or []
        if not allowed:
            return {"items": [], "scoped_portal": ctx.portal}
        q = q.filter(AdminProject.id.in_(allowed))

    rows = q.all()
    return {
        "scoped_portal": ctx.portal,
        "items": [
            {
                "id": p.id,
                "project_code": p.project_code,
                "account_id": p.account_id,
                "customer_name": name_map.get(p.account_id, f"Account #{p.account_id}"),
                "assigned_team_id": p.assigned_team_id,
                "assigned_team_name": team_map.get(p.assigned_team_id) if p.assigned_team_id else None,
                "title": p.title,
                "scope_summary": p.scope_summary,
                "status": p.status,
                "target_date": p.target_date,
                "is_demo": p.is_demo,
                "created_at": p.created_at,
            }
            for p in rows
        ],
    }


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: AdminProjectCreateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == payload.account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer account not found.")

    project = AdminProject(
        project_code=f"PRJ-{uuid.uuid4().hex[:6].upper()}",
        account_id=account.id,
        assigned_team_id=payload.assigned_team_id,
        title=payload.title,
        scope_summary=payload.scope_summary,
        status=payload.status,
        target_date=payload.target_date,
        is_demo=False,
    )
    db.add(project)
    db.flush()
    record_audit_log(
        db,
        account_id=account.id,
        actor_user_id=ctx.user.id,
        action="admin.project_created",
        resource_type="admin_project",
        resource_id=project.project_code,
        details={"title": project.title, "assigned_team_id": payload.assigned_team_id},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(project)
    return {"id": project.id, "project_code": project.project_code, "title": project.title, "status": project.status}


@router.get("/projects/{project_id}")
def get_project_detail(
    project_id: int,
    ctx: AdminAuthContext = Depends(require_admin_or_tech),
    db: Session = Depends(get_db),
):
    ensure_project_access(ctx, project_id)
    project = db.query(AdminProject).filter(AdminProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return {
        "id": project.id,
        "project_code": project.project_code,
        "account_id": project.account_id,
        "assigned_team_id": project.assigned_team_id,
        "title": project.title,
        "scope_summary": project.scope_summary,
        "status": project.status,
        "target_date": project.target_date,
        "is_demo": project.is_demo,
    }


@router.patch("/projects/{project_id}")
def update_project(
    project_id: int,
    payload: AdminProjectUpdateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_admin_or_tech),
    db: Session = Depends(get_db),
):
    ensure_project_access(ctx, project_id)
    project = db.query(AdminProject).filter(AdminProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if payload.assigned_team_id is not None and ctx.portal != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admins can reassign technical teams.",
        )

    if payload.assigned_team_id is not None:
        project.assigned_team_id = payload.assigned_team_id
    if payload.status is not None:
        project.status = payload.status
    if payload.scope_summary is not None:
        project.scope_summary = payload.scope_summary
    if payload.target_date is not None:
        project.target_date = payload.target_date

    record_audit_log(
        db,
        account_id=project.account_id,
        actor_user_id=ctx.user.id,
        action=f"{ctx.portal}.project_updated",
        resource_type="admin_project",
        resource_id=project.project_code,
        details={"status": project.status},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": project.id, "project_code": project.project_code, "status": project.status}


@router.get("/subscriptions")
def list_subscriptions(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    accounts = {a.id: a for a in db.query(Account).all()}
    subs = db.query(Subscription).order_by(Subscription.id.asc()).all()
    return {
        "items": [
            {
                "id": s.id,
                "account_id": s.account_id,
                "customer_name": accounts[s.account_id].name if s.account_id in accounts else f"Account #{s.account_id}",
                "plan_name": s.plan_name,
                "status": s.status,
                "max_locations": s.max_locations,
                "max_cameras": s.max_cameras,
                "max_buses": getattr(s, "max_buses", 150),
                "monthly_price_inr": float(s.monthly_price_inr),
                "is_demo": _is_demo_account(accounts.get(s.account_id)),
                "created_at": s.created_at,
            }
            for s in subs
        ]
    }


@router.patch("/subscriptions/{subscription_id}")
def update_subscription(
    subscription_id: int,
    payload: AdminSubscriptionUpdateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    sub = db.query(Subscription).filter(Subscription.id == subscription_id).first()
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found.")

    if payload.plan_name is not None:
        sub.plan_name = payload.plan_name
    if payload.status is not None:
        sub.status = payload.status
    if payload.max_locations is not None:
        sub.max_locations = payload.max_locations
    if payload.max_cameras is not None:
        sub.max_cameras = payload.max_cameras
    if payload.max_buses is not None:
        sub.max_buses = payload.max_buses
        for fl in db.query(Fleet).filter(Fleet.account_id == sub.account_id).all():
            fl.max_buses = payload.max_buses
    if payload.monthly_price_inr is not None:
        sub.monthly_price_inr = payload.monthly_price_inr

    record_audit_log(
        db,
        account_id=sub.account_id,
        actor_user_id=ctx.user.id,
        action="admin.subscription_updated",
        resource_type="subscription",
        resource_id=str(sub.id),
        details={
            "plan_name": sub.plan_name,
            "status": sub.status,
            "max_buses": getattr(sub, "max_buses", 150),
            "monthly_price_inr": float(sub.monthly_price_inr),
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "id": sub.id,
        "plan_name": sub.plan_name,
        "status": sub.status,
        "max_buses": getattr(sub, "max_buses", 150),
        "monthly_price_inr": float(sub.monthly_price_inr),
    }


@router.get("/support")
def list_support_tickets(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    name_map = _account_name_map(db)
    team_map = {t.id: t.name for t in db.query(TechnicalTeam).all()}
    tickets = db.query(SupportTicket).order_by(SupportTicket.created_at.desc()).all()
    return {
        "items": [
            {
                "id": t.id,
                "ticket_code": t.ticket_code,
                "account_id": t.account_id,
                "customer_name": name_map.get(t.account_id, f"Account #{t.account_id}"),
                "assigned_team_id": t.assigned_team_id,
                "assigned_team_name": team_map.get(t.assigned_team_id) if t.assigned_team_id else None,
                "subject": t.subject,
                "priority": t.priority,
                "status": t.status,
                "is_demo": t.is_demo,
                "created_at": t.created_at,
                "updated_at": t.updated_at,
            }
            for t in tickets
        ]
    }


@router.post("/support", status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    payload: SupportTicketCreateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == payload.account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer account not found.")

    ticket = SupportTicket(
        ticket_code=f"TCK-{uuid.uuid4().hex[:6].upper()}",
        account_id=account.id,
        assigned_team_id=payload.assigned_team_id,
        subject=payload.subject,
        priority=payload.priority,
        status="open",
        is_demo=False,
    )
    db.add(ticket)
    db.flush()
    record_audit_log(
        db,
        account_id=account.id,
        actor_user_id=ctx.user.id,
        action="admin.ticket_created",
        resource_type="support_ticket",
        resource_id=ticket.ticket_code,
        details={"priority": ticket.priority},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": ticket.id, "ticket_code": ticket.ticket_code, "status": ticket.status}


@router.patch("/support/{ticket_id}")
def update_support_ticket(
    ticket_id: int,
    payload: SupportTicketUpdateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found.")

    if payload.assigned_team_id is not None:
        ticket.assigned_team_id = payload.assigned_team_id
    if payload.priority is not None:
        ticket.priority = payload.priority
    if payload.status is not None:
        ticket.status = payload.status

    record_audit_log(
        db,
        account_id=ticket.account_id,
        actor_user_id=ctx.user.id,
        action="admin.ticket_updated",
        resource_type="support_ticket",
        resource_id=ticket.ticket_code,
        details={"status": ticket.status, "priority": ticket.priority},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": ticket.id, "ticket_code": ticket.ticket_code, "status": ticket.status, "priority": ticket.priority}


@router.get("/settings")
def list_platform_settings(
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    rows = db.query(PlatformSetting).order_by(PlatformSetting.key.asc()).all()
    return {
        "items": [
            {
                "id": s.id,
                "key": s.key,
                "value_json": s.value_json,
                "description": s.description,
                "updated_at": s.updated_at,
            }
            for s in rows
        ]
    }


@router.put("/settings/{setting_key}")
def upsert_platform_setting(
    setting_key: str,
    payload: PlatformSettingUpdateRequest,
    request: Request,
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    setting = db.query(PlatformSetting).filter(PlatformSetting.key == setting_key).first()
    if not setting:
        setting = PlatformSetting(
            key=setting_key,
            value_json=payload.value_json,
            description=payload.description,
            updated_by_user_id=ctx.user.id,
        )
        db.add(setting)
    else:
        setting.value_json = payload.value_json
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_by_user_id = ctx.user.id

    record_audit_log(
        db,
        account_id=None,
        actor_user_id=ctx.user.id,
        action="admin.setting_updated",
        resource_type="platform_setting",
        resource_id=setting_key,
        details={"value_json": payload.value_json},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(setting)
    return {"key": setting.key, "value_json": setting.value_json, "description": setting.description}


@router.get("/audit-logs")
def list_audit_logs(
    action_prefix: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    ctx: AdminAuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    ensure_admin_seed(db)
    name_map = _account_name_map(db)
    users = {u.id: u.email for u in db.query(User).all()}
    q = db.query(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if action_prefix:
        q = q.filter(AuditLog.action.startswith(action_prefix))
    logs = q.limit(limit).all()
    return {
        "items": [
            {
                "id": log.id,
                "account_id": log.account_id,
                "customer_name": name_map.get(log.account_id) if log.account_id else "Platform",
                "actor_user_id": log.actor_user_id,
                "actor_email": users.get(log.actor_user_id, "system") if log.actor_user_id else "system",
                "action": log.action,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "details": log.details_json,
                "ip_address": log.ip_address,
                "created_at": log.created_at,
            }
            for log in logs
        ]
    }
