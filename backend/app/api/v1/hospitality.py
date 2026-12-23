from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import secrets
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import (
    BookingRecord,
    Camera,
    CameraZoneRule,
    Device,
    EvidenceClip,
    FaultAlert,
    Location,
    Room,
    RoomActivityEvent,
)
from app.schemas.hospitality import (
    BookingCreateRequest,
    BookingResponse,
    CameraZoneRuleCreateRequest,
    CameraZoneRuleResponse,
    EvidenceClipResponse,
    FaultAlertResponse,
    FaultAlertUpdateRequest,
    HardwareZoneActivityRequest,
    HospitalitySummaryResponse,
    RoomActivityIngestRequest,
    RoomCreateRequest,
    RoomResponse,
    SimulateCaseRequest,
)
from app.security.deps import (
    AuthContext,
    ensure_location_access,
    filter_authorized_location_ids,
    get_current_auth,
    require_roles,
)
from app.security.jwt import decode_token
from app.services.audit_service import record_audit_log
from app.services.hardware_service import verify_hardware_device
from app.services.hospitality_service import (
    generate_synthetic_cctv_clip,
    get_clip_abs_path,
    read_clip_frames_jpeg,
    reconcile_hospitality_faults,
    record_room_or_zone_activity,
)
from app.services.live_stream import live_frame_relay

router = APIRouter(prefix="/hospitality", tags=["Hospitality & Fault Detection"])


def _authorized_locs(auth: AuthContext, db: Session, location_id: int | None = None) -> list[int]:
    all_ids = [l.id for l in db.query(Location).filter(Location.account_id == auth.account_id).all()]
    allowed = filter_authorized_location_ids(auth, all_ids)
    if location_id is not None:
        ensure_location_access(auth, location_id)
        return [location_id] if location_id in allowed else []
    return allowed


