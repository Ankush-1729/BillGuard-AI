from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session
from app.models import (
    Account,
    AccountMember,
    Camera,
    Device,
    Invoice,
    Location,
    Organization,
    PersonDetectionEvent,
    PersonProfile,
    PosIntegration,
    PosTransaction,
    RecognitionLog,
    StaffAttendanceEvent,
    StaffProfile,
    Subscription,
    User,
    VisitorEvent,
    VisitorProfile,
    VisitorVisit,
    ConsentRecord,
)
from app.security.encryption import encrypt_json
from app.security.passwords import hash_password


DEMO_OWNER_EMAIL = "aarav@apexhospitality.in"


def ensure_demo_workspace(db: Session) -> tuple[User, AccountMember]:
    """
    Idempotently create the demo tenant workspace with realistic demo telemetry.
    All hardware devices and POS integrations remain truthfully marked status='Pending'
    and is_demo=True until real hardware or POS APIs are paired.
    """
    user = db.query(User).filter(User.email == DEMO_OWNER_EMAIL).first()
    if user:
        membership = (
            db.query(AccountMember)
            .filter(AccountMember.user_id == user.id)
            .first()
        )
        if membership:
            from app.services.hospitality_service import ensure_demo_hospitality_data

            ensure_demo_hospitality_data(db, membership.account_id)
            return user, membership

    account = Account(
        name="Apex Hospitality & Retail Group",
        slug="apex-demo-group",
        approval_status="approved",
    )
    db.add(account)
    db.flush()

    user = User(
        email=DEMO_OWNER_EMAIL,
        full_name="Aarav Mehta",
        hashed_password=hash_password("DemoPass@2026"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    owner_member = AccountMember(
        account_id=account.id,
        user_id=user.id,
        role="customer_account_owner",
        status="Active",
    )
    db.add(owner_member)

    org = Organization(
        account_id=account.id,
        name="Apex Hospitality & Retail",
        industry="Retail & Hospitality",
        region="West & South India",
    )
    db.add(org)
    db.flush()

    loc1 = Location(
        account_id=account.id,
        organization_id=org.id,
        name="Apex Retail Flagship",
        industry="Retail",
        city="Bengaluru",
        address="100 Feet Road, Indiranagar",
        pincode="560038",
        timezone="Asia/Kolkata",
        occupancy_capacity=120,
    )
    loc2 = Location(
        account_id=account.id,
        organization_id=org.id,
        name="Harbor Bistro & Lounge",
        industry="Restaurant",
        city="Mumbai",
        address="Carter Road, Bandra West",
        pincode="400050",
        timezone="Asia/Kolkata",
        occupancy_capacity=80,
    )
    loc3 = Location(
        account_id=account.id,
        organization_id=org.id,
        name="Crestview Suites & Lobby",
        industry="Hotel",
        city="Pune",
        address="Koregaon Park Annexe",
        pincode="411001",
        timezone="Asia/Kolkata",
        occupancy_capacity=90,
    )
    db.add_all([loc1, loc2, loc3])
    db.flush()

    # Demo Cameras (truthfully marked status="Pending", is_demo=True)
    cam_specs = [
        ("BG-CAM-001", "Main Entrance AI Dome", loc1.id, "Main Entrance"),
        ("BG-CAM-002", "Bistro Patio Entry Cam", loc2.id, "Patio Entrance"),
        ("BG-CAM-003", "Hotel Lobby Reception Cam", loc3.id, "Lobby Concourse"),
    ]
    cameras: list[Camera] = []
    for code, name, loc_id, zone in cam_specs:
        dev = Device(
            account_id=account.id,
            organization_id=org.id,
            location_id=loc_id,
            device_code=code,
            name=name,
            kind="camera",
            device_type="IP Camera",
            status="Pending",
            is_demo=True,
        )
        db.add(dev)
        db.flush()
        cam = Camera(
            device_id=dev.id,
            account_id=account.id,
            location_id=loc_id,
            zone=zone,
            model_name="BillGuard Vision Edge (RTSP/ONVIF)",
            supports_occupancy=True,
        )
        db.add(cam)
        cameras.append(cam)
    db.flush()

    # Demo POS Integrations (truthfully marked status="Pending", is_demo=True)
    pos1 = PosIntegration(
        account_id=account.id,
        organization_id=org.id,
        location_id=loc1.id,
        terminal_code="BG-POS-001",
        terminal_label="POS Terminal 1",
        provider_name="Demo POS Provider 1",
        status="Pending",
        is_demo=True,
    )
    pos2 = PosIntegration(
        account_id=account.id,
        organization_id=org.id,
        location_id=loc1.id,
        terminal_code="BG-POS-002",
        terminal_label="POS Terminal 2",
        provider_name="Demo POS Provider 2",
        status="Pending",
        is_demo=True,
    )
    db.add_all([pos1, pos2])
    db.flush()

    # Seed realistic today demo hourly visitor & POS data matching 500 visitors / ₹87,500 / 175 txns
    # Anchor to the location's local calendar day (Asia/Kolkata) so all 12 hours align cleanly
    try:
        tz_ist = ZoneInfo("Asia/Kolkata")
    except Exception:
        tz_ist = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(timezone.utc).astimezone(tz_ist)
    today_start = now_ist.replace(hour=9, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    hourly_rows = [
        (0, 22, 12, 2100, 1400, 4, 3),
        (1, 34, 26, 3400, 2100, 6, 5),
        (2, 45, 38, 4600, 2900, 9, 6),
        (3, 58, 49, 6200, 4300, 12, 9),
        (4, 52, 54, 5600, 3900, 11, 8),
        (5, 36, 41, 3800, 2700, 8, 5),
        (6, 32, 35, 3200, 2300, 7, 4),
        (7, 41, 36, 4300, 3200, 9, 6),
        (8, 54, 44, 5500, 3500, 10, 8),
        (9, 64, 52, 6800, 4700, 13, 10),
        (10, 40, 46, 4200, 2800, 8, 6),
        (11, 22, 25, 2300, 1700, 5, 3),
    ]
    tx_counter = 9001
    for idx, (hr_offset, entries, exits, p1_amt, p2_amt, p1_cnt, p2_cnt) in enumerate(hourly_rows):
        ts = today_start + timedelta(hours=hr_offset)
        cam = cameras[idx % len(cameras)]
        db.add(
            VisitorEvent(
                account_id=account.id,
                location_id=cam.location_id,
                camera_id=cam.id,
                external_event_id=f"DEMO-VIS-{hr_offset:02d}",
                entries_count=entries,
                exits_count=exits,
                occupancy_estimate=max(0, entries - exits + 10),
                is_demo=True,
                occurred_at=ts,
            )
        )
        # Split each hour's POS1 and POS2 sales into individual demo transactions
        per_p1 = round(p1_amt / p1_cnt, 2)
        for i in range(p1_cnt):
            amt = per_p1 if i < p1_cnt - 1 else round(p1_amt - per_p1 * (p1_cnt - 1), 2)
            db.add(
                PosTransaction(
                    account_id=account.id,
                    location_id=pos1.location_id,
                    integration_id=pos1.id,
                    external_tx_id=f"TXN-DEMO-{tx_counter}",
                    gross_amount=amt,
                    refunded_amount=0,
                    net_amount=amt,
                    currency="INR",
                    payment_method="UPI" if i % 2 == 0 else "Card",
                    status="completed",
                    is_demo=True,
                    occurred_at=ts + timedelta(minutes=(i * 4) % 55),
                )
            )
            tx_counter += 1

        per_p2 = round(p2_amt / p2_cnt, 2)
        for i in range(p2_cnt):
            amt = per_p2 if i < p2_cnt - 1 else round(p2_amt - per_p2 * (p2_cnt - 1), 2)
            db.add(
                PosTransaction(
                    account_id=account.id,
                    location_id=pos2.location_id,
                    integration_id=pos2.id,
                    external_tx_id=f"TXN-DEMO-{tx_counter}",
                    gross_amount=amt,
                    refunded_amount=0,
                    net_amount=amt,
                    currency="INR",
                    payment_method="Card" if i % 2 == 0 else "UPI",
                    status="completed",
                    is_demo=True,
                    occurred_at=ts + timedelta(minutes=(i * 5) % 55),
                )
            )
            tx_counter += 1

    # Demo Subscription & Invoices
    sub = Subscription(
        account_id=account.id,
        plan_name="Growth Multi-Site",
        status="active",
        max_locations=5,
        max_cameras=12,
        monthly_price_inr=14999,
    )
    db.add(sub)
    db.flush()

    db.add_all(
        [
            Invoice(
                account_id=account.id,
                subscription_id=sub.id,
                invoice_number="INV-2026-12",
                period_label="Dec 1 – Dec 31, 2026",
                amount_inr=14999,
                status="Demo Invoice",
            ),
            Invoice(
                account_id=account.id,
                subscription_id=sub.id,
                invoice_number="INV-2026-11",
                period_label="Nov 1 – Nov 30, 2026",
                amount_inr=14999,
                status="Paid",
            ),
        ]
    )

    # Seed Section 14 Demo Recognition Profiles (Visitor, Staff, Consent, Logs)
    # Staff STF-0001: 5 entries, 5 exits, 0 visitor contribution
    staff_person = PersonProfile(account_id=account.id, person_code="PER-0001", category="staff")
    db.add(staff_person)
    db.flush()
    staff1 = StaffProfile(
        account_id=account.id,
        person_profile_id=staff_person.id,
        staff_code="STF-0001",
        display_name="Priya Nair",
        role_title="Operations Manager",
        authorized_location_ids=[loc1.id, loc2.id],
        consent_granted=True,
        exclude_from_visitor_stats=True,
        is_demo=True,
    )
    db.add(staff1)
    db.flush()
    db.add(
        ConsentRecord(
            account_id=account.id,
            person_profile_id=staff_person.id,
            subject_type="staff",
            consent_status="granted",
            retention_days=365,
        )
    )
    for idx in range(5):
        t_in = today_start + timedelta(hours=idx)
        t_out = t_in + timedelta(minutes=45)
        db.add(
            StaffAttendanceEvent(
                account_id=account.id,
                location_id=loc1.id,
                staff_profile_id=staff1.id,
                camera_id=cameras[0].id,
                event_type="entry",
                confidence_score=0.94,
                is_demo=True,
                occurred_at=t_in,
            )
        )
        db.add(
            StaffAttendanceEvent(
                account_id=account.id,
                location_id=loc1.id,
                staff_profile_id=staff1.id,
                camera_id=cameras[0].id,
                event_type="exit",
                confidence_score=0.92,
                is_demo=True,
                occurred_at=t_out,
            )
        )

    # Pseudonymous Demo Visitors (VIS-0001..VIS-0004: 2 returning, 2 first-time)
    vis_specs = [
        ("PER-0002", "VIS-0001", 3, True),
        ("PER-0003", "VIS-0002", 2, True),
        ("PER-0004", "VIS-0003", 1, False),
        ("PER-0005", "VIS-0004", 1, False),
    ]
    for idx, (pcode, vcode, vcount, is_ret) in enumerate(vis_specs):
        vp_person = PersonProfile(account_id=account.id, person_code=pcode, category="visitor")
        db.add(vp_person)
        db.flush()
        vp = VisitorProfile(
            account_id=account.id,
            person_profile_id=vp_person.id,
            visitor_code=vcode,
            visit_count=vcount,
            is_returning=is_ret,
            consent_granted=True,
            is_demo=True,
            first_seen_at=today_start - timedelta(days=2 if is_ret else 0),
            last_seen_at=today_start + timedelta(hours=idx + 1),
        )
        db.add(vp)
        db.flush()
        db.add(
            ConsentRecord(
                account_id=account.id,
                person_profile_id=vp_person.id,
                subject_type="visitor",
                consent_status="granted",
                retention_days=30,
            )
        )
        det = PersonDetectionEvent(
            account_id=account.id,
            location_id=loc1.id,
            camera_id=cameras[0].id,
            track_id=f"TRK-DEMO-{idx+1}",
            external_event_id=f"DEMO-REC-{idx+1}",
            direction="entry",
            classification="visitor",
            person_profile_id=vp_person.id,
            confidence_score=0.89,
            processing_mode="recognized",
            is_demo=True,
            occurred_at=today_start + timedelta(hours=idx + 1),
        )
        db.add(det)
        db.flush()
        exit_det_id = None
        exited_ts = None
        if idx < 3:
            exited_ts = today_start + timedelta(hours=idx + 1, minutes=32)
            exit_det = PersonDetectionEvent(
                account_id=account.id,
                location_id=loc1.id,
                camera_id=cameras[0].id,
                track_id=f"TRK-DEMO-EX-{idx+1}",
                external_event_id=f"DEMO-REC-EX-{idx+1}",
                direction="exit",
                classification="visitor",
                person_profile_id=vp_person.id,
                confidence_score=0.87,
                processing_mode="recognized",
                is_demo=True,
                occurred_at=exited_ts,
            )
            db.add(exit_det)
            db.flush()
            exit_det_id = exit_det.id
        db.add(
            VisitorVisit(
                account_id=account.id,
                location_id=loc1.id,
                visitor_profile_id=vp.id,
                camera_id=cameras[0].id,
                entry_event_id=det.id,
                exit_event_id=exit_det_id,
                visit_type="returning" if is_ret else "first_time",
                entered_at=today_start + timedelta(hours=idx + 1),
                exited_at=exited_ts,
                is_demo=True,
            )
        )

    # Demo Recognition Accuracy Logs (matches, low-confidence, anonymous fallback)
    db.add_all(
        [
            RecognitionLog(
                account_id=account.id,
                location_id=loc1.id,
                camera_id=cameras[0].id,
                track_id="TRK-DEMO-1",
                outcome="matched_visitor",
                confidence_score=0.89,
                threshold_used=0.68,
                reason="Pseudonymous returning visitor VIS-0001 (Demo)",
                is_demo=True,
            ),
            RecognitionLog(
                account_id=account.id,
                location_id=loc1.id,
                camera_id=cameras[0].id,
                track_id="TRK-DEMO-STF",
                outcome="matched_staff",
                confidence_score=0.94,
                threshold_used=0.72,
                reason="Matched STF-0001; excluded from visitor count (Demo)",
                is_demo=True,
            ),
            RecognitionLog(
                account_id=account.id,
                location_id=loc1.id,
                camera_id=cameras[0].id,
                track_id="TRK-DEMO-LOW",
                outcome="unmatched_low_confidence",
                confidence_score=0.39,
                threshold_used=0.68,
                reason="Mask / occlusion below threshold; did not force match (Demo)",
                is_demo=True,
            ),
            RecognitionLog(
                account_id=account.id,
                location_id=loc1.id,
                camera_id=cameras[0].id,
                track_id="TRK-DEMO-ANON",
                outcome="anonymous_fallback",
                confidence_score=0.0,
                threshold_used=0.0,
                reason="Anonymous counting mode without biometric match (Demo)",
                is_demo=True,
            ),
        ]
    )

    from app.services.hospitality_service import ensure_demo_hospitality_data

    db.commit()
    ensure_demo_hospitality_data(db, account.id)
    db.refresh(user)
    db.refresh(owner_member)
    return user, owner_member
