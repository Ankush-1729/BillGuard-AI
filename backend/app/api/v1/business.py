from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import (
    AccountMember,
    Camera,
    Device,
    Invoice,
    Location,
    Organization,
    PosIntegration,
    Subscription,
    User,
)
from app.schemas.business import (
    LocationCreate,
    LocationResponse,
    OrganizationCreate,
    OrganizationResponse,
    TeamMemberCreate,
    TeamMemberResponse,
)
from app.security.deps import (
    ALL_ROLES,
    AuthContext,
    filter_authorized_location_ids,
    get_current_auth,
    require_roles,
)
from app.security.passwords import hash_password
from app.services.audit_service import record_audit_log
from app.api.v1.recognition import enroll_staff_record

router = APIRouter(tags=["Business & Multi-Tenancy"])


@router.get("/organizations", response_model=list[OrganizationResponse])
def list_organizations(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    query = db.query(Organization).filter(Organization.account_id == auth.account_id)
    if auth.allowed_organization_ids is not None and auth.role not in (
        "platform_super_admin",
        "customer_account_owner",
    ):
        query = query.filter(Organization.id.in_(auth.allowed_organization_ids or [-1]))
    return query.order_by(Organization.id.asc()).all()


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization(
    payload: OrganizationCreate,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin")
    ),
    db: Session = Depends(get_db),
):
    org = Organization(
        account_id=auth.account_id,
        name=payload.name.strip(),
        industry=payload.industry.strip(),
        region=payload.region,
    )
    db.add(org)
    db.flush()
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="organization.create",
        resource_type="organization",
        resource_id=str(org.id),
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("/locations", response_model=list[LocationResponse])
def list_locations(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    locs = (
        db.query(Location)
        .filter(Location.account_id == auth.account_id)
        .order_by(Location.id.asc())
        .all()
    )
    allowed_ids = set(filter_authorized_location_ids(auth, [loc.id for loc in locs]))
    result: list[LocationResponse] = []
    for loc in locs:
        if loc.id not in allowed_ids:
            continue
        cam_cnt = (
            db.query(Camera)
            .filter(Camera.account_id == auth.account_id, Camera.location_id == loc.id)
            .count()
        )
        pos_cnt = (
            db.query(PosIntegration)
            .filter(
                PosIntegration.account_id == auth.account_id,
                PosIntegration.location_id == loc.id,
            )
            .count()
        )
        result.append(
            LocationResponse(
                id=loc.id,
                account_id=loc.account_id,
                organization_id=loc.organization_id,
                name=loc.name,
                industry=loc.industry,
                city=loc.city,
                address=loc.address,
                pincode=loc.pincode,
                timezone=loc.timezone,
                occupancy_capacity=loc.occupancy_capacity,
                cameras_count=cam_cnt,
                pos_terminals_count=pos_cnt,
            )
        )
    return result


@router.post(
    "/locations",
    response_model=LocationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_location(
    payload: LocationCreate,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "regional_manager")
    ),
    db: Session = Depends(get_db),
):
    org = (
        db.query(Organization)
        .filter(
            Organization.id == payload.organization_id,
            Organization.account_id == auth.account_id,
        )
        .first()
    )
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")

    loc = Location(
        account_id=auth.account_id,
        organization_id=org.id,
        name=payload.name.strip(),
        industry=payload.industry.strip(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        pincode=payload.pincode.strip() if payload.pincode else None,
        timezone=payload.timezone.strip(),
        occupancy_capacity=payload.occupancy_capacity,
    )
    db.add(loc)
    db.flush()
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="location.create",
        resource_type="location",
        resource_id=str(loc.id),
    )
    db.commit()
    db.refresh(loc)
    return LocationResponse(
        id=loc.id,
        account_id=loc.account_id,
        organization_id=loc.organization_id,
        name=loc.name,
        industry=loc.industry,
        city=loc.city,
        address=loc.address,
        pincode=loc.pincode,
        timezone=loc.timezone,
        occupancy_capacity=loc.occupancy_capacity,
        cameras_count=0,
        pos_terminals_count=0,
    )