def _authorize_clip_token(token: str | None, auth_header: str | None) -> int:
    raw = token
    if not raw and auth_header and auth_header.lower().startswith("bearer "):
        raw = auth_header[7:].strip()
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token.")
    payload = decode_token(raw, expected_type="access")
    try:
        return int(payload["account_id"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")


def _serialize_clip(clip: EvidenceClip, token: str | None = None) -> EvidenceClipResponse:
    q = f"?token={token}" if token else ""
    return EvidenceClipResponse(
        id=clip.id,
        clip_code=clip.clip_code,
        camera_id=clip.camera_id,
        camera_label=clip.camera_label,
        duration_sec=clip.duration_sec,
        fps=clip.fps,
        width=clip.width,
        height=clip.height,
        captured_at=clip.captured_at,
        stream_url=f"/api/v1/hospitality/clips/{clip.id}/stream{q}",
        thumbnail_url=f"/api/v1/hospitality/clips/{clip.id}/thumbnail{q}",
        video_url=f"/api/v1/hospitality/clips/{clip.id}/video{q}",
    )


def _serialize_alert(db: Session, alert: FaultAlert) -> FaultAlertResponse:
    loc = db.query(Location).filter(Location.id == alert.location_id).first()
    room = db.query(Room).filter(Room.id == alert.room_id).first() if alert.room_id else None
    booking = db.query(BookingRecord).filter(BookingRecord.id == alert.booking_id).first() if alert.booking_id else None
    cam = db.query(Camera).filter(Camera.id == alert.primary_camera_id).first() if alert.primary_camera_id else None
    dev = db.query(Device).filter(Device.id == cam.device_id).first() if cam else None

    clip_ids = alert.evidence_clip_ids or []
    clips = (
        db.query(EvidenceClip)
        .filter(EvidenceClip.account_id == alert.account_id, EvidenceClip.id.in_(clip_ids))
        .all()
        if clip_ids
        else []
    )
    clip_map = {c.id: c for c in clips}
    ordered_clips = [_serialize_clip(clip_map[cid]) for cid in clip_ids if cid in clip_map]

    return FaultAlertResponse(
        id=alert.id,
        alert_code=alert.alert_code,
        location_id=alert.location_id,
        location_name=loc.name if loc else "Property",
        room_id=alert.room_id,
        room_number=room.room_number if room else None,
        room_tier=room.room_tier if room else None,
        booking_id=alert.booking_id,
        booking_ref=booking.booking_ref if booking else None,
        case_type=alert.case_type,
        severity=alert.severity,
        status=alert.status,
        title=alert.title,
        summary=alert.summary,
        observed_days=alert.observed_days,
        logged_days=alert.logged_days,
        expected_amount=float(alert.expected_amount) if alert.expected_amount is not None else None,
        logged_amount=float(alert.logged_amount) if alert.logged_amount is not None else None,
        unaccounted_amount=float(alert.unaccounted_amount) if alert.unaccounted_amount is not None else None,
        timeline=alert.timeline_json,
        primary_camera_id=alert.primary_camera_id,
        primary_camera_code=dev.device_code if dev else None,
        primary_camera_name=dev.name if dev else None,
        clips=ordered_clips,
        detected_at=alert.detected_at,
        resolved_at=alert.resolved_at,
        resolution_note=alert.resolution_note,
        is_demo=alert.is_demo,
    )


@router.get("/summary", response_model=HospitalitySummaryResponse)
def get_hospitality_summary(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed = _authorized_locs(auth, db, location_id)
    if not allowed:
        return HospitalitySummaryResponse(
            open_alerts=0,
            critical_alerts=0,
            stay_duration_count=0,
            price_tier_count=0,
            unregistered_guest_count=0,
            restricted_intrusion_count=0,
            total_unaccounted_amount=0.0,
            total_rooms=0,
            active_bookings=0,
            evidence_clips_count=0,
        )

    alerts = (
        db.query(FaultAlert)
        .filter(FaultAlert.account_id == auth.account_id, FaultAlert.location_id.in_(allowed))
        .all()
    )
    open_list = [a for a in alerts if a.status in ("open", "acknowledged")]
    rooms_count = (
        db.query(Room)
        .filter(Room.account_id == auth.account_id, Room.location_id.in_(allowed), Room.is_active.is_(True))
        .count()
    )
    bookings_count = (
        db.query(BookingRecord)
        .filter(
            BookingRecord.account_id == auth.account_id,
            BookingRecord.location_id.in_(allowed),
            BookingRecord.status != "cancelled",
        )
        .count()
    )
    clips_count = (
        db.query(EvidenceClip)
        .filter(EvidenceClip.account_id == auth.account_id, EvidenceClip.location_id.in_(allowed))
        .count()
    )

    return HospitalitySummaryResponse(
        open_alerts=len(open_list),
        critical_alerts=sum(1 for a in open_list if a.severity == "critical"),
        stay_duration_count=sum(1 for a in open_list if a.case_type == "stay_duration_mismatch"),
        price_tier_count=sum(1 for a in open_list if a.case_type == "price_tier_mismatch"),
        unregistered_guest_count=sum(1 for a in open_list if a.case_type == "unregistered_guest"),
        restricted_intrusion_count=sum(1 for a in open_list if a.case_type == "restricted_intrusion"),
        total_unaccounted_amount=round(sum(float(a.unaccounted_amount or 0) for a in open_list), 2),
        total_rooms=rooms_count,
        active_bookings=bookings_count,
        evidence_clips_count=clips_count,
    )


@router.get("/alerts", response_model=list[FaultAlertResponse])
def list_fault_alerts(
    location_id: int | None = None,
    case_type: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed = _authorized_locs(auth, db, location_id)
    if not allowed:
        return []
    q = db.query(FaultAlert).filter(
        FaultAlert.account_id == auth.account_id,
        FaultAlert.location_id.in_(allowed),
    )
    if case_type and case_type != "all":
        q = q.filter(FaultAlert.case_type == case_type)
    if status_filter and status_filter != "all":
        q = q.filter(FaultAlert.status == status_filter)
    rows = q.order_by(FaultAlert.detected_at.desc(), FaultAlert.id.desc()).all()
    return [_serialize_alert(db, row) for row in rows]


@router.patch("/alerts/{alert_id}", response_model=FaultAlertResponse)
def update_fault_alert(
    alert_id: int,
    payload: FaultAlertUpdateRequest,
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
    alert = db.query(FaultAlert).filter(FaultAlert.id == alert_id, FaultAlert.account_id == auth.account_id).first()
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    ensure_location_access(auth, alert.location_id)

    alert.status = payload.status
    if payload.resolution_note is not None:
        alert.resolution_note = payload.resolution_note.strip() or None
    if payload.status in ("resolved", "dismissed"):
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by_user_id = auth.user.id
    else:
        alert.resolved_at = None
        alert.resolved_by_user_id = None

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action=f"hospitality.alert.{payload.status}",
        resource_type="fault_alert",
        resource_id=alert.alert_code,
    )
    db.commit()
    db.refresh(alert)
    return _serialize_alert(db, alert)


@router.post("/reconcile", response_model=list[FaultAlertResponse])
def trigger_reconciliation(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed = _authorized_locs(auth, db, location_id)
    emitted: list[FaultAlert] = []
    for loc_id in allowed:
        emitted.extend(reconcile_hospitality_faults(db, account_id=auth.account_id, location_id=loc_id))
    db.commit()
    return [_serialize_alert(db, a) for a in emitted]


@router.get("/rooms", response_model=list[RoomResponse])
def list_rooms(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed = _authorized_locs(auth, db, location_id)
    if not allowed:
        return []
    locs = {l.id: l.name for l in db.query(Location).filter(Location.id.in_(allowed)).all()}
    cams = db.query(Camera).filter(Camera.account_id == auth.account_id).all()
    devs = {d.id: d for d in db.query(Device).filter(Device.account_id == auth.account_id).all()}
    cam_names = {c.id: (devs[c.device_id].name if c.device_id in devs else c.zone) for c in cams}

    rooms = (
        db.query(Room)
        .filter(Room.account_id == auth.account_id, Room.location_id.in_(allowed), Room.is_active.is_(True))
        .order_by(Room.room_number.asc())
        .all()
    )
    return [
        RoomResponse(
            id=r.id,
            location_id=r.location_id,
            location_name=locs.get(r.location_id, "Property"),
            room_number=r.room_number,
            room_tier=r.room_tier,
            expected_nightly_rate=float(r.expected_nightly_rate),
            corridor_camera_id=r.corridor_camera_id,
            corridor_camera_name=cam_names.get(r.corridor_camera_id) if r.corridor_camera_id else None,
            reception_camera_id=r.reception_camera_id,
            reception_camera_name=cam_names.get(r.reception_camera_id) if r.reception_camera_id else None,
            is_active=r.is_active,
            is_demo=r.is_demo,
        )
        for r in rooms
    ]


@router.post("/rooms", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def create_room(
    payload: RoomCreateRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "regional_manager", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    loc = db.query(Location).filter(Location.id == payload.location_id, Location.account_id == auth.account_id).first()
    if not loc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    ensure_location_access(auth, loc.id)

    existing = (
        db.query(Room)
        .filter(Room.location_id == loc.id, Room.room_number == payload.room_number.strip())
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Room {payload.room_number} already exists.")

    room = Room(
        account_id=auth.account_id,
        location_id=loc.id,
        room_number=payload.room_number.strip(),
        room_tier=payload.room_tier.strip(),
        expected_nightly_rate=payload.expected_nightly_rate,
        corridor_camera_id=payload.corridor_camera_id,
        reception_camera_id=payload.reception_camera_id,
        is_demo=False,
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return RoomResponse(
        id=room.id,
        location_id=loc.id,
        location_name=loc.name,
        room_number=room.room_number,
        room_tier=room.room_tier,
        expected_nightly_rate=float(room.expected_nightly_rate),
        corridor_camera_id=room.corridor_camera_id,
        reception_camera_id=room.reception_camera_id,
        is_active=room.is_active,
        is_demo=room.is_demo,
    )


@router.get("/zone-rules", response_model=list[CameraZoneRuleResponse])
def list_zone_rules(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed = _authorized_locs(auth, db, location_id)
    if not allowed:
        return []
    cams = {c.id: c for c in db.query(Camera).filter(Camera.account_id == auth.account_id).all()}
    devs = {d.id: d for d in db.query(Device).filter(Device.account_id == auth.account_id).all()}
    rooms = {r.id: r for r in db.query(Room).filter(Room.account_id == auth.account_id).all()}

    rules = (
        db.query(CameraZoneRule)
        .filter(CameraZoneRule.account_id == auth.account_id, CameraZoneRule.location_id.in_(allowed))
        .order_by(CameraZoneRule.id.desc())
        .all()
    )
    out: list[CameraZoneRuleResponse] = []
    for r in rules:
        cam = cams.get(r.camera_id)
        dev = devs.get(cam.device_id) if cam else None
        rm = rooms.get(r.mapped_room_id) if r.mapped_room_id else None
        out.append(
            CameraZoneRuleResponse(
                id=r.id,
                location_id=r.location_id,
                camera_id=r.camera_id,
                camera_name=dev.name if dev else (cam.zone if cam else "Camera"),
                device_code=dev.device_code if dev else "CAM",
                zone_name=r.zone_name,
                zone_type=r.zone_type,
                mapped_room_id=r.mapped_room_id,
                mapped_room_number=rm.room_number if rm else None,
                restricted_start_hour=r.restricted_start_hour,
                restricted_end_hour=r.restricted_end_hour,
                alert_on_non_staff=r.alert_on_non_staff,
                is_active=r.is_active,
                is_demo=r.is_demo,
            )
        )
    return out


@router.post("/zone-rules", response_model=CameraZoneRuleResponse, status_code=status.HTTP_201_CREATED)
def create_zone_rule(
    payload: CameraZoneRuleCreateRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "regional_manager", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    ensure_location_access(auth, payload.location_id)
    cam = db.query(Camera).filter(Camera.id == payload.camera_id, Camera.account_id == auth.account_id).first()
    if not cam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    dev = db.query(Device).filter(Device.id == cam.device_id).first()
    rm = db.query(Room).filter(Room.id == payload.mapped_room_id, Room.account_id == auth.account_id).first() if payload.mapped_room_id else None

    rule = CameraZoneRule(
        account_id=auth.account_id,
        location_id=payload.location_id,
        camera_id=cam.id,
        zone_name=payload.zone_name.strip(),
        zone_type=payload.zone_type,
        mapped_room_id=rm.id if rm else None,
        restricted_start_hour=payload.restricted_start_hour,
        restricted_end_hour=payload.restricted_end_hour,
        alert_on_non_staff=payload.alert_on_non_staff,
        is_demo=False,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return CameraZoneRuleResponse(
        id=rule.id,
        location_id=rule.location_id,
        camera_id=rule.camera_id,
        camera_name=dev.name if dev else cam.zone,
        device_code=dev.device_code if dev else "CAM",
        zone_name=rule.zone_name,
        zone_type=rule.zone_type,
        mapped_room_id=rule.mapped_room_id,
        mapped_room_number=rm.room_number if rm else None,
        restricted_start_hour=rule.restricted_start_hour,
        restricted_end_hour=rule.restricted_end_hour,
        alert_on_non_staff=rule.alert_on_non_staff,
        is_active=rule.is_active,
        is_demo=rule.is_demo,
    )


@router.get("/bookings", response_model=list[BookingResponse])
def list_bookings(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed = _authorized_locs(auth, db, location_id)
    if not allowed:
        return []
    locs = {l.id: l.name for l in db.query(Location).filter(Location.id.in_(allowed)).all()}
    rooms = {r.id: r for r in db.query(Room).filter(Room.account_id == auth.account_id).all()}
    rows = (
        db.query(BookingRecord)
        .filter(BookingRecord.account_id == auth.account_id, BookingRecord.location_id.in_(allowed))
        .order_by(BookingRecord.check_in_at.desc(), BookingRecord.id.desc())
        .all()
    )
    out: list[BookingResponse] = []
    for b in rows:
        rm = rooms.get(b.room_id)
        out.append(
            BookingResponse(
                id=b.id,
                location_id=b.location_id,
                location_name=locs.get(b.location_id, "Property"),
                room_id=b.room_id,
                room_number=rm.room_number if rm else "—",
                room_tier=rm.room_tier if rm else b.booked_tier,
                expected_nightly_rate=float(rm.expected_nightly_rate) if rm else float(b.logged_nightly_rate),
                booking_ref=b.booking_ref,
                guest_label=b.guest_label,
                booked_tier=b.booked_tier,
                logged_nightly_rate=float(b.logged_nightly_rate),
                logged_total_amount=float(b.logged_total_amount),
                payment_mode=b.payment_mode,
                check_in_at=b.check_in_at,
                check_out_at=b.check_out_at,
                logged_days=b.logged_days,
                status=b.status,
                notes=b.notes,
                is_demo=b.is_demo,
            )
        )
    return out


@router.post("/bookings", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreateRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "regional_manager", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    ensure_location_access(auth, payload.location_id)
    loc = db.query(Location).filter(Location.id == payload.location_id, Location.account_id == auth.account_id).first()
    room = db.query(Room).filter(Room.id == payload.room_id, Room.account_id == auth.account_id).first()
    if not loc or not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location or room not found.")

    c_in = payload.check_in_at.replace(tzinfo=timezone.utc) if payload.check_in_at.tzinfo is None else payload.check_in_at
    c_out = payload.check_out_at.replace(tzinfo=timezone.utc) if payload.check_out_at.tzinfo is None else payload.check_out_at
    if c_out <= c_in:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="check_out_at must be after check_in_at.")

    days = payload.logged_days or max(1, (c_out.date() - c_in.date()).days)
    total = payload.logged_total_amount if payload.logged_total_amount is not None else round(payload.logged_nightly_rate * days, 2)
    ref = (payload.booking_ref or "").strip() or f"BKG-{secrets.token_hex(3).upper()}"

    booking = BookingRecord(
        account_id=auth.account_id,
        location_id=loc.id,
        room_id=room.id,
        booking_ref=ref,
        guest_label=payload.guest_label.strip(),
        booked_tier=payload.booked_tier.strip(),
        logged_nightly_rate=payload.logged_nightly_rate,
        logged_total_amount=total,
        payment_mode=payload.payment_mode.strip(),
        check_in_at=c_in,
        check_out_at=c_out,
        logged_days=days,
        status="checked_in",
        notes=payload.notes,
        is_demo=False,
    )
    db.add(booking)
    db.flush()

    reconcile_hospitality_faults(db, account_id=auth.account_id, location_id=loc.id)
    db.commit()
    db.refresh(booking)

    return BookingResponse(
        id=booking.id,
        location_id=loc.id,
        location_name=loc.name,
        room_id=room.id,
        room_number=room.room_number,
        room_tier=room.room_tier,
        expected_nightly_rate=float(room.expected_nightly_rate),
        booking_ref=booking.booking_ref,
        guest_label=booking.guest_label,
        booked_tier=booking.booked_tier,
        logged_nightly_rate=float(booking.logged_nightly_rate),
        logged_total_amount=float(booking.logged_total_amount),
        payment_mode=booking.payment_mode,
        check_in_at=booking.check_in_at,
        check_out_at=booking.check_out_at,
        logged_days=booking.logged_days,
        status=booking.status,
        notes=booking.notes,
        is_demo=booking.is_demo,
    )


@router.post("/activity")
def ingest_room_activity(
    payload: RoomActivityIngestRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ensure_location_access(auth, payload.location_id)
    cam = db.query(Camera).filter(Camera.id == payload.camera_id, Camera.account_id == auth.account_id).first() if payload.camera_id else None
    room = db.query(Room).filter(Room.id == payload.room_id, Room.account_id == auth.account_id).first() if payload.room_id else None
    clip_frames = None
    if cam:
        dev = db.query(Device).filter(Device.id == cam.device_id).first()
        if dev:
            clip_frames = live_frame_relay.get_recent_clip_bgr(auth.account_id, dev.device_code) or None

    ev, alerts = record_room_or_zone_activity(
        db,
        account_id=auth.account_id,
        location_id=payload.location_id,
        camera=cam,
        room=room,
        activity_type=payload.activity_type,
        person_classification=payload.person_classification,
        confidence_score=payload.confidence_score,
        track_id=payload.track_id,
        clip_frames_bgr=clip_frames,
        occurred_at=payload.occurred_at,
        metadata_json=payload.metadata,
        is_demo=False,
    )
    db.commit()
    return {
        "event_id": ev.id,
        "activity_type": ev.activity_type,
        "clip_id": ev.clip_id,
        "alerts_generated": [_serialize_alert(db, a) for a in alerts],
    }


@router.post("/hardware/activity")
def ingest_hardware_zone_activity(
    payload: HardwareZoneActivityRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_code,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="telemetry",
    )
    room = None
    if payload.room_number:
        room = (
            db.query(Room)
            .filter(
                Room.account_id == device.account_id,
                Room.location_id == device.location_id,
                Room.room_number == payload.room_number.strip(),
            )
            .first()
        )
    clip_frames = live_frame_relay.get_recent_clip_bgr(device.account_id, device.device_code) or None
    ev, alerts = record_room_or_zone_activity(
        db,
        account_id=device.account_id,
        location_id=device.location_id,
        camera=camera,
        room=room,
        activity_type=payload.activity_type,
        person_classification=payload.person_classification,
        confidence_score=payload.confidence_score,
        track_id=payload.track_id,
        clip_frames_bgr=clip_frames,
        occurred_at=payload.occurred_at,
        is_demo=False,
    )
    db.commit()
    return {
        "status": "ok",
        "event_id": ev.id,
        "alerts_count": len(alerts),
    }


@router.post("/simulate-case", response_model=FaultAlertResponse)
def simulate_reference_case(
    payload: SimulateCaseRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Simulate one of the 4 reference BillGuard cases with real DB records & MP4 evidence clip."""
    allowed = _authorized_locs(auth, db, payload.location_id)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No accessible location found.")
    loc_id = allowed[0]
    now = datetime.now(timezone.utc)
    cam = db.query(Camera).filter(Camera.account_id == auth.account_id, Camera.location_id == loc_id).first()

    def _ensure_room(num: str, tier: str, rate: float) -> Room:
        rm = db.query(Room).filter(Room.location_id == loc_id, Room.room_number == num).first()
        if not rm:
            rm = Room(
                account_id=auth.account_id,
                location_id=loc_id,
                room_number=num,
                room_tier=tier,
                expected_nightly_rate=rate,
                corridor_camera_id=cam.id if cam else None,
                reception_camera_id=cam.id if cam else None,
                is_demo=True,
            )
            db.add(rm)
            db.flush()
        return rm

    if payload.case_type == "stay_duration_mismatch":
        room = _ensure_room("205", "Standard", 2000.0)
        in_dt = now - timedelta(days=5)
        out_dt = in_dt + timedelta(days=2)
        booking = BookingRecord(
            account_id=auth.account_id,
            location_id=loc_id,
            room_id=room.id,
            booking_ref=f"BKG-{secrets.token_hex(3).upper()}",
            guest_label="Walk-in Guest (Sim Case 1)",
            booked_tier=room.room_tier,
            logged_nightly_rate=2000.0,
            logged_total_amount=4000.0,
            payment_mode="Cash",
            check_in_at=in_dt,
            check_out_at=out_dt,
            logged_days=2,
            status="checked_out",
            is_demo=True,
        )
        db.add(booking)
        db.flush()
        clip_in = generate_synthetic_cctv_clip(
            db,
            account_id=auth.account_id,
            location_id=loc_id,
            camera_id=cam.id if cam else None,
            camera_label="CCTV 01 - RECEPTION",
            overlay_title=f"CHECK-IN OBSERVED: ROOM {room.room_number}",
            overlay_subtitle="5-Day Stay Start Detected",
            alert_mode="warning",
            captured_at=in_dt,
            is_demo=True,
        )
        clip_out = generate_synthetic_cctv_clip(
            db,
            account_id=auth.account_id,
            location_id=loc_id,
            camera_id=cam.id if cam else None,
            camera_label=f"CCTV 02 - CORRIDOR ROOM {room.room_number}",
            overlay_title=f"CHECK-OUT DAY 5: ROOM {room.room_number}",
            overlay_subtitle="Observed 5 Days vs Logged 2 Days",
            alert_mode="intrusion",
            captured_at=now,
            is_demo=True,
        )
        db.add_all([
            RoomActivityEvent(
                account_id=auth.account_id,
                location_id=loc_id,
                camera_id=cam.id if cam else None,
                room_id=room.id,
                activity_type="reception_checkin",
                person_classification="visitor",
                clip_id=clip_in.id if clip_in else None,
                is_demo=True,
                occurred_at=in_dt,
            ),
            RoomActivityEvent(
                account_id=auth.account_id,
                location_id=loc_id,
                camera_id=cam.id if cam else None,
                room_id=room.id,
                activity_type="reception_checkout",
                person_classification="visitor",
                clip_id=clip_out.id if clip_out else None,
                is_demo=True,
                occurred_at=now,
            ),
        ])
    elif payload.case_type == "price_tier_mismatch":
        room = _ensure_room("305", "Premium", 5000.0)
        booking = BookingRecord(
            account_id=auth.account_id,
            location_id=loc_id,
            room_id=room.id,
            booking_ref=f"BKG-{secrets.token_hex(3).upper()}",
            guest_label="Walk-in Guest (Sim Case 2)",
            booked_tier="Standard",
            logged_nightly_rate=2000.0,
            logged_total_amount=2000.0,
            payment_mode="Cash",
            check_in_at=now - timedelta(hours=2),
            check_out_at=now + timedelta(days=1),
            logged_days=1,
            status="checked_in",
            is_demo=True,
        )
        db.add(booking)
        db.flush()
        clip = generate_synthetic_cctv_clip(
            db,
            account_id=auth.account_id,
            location_id=loc_id,
            camera_id=cam.id if cam else None,
            camera_label="CCTV 02 - CORRIDOR PREMIUM 305",
            overlay_title="PRICE MISMATCH: PREMIUM ROOM 305",
            overlay_subtitle="Expected Rs.5,000 | Logged Standard Rs.2,000",
            alert_mode="warning",
            captured_at=now,
            is_demo=True,
        )
        db.add(
            RoomActivityEvent(
                account_id=auth.account_id,
                location_id=loc_id,
                camera_id=cam.id if cam else None,
                room_id=room.id,
                activity_type="room_entry",
                person_classification="visitor",
                clip_id=clip.id if clip else None,
                is_demo=True,
                occurred_at=now,
            )
        )
    elif payload.case_type == "unregistered_guest":
        room = _ensure_room("208", "Deluxe", 3500.0)
        clip_key = generate_synthetic_cctv_clip(
            db,
            account_id=auth.account_id,
            location_id=loc_id,
            camera_id=cam.id if cam else None,
            camera_label="CAM-01 RECEPTION",
            overlay_title=f"KEY HANDOVER: ROOM {room.room_number} (NO BOOKING)",
            overlay_subtitle="Cash Payment + Key Transfer Detected",
            alert_mode="intrusion",
            captured_at=now - timedelta(minutes=1),
            is_demo=True,
        )
        clip_ent = generate_synthetic_cctv_clip(
            db,
            account_id=auth.account_id,
            location_id=loc_id,
            camera_id=cam.id if cam else None,
            camera_label=f"CAM-02 CORRIDOR ROOM {room.room_number}",
            overlay_title=f"UNREGISTERED ENTRY: ROOM {room.room_number}",
            overlay_subtitle="No Active Booking Found in Register",
            alert_mode="intrusion",
            captured_at=now,
            is_demo=True,
        )
        db.add_all([
            RoomActivityEvent(
                account_id=auth.account_id,
                location_id=loc_id,
                camera_id=cam.id if cam else None,
                room_id=room.id,
                track_id=f"SIM-{secrets.token_hex(2).upper()}",
                activity_type="key_handover",
                person_classification="visitor",
                clip_id=clip_key.id if clip_key else None,
                is_demo=True,
                occurred_at=now - timedelta(minutes=1),
            ),
            RoomActivityEvent(
                account_id=auth.account_id,
                location_id=loc_id,
                camera_id=cam.id if cam else None,
                room_id=room.id,
                track_id=f"SIM-{secrets.token_hex(2).upper()}",
                activity_type="room_entry",
                person_classification="visitor",
                clip_id=clip_ent.id if clip_ent else None,
                is_demo=True,
                occurred_at=now,
            ),
        ])
    else:
        clip_int = generate_synthetic_cctv_clip(
            db,
            account_id=auth.account_id,
            location_id=loc_id,
            camera_id=cam.id if cam else None,
            camera_label="CAM 04 - SERVICE CORRIDOR (STAFF ONLY)",
            overlay_title="UNAUTHORIZED ENTRY DETECTED",
            overlay_subtitle="Restricted Staff-Only Zone",
            alert_mode="intrusion",
            captured_at=now,
            is_demo=True,
        )
        db.add(
            RoomActivityEvent(
                account_id=auth.account_id,
                location_id=loc_id,
                camera_id=cam.id if cam else None,
                room_id=None,
                track_id=f"INTR-{secrets.token_hex(2).upper()}",
                activity_type="restricted_intrusion",
                person_classification="unknown",
                clip_id=clip_int.id if clip_int else None,
                is_demo=True,
                occurred_at=now,
            )
        )

    db.flush()
    emitted = reconcile_hospitality_faults(db, account_id=auth.account_id, location_id=loc_id)
    db.commit()
    target = next((a for a in emitted if a.case_type == payload.case_type), None)
    if not target:
        target = (
            db.query(FaultAlert)
            .filter(
                FaultAlert.account_id == auth.account_id,
                FaultAlert.location_id == loc_id,
                FaultAlert.case_type == payload.case_type,
            )
            .order_by(FaultAlert.id.desc())
            .first()
        )
    if not target:
        raise HTTPException(status_code=500, detail="Failed to generate simulated alert.")
    return _serialize_alert(db, target)


# --- Evidence Clip Streaming & Download Endpoints ---

@router.get("/clips/{clip_id}/thumbnail")
def get_clip_thumbnail(
    clip_id: int,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    account_id = _authorize_clip_token(token, authorization)
    clip = db.query(EvidenceClip).filter(EvidenceClip.id == clip_id, EvidenceClip.account_id == account_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence clip not found.")
    frames = read_clip_frames_jpeg(clip.file_path, max_frames=8)
    if not frames:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip frames unavailable.")
    return Response(content=frames[min(len(frames) // 2, len(frames) - 1)], media_type="image/jpeg")


@router.get("/clips/{clip_id}/frames")
def get_clip_frames_info(
    clip_id: int,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    account_id = _authorize_clip_token(token, authorization)
    clip = db.query(EvidenceClip).filter(EvidenceClip.id == clip_id, EvidenceClip.account_id == account_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence clip not found.")
    frames = read_clip_frames_jpeg(clip.file_path)
    return {
        "id": clip.id,
        "clip_code": clip.clip_code,
        "camera_label": clip.camera_label,
        "frame_count": len(frames),
        "fps": clip.fps,
        "duration_sec": clip.duration_sec,
        "captured_at": clip.captured_at,
    }


@router.get("/clips/{clip_id}/frame/{frame_idx}")
def get_clip_frame_at_index(
    clip_id: int,
    frame_idx: int,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    account_id = _authorize_clip_token(token, authorization)
    clip = db.query(EvidenceClip).filter(EvidenceClip.id == clip_id, EvidenceClip.account_id == account_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence clip not found.")
    frames = read_clip_frames_jpeg(clip.file_path)
    if not frames:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip frames unavailable.")
    idx = max(0, min(frame_idx, len(frames) - 1))
    return Response(content=frames[idx], media_type="image/jpeg")


@router.get("/clips/{clip_id}/stream")
async def stream_clip_mjpeg(
    clip_id: int,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    account_id = _authorize_clip_token(token, authorization)
    clip = db.query(EvidenceClip).filter(EvidenceClip.id == clip_id, EvidenceClip.account_id == account_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence clip not found.")
    frames = read_clip_frames_jpeg(clip.file_path)
    if not frames:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip frames unavailable.")
    delay = 1.0 / max(float(clip.fps or 8.0), 2.0)

    async def _gen():
        idx = 0
        # Loop clip playback smoothly up to 120 seconds per connection
        max_iters = max(60, int(120.0 / delay))
        for _ in range(max_iters):
            jpg = frames[idx % len(frames)]
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                + jpg
                + b"\r\n"
            )
            idx += 1
            await asyncio.sleep(delay)

    return StreamingResponse(_gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@router.get("/clips/{clip_id}/video")
def download_clip_mp4(
    clip_id: int,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    account_id = _authorize_clip_token(token, authorization)
    clip = db.query(EvidenceClip).filter(EvidenceClip.id == clip_id, EvidenceClip.account_id == account_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence clip not found.")
    abs_path = get_clip_abs_path(clip.file_path)
    if not abs_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MP4 file not found on storage.")
    return FileResponse(path=str(abs_path), media_type="video/mp4", filename=f"{clip.clip_code}.mp4")
