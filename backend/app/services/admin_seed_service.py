from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models import (
    Account,
    AccountMember,
    AdminExpense,
    AdminOrder,
    AdminProject,
    AuditLog,
    Invoice,
    Payment,
    PlatformSetting,
    Subscription,
    SupportTicket,
    TechnicalTeam,
    TechnicalTeamMember,
    User,
)
from app.security.passwords import hash_password
from app.services.seed_service import ensure_demo_workspace

SUPER_ADMIN_EMAIL = "admin@billguard.ai"
TECH_DEMO_EMAIL = "tech@billguard.ai"


def ensure_admin_seed(db: Session) -> User:
    """
    Idempotently seed the Super Admin user, optional demo technical engineer,
    pending customer approval sample, and realistic demo operational/financial records.
    All demo items carry is_demo=True so the Super Admin portal can label them clearly.
    """
    _, demo_member = ensure_demo_workspace(db)
    demo_account_id = demo_member.account_id

    admin_user = db.query(User).filter(User.email == SUPER_ADMIN_EMAIL).first()
    if not admin_user:
        admin_user = User(
            email=SUPER_ADMIN_EMAIL,
            full_name="Ankush Anand (Platform Owner)",
            hashed_password=hash_password("SuperAdmin@2026"),
            is_active=True,
            is_super_admin=True,
        )
        db.add(admin_user)
        db.flush()
    elif not admin_user.is_super_admin:
        admin_user.is_super_admin = True
        db.flush()

    # Check if demo admin workspace data has already been seeded
    if db.query(AdminOrder).filter(AdminOrder.order_code == "ORD-DEMO-1001").first():
        db.commit()
        return admin_user

    # Pending customer onboarding account for /admin/approvals demo
    pending_account = db.query(Account).filter(Account.slug == "metro-bus-pending").first()
    if not pending_account:
        pending_account = Account(
            name="Metro Transit & Bus Fleet Ops (Demo)",
            slug="metro-bus-pending",
            approval_status="pending",
            notes="Awaiting KYC & fleet camera onboarding verification (Demo).",
        )
        db.add(pending_account)
        db.flush()

        pending_owner = User(
            email="fleet.ops@metrotransit.demo",
            full_name="Rohan Deshmukh",
            hashed_password=hash_password("DemoFleet@2026"),
            is_active=True,
            is_super_admin=False,
        )
        db.add(pending_owner)
        db.flush()
        db.add(
            AccountMember(
                account_id=pending_account.id,
                user_id=pending_owner.id,
                role="customer_account_owner",
                status="Pending",
            )
        )
        pending_sub = Subscription(
            account_id=pending_account.id,
            plan_name="Fleet & Transit Enterprise",
            status="trialing",
            max_locations=10,
            max_cameras=24,
            monthly_price_inr=24999,
        )
        db.add(pending_sub)
        db.flush()
        pending_inv = Invoice(
            account_id=pending_account.id,
            subscription_id=pending_sub.id,
            invoice_number="INV-DEMO-2026-14",
            period_label="Dec 15 – Jan 14, 2027",
            amount_inr=24999,
            status="Pending",
        )
        db.add(pending_inv)
        db.flush()

    # Record a real Payment against Apex Hospitality paid invoice INV-2026-11 if missing
    paid_inv = db.query(Invoice).filter(Invoice.invoice_number == "INV-2026-11").first()
    if paid_inv and not db.query(Payment).filter(Payment.payment_ref == "PAY-DEMO-9001").first():
        db.add(
            Payment(
                account_id=demo_account_id,
                invoice_id=paid_inv.id,
                payment_ref="PAY-DEMO-9001",
                amount_inr=paid_inv.amount_inr,
                method="Razorpay Corporate UPI",
                status="succeeded",
            )
        )

    # Demo Orders
    db.add_all(
        [
            AdminOrder(
                order_code="ORD-DEMO-1001",
                account_id=demo_account_id,
                order_type="hardware_kit",
                description="4x Edge AI Dome Cameras + NVR Gateway Kit (Demo)",
                amount_inr=64000,
                payment_status="paid",
                order_status="fulfilled",
                is_demo=True,
            ),
            AdminOrder(
                order_code="ORD-DEMO-1002",
                account_id=pending_account.id,
                order_type="onboarding",
                description="Bus Cabin Camera + Mobile POS Sync Bundle (Demo)",
                amount_inr=42500,
                payment_status="pending",
                order_status="pending",
                is_demo=True,
            ),
        ]
    )

    # Demo Platform Expenses
    today = date.today()
    db.add_all(
        [
            AdminExpense(
                expense_code="EXP-DEMO-501",
                category="Cloud & GPU Inference",
                vendor="AWS / Cloud Hosting (Demo)",
                description="Monthly vision inference & database cluster hosting (Demo)",
                amount_inr=12500,
                incurred_date=today - timedelta(days=5),
                status="paid",
                is_demo=True,
            ),
            AdminExpense(
                expense_code="EXP-DEMO-502",
                category="Hardware Logistics",
                vendor="EdgeCam Supply India (Demo)",
                description="Camera mounts & PoE switches procurement (Demo)",
                amount_inr=9800,
                incurred_date=today - timedelta(days=2),
                status="paid",
                is_demo=True,
            ),
        ]
    )

    # Demo Technical Teams
    team_vision = TechnicalTeam(
        name="Vision & Edge Deployment",
        specialty="IP Cameras, YOLO Edge & RTSP",
        lead_name="Vikram Joshi",
        is_active=True,
        is_demo=True,
    )
    team_pos = TechnicalTeam(
        name="POS & Transit Integrations",
        specialty="POS Webhooks & Bus Fleet Telemetry",
        lead_name="Meera Krishnan",
        is_active=True,
        is_demo=True,
    )
    db.add_all([team_vision, team_pos])
    db.flush()

    # Demo Projects (PRJ-DEMO-001 and PRJ-DEMO-002)
    prj1 = AdminProject(
        project_code="PRJ-DEMO-001",
        account_id=demo_account_id,
        assigned_team_id=team_vision.id,
        title="Apex Flagship Multi-Angle Camera Rollout (Demo)",
        scope_summary="Install 2 entry/exit AI cameras and verify Pine Labs POS reconciliation.",
        status="in_progress",
        target_date=str(today + timedelta(days=10)),
        is_demo=True,
    )
    prj2 = AdminProject(
        project_code="PRJ-DEMO-002",
        account_id=pending_account.id,
        assigned_team_id=team_pos.id,
        title="Metro Transit Bus Cabin Onboarding (Demo)",
        scope_summary="Provision bus gateway kit and boarding gate AI counter.",
        status="planned",
        target_date=str(today + timedelta(days=21)),
        is_demo=True,
    )
    db.add_all([prj1, prj2])
    db.flush()

    # Demo Technical Team Engineer user restricted to prj1 ONLY
    tech_user = db.query(User).filter(User.email == TECH_DEMO_EMAIL).first()
    if not tech_user:
        tech_user = User(
            email=TECH_DEMO_EMAIL,
            full_name="Vikram Joshi (Deployment Engineer)",
            hashed_password=hash_password("TechPass@2026"),
            is_active=True,
            is_super_admin=False,
        )
        db.add(tech_user)
        db.flush()

    db.add(
        TechnicalTeamMember(
            team_id=team_vision.id,
            user_id=tech_user.id,
            full_name=tech_user.full_name,
            email=TECH_DEMO_EMAIL,
            role_title="Lead Edge Engineer",
            assigned_project_ids=[prj1.id],
            is_active=True,
        )
    )

    # Demo Support Tickets
    db.add_all(
        [
            SupportTicket(
                ticket_code="TCK-DEMO-301",
                account_id=demo_account_id,
                assigned_team_id=team_vision.id,
                subject="Low-light threshold tuning for Evening Rush (Demo)",
                priority="medium",
                status="in_progress",
                is_demo=True,
            ),
            SupportTicket(
                ticket_code="TCK-DEMO-302",
                account_id=pending_account.id,
                assigned_team_id=team_pos.id,
                subject="KYB document review & SIM telemetry activation (Demo)",
                priority="high",
                status="open",
                is_demo=True,
            ),
        ]
    )

    # Platform Settings
    default_settings = [
        (
            "onboarding_policy",
            {"require_manual_approval": True, "default_trial_days": 14},
            "Controls whether new business accounts require Super Admin approval.",
        ),
        (
            "billing_tax_config",
            {"currency": "INR", "gst_rate_percent": 18, "auto_suspend_overdue_days": 15},
            "Platform currency, GST tax configuration, and overdue invoice grace period.",
        ),
        (
            "biometric_retention_policy",
            {"visitor_embedding_retention_days": 30, "require_consent_notice": True},
            "Global privacy policy defaults for face embeddings and camera notices.",
        ),
    ]
    for key, val, desc in default_settings:
        if not db.query(PlatformSetting).filter(PlatformSetting.key == key).first():
            db.add(
                PlatformSetting(
                    key=key,
                    value_json=val,
                    description=desc,
                    updated_by_user_id=admin_user.id,
                )
            )

    db.add(
        AuditLog(
            account_id=None,
            actor_user_id=admin_user.id,
            action="admin.seed_initialized",
            resource_type="platform",
            resource_id="billguard-admin",
            details_json={"is_demo": True, "seeded_projects": [prj1.project_code, prj2.project_code]},
        )
    )

    db.commit()
    return admin_user