@router.get("/team", response_model=list[TeamMemberResponse])
def list_team_members(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AccountMember, User)
        .join(User, User.id == AccountMember.user_id)
        .filter(AccountMember.account_id == auth.account_id)
        .order_by(AccountMember.id.desc())
        .all()
    )
    return [
        TeamMemberResponse(
            id=member.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=member.role,
            allowed_location_ids=member.allowed_location_ids,
            status=member.status,
            has_reference_photos=bool(member.reference_photos),
            reference_photos=member.reference_photos,
        )
        for member, user in rows
    ]


@router.post("/team", response_model=TeamMemberResponse, status_code=status.HTTP_201_CREATED)
def add_team_member(
    payload: TeamMemberCreate,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin")
    ),
    db: Session = Depends(get_db),
):
    if payload.role not in ALL_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Allowed roles: {', '.join(ALL_ROLES)}",
        )

    if payload.allowed_location_ids:
        valid_count = (
            db.query(Location)
            .filter(
                Location.account_id == auth.account_id,
                Location.id.in_(payload.allowed_location_ids),
            )
            .count()
        )
        if valid_count != len(set(payload.allowed_location_ids)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more location IDs do not belong to your account.",
            )

    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user:
        user = User(
            email=payload.email.lower(),
            full_name=payload.full_name.strip(),
            hashed_password=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.flush()

    existing_member = (
        db.query(AccountMember)
        .filter(
            AccountMember.account_id == auth.account_id,
            AccountMember.user_id == user.id,
        )
        .first()
    )
    if existing_member:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this account.",
        )

    member = AccountMember(
        account_id=auth.account_id,
        user_id=user.id,
        role=payload.role,
        allowed_location_ids=payload.allowed_location_ids,
        reference_photos=payload.reference_photos,
        status="Active",
    )
    db.add(member)
    db.flush()

    # Automatically enroll staff biometric recognition profile when 3-angle reference photos are uploaded
    if payload.reference_photos:
        enroll_staff_record(
            db,
            account_id=auth.account_id,
            display_name=user.full_name,
            role_title=payload.role.replace("_", " ").title(),
            authorized_location_ids=payload.allowed_location_ids,
            consent_granted=True,
            retention_days=365,
            angle_images=payload.reference_photos,
            account_member_id=member.id,
        )

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="team.add_member",
        resource_type="account_member",
        resource_id=str(member.id),
    )
    db.commit()
    db.refresh(member)

    return TeamMemberResponse(
        id=member.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=member.role,
        allowed_location_ids=member.allowed_location_ids,
        status=member.status,
        has_reference_photos=bool(member.reference_photos),
        reference_photos=member.reference_photos,
    )


@router.get("/billing")
def get_billing_overview(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    sub = db.query(Subscription).filter(Subscription.account_id == auth.account_id).first()
    invoices = (
        db.query(Invoice)
        .filter(Invoice.account_id == auth.account_id)
        .order_by(Invoice.id.desc())
        .all()
    )
    locations_count = db.query(Location).filter(Location.account_id == auth.account_id).count()
    registered_cameras = (
        db.query(Device)
        .filter(Device.account_id == auth.account_id, Device.kind == "camera")
        .count()
    )
    online_cameras = (
        db.query(Device)
        .filter(
            Device.account_id == auth.account_id,
            Device.kind == "camera",
            Device.status == "Online",
        )
        .count()
    )

    return {
        "subscription": {
            "plan_name": sub.plan_name if sub else "Starter",
            "status": sub.status if sub else "active",
            "max_locations": sub.max_locations if sub else 3,
            "max_cameras": sub.max_cameras if sub else 6,
            "monthly_price_inr": float(sub.monthly_price_inr) if sub else 1000.0,
        },
        "usage": {
            "registered_locations": locations_count,
            "registered_cameras": registered_cameras,
            "connected_cameras": online_cameras,
        },
        "invoices": [
            {
                "id": inv.invoice_number,
                "date": inv.issued_at.strftime("%b %d, %Y"),
                "period": inv.period_label,
                "amount": float(inv.amount_inr),
                "status": inv.status,
                "plan": sub.plan_name if sub else "Plan",
            }
            for inv in invoices
        ],
    }
