import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, get_db
from app.models import (
    Camera,
    CameraHealth,
    Device,
    DeviceHealthLog,
    HardwareEvent,
    Location,
    OccupancySnapshot,
    StaffAttendanceEvent,
    StaffProfile,
    User,
    AccountMember,
    VisitorProfile,
)
from app.schemas.hardware import (
    HardwareCameraEventsRequest,
    HardwareHealthRequest,
    HardwareHeartbeatRequest,
    HardwareStaffEventsRequest,
    HardwareVisitorEventRequest,
)
from app.security.deps import (
    AuthContext,
    ensure_location_access,
    filter_authorized_location_ids,
    get_current_auth,
)
from app.security.encryption import decrypt_secret
from app.security.jwt import decode_token
from app.services.hardware_service import (
    _utc_ts,
    mark_device_connection_transition,
    reconcile_location_occupancy,
    record_staff_hardware_event,
    record_visitor_entry_or_exit,
    verify_hardware_device,
)
from app.services.live_stream import live_event_broker, live_frame_relay
from app.services.rtsp_manager import (
    mask_stream_endpoint,
    parse_rtsp_host_and_private_flag,
    rtsp_worker_manager,
)

router = APIRouter(tags=["Hardware & Real-Time Telemetry"])


def _resolve_authorized_locs(auth: AuthContext, db: Session, location_id: int | None) -> list[int]:
    all_ids = [loc.id for loc in db.query(Location).filter(Location.account_id == auth.account_id).all()]
    allowed = filter_authorized_location_ids(auth, all_ids)
    if location_id is not None:
        ensure_location_access(auth, location_id)
        return [location_id] if location_id in allowed else []
    return allowed


def _snapshot_payload(snap: OccupancySnapshot) -> dict:
    return {
        "location_id": snap.location_id,
        "visitor_occupancy": snap.visitor_occupancy,
        "staff_occupancy": snap.staff_occupancy,
        "total_occupancy": snap.total_occupancy,
        "total_entries": snap.total_entries,
        "total_exits": snap.total_exits,
        "is_demo": snap.is_demo,
        "updated_at": snap.updated_at,
    }


def _serialize_recent_event(
    ev: HardwareEvent,
    dev_map: dict[int, Device] | None = None,
    cam_map: dict[int, Camera] | None = None,
) -> dict:
    dev = dev_map.get(ev.device_id) if dev_map else None
    cam = cam_map.get(ev.device_id) if cam_map else None
    return {
        "id": ev.id,
        "location_id": ev.location_id,
        "device_id": ev.device_id,
        "device_code": dev.device_code if dev else None,
        "camera_name": dev.name if dev else None,
        "zone": cam.zone if cam else None,
        "track_id": ev.track_id,
        "event_type": ev.event_type,
        "person_category": ev.person_category,
        "pseudonymous_visitor_id": ev.pseudonymous_visitor_code,
        "match_outcome": (ev.raw_payload_json or {}).get("outcome"),
        "is_returning": bool((ev.raw_payload_json or {}).get("is_returning", False)),
        "visit_count": (ev.raw_payload_json or {}).get("visit_count"),
        "staff_id": ev.staff_code,
        "confidence": ev.confidence_score,
        "consent_granted": ev.consent_granted,
        "is_demo": ev.is_demo,
        "occurred_at": ev.occurred_at,
    }


@contextmanager
def _short_db_session(app=None):
    override = app.dependency_overrides.get(get_db) if app is not None else None
    if override is not None:
        gen = override()
        db = next(gen)
        try:
            yield db
        finally:
            try:
                next(gen)
            except StopIteration:
                pass
    else:
        with SessionLocal() as db:
            yield db


def _authorize_stream_user(token: str, location_id: int | None = None, app=None) -> tuple[int, int, set[int] | None]:
    payload = decode_token(token, expected_type="access")
    try:
        user_id = int(payload["sub"])
        account_id = int(payload["account_id"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid stream token.")

    with _short_db_session(app) as db:
        user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
        member = (
            db.query(AccountMember)
            .filter(AccountMember.user_id == user_id, AccountMember.account_id == account_id)
            .first()
        )
        if not user or not member or member.status != "Active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Stream access denied.")
        if not user.is_super_admin and member.role != "platform_super_admin":
            from app.models import Account, Subscription

            acct = db.query(Account).filter(Account.id == account_id).first()
            sub = (
                db.query(Subscription)
                .filter(Subscription.account_id == account_id, Subscription.status == "active")
                .first()
            )
            if not acct or acct.approval_status != "approved" or not sub:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Workspace pending Super Admin approval or active subscription.",
                )
        allowed_locs: set[int] | None = (
            set(int(x) for x in member.allowed_location_ids)
            if member.allowed_location_ids
            else None
        )
        if location_id is not None and allowed_locs is not None and location_id not in allowed_locs:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Location stream access denied.")
        return user_id, account_id, allowed_locs


@router.post("/hardware/camera/events")
def ingest_hardware_camera_events(
    payload: HardwareCameraEventsRequest,
    request: Request,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_id,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="camera_events",
    )
    prev_status = device.status
    inserted = 0
    duplicates_skipped = 0
    occupancy_changed = False
    recorded_events: list[HardwareEvent] = []

    for item in payload.events:
        if item.event_type in ("visitor_entry", "visitor_exit"):
            ok, hw_ev = record_visitor_entry_or_exit(
                db,
                device=device,
                camera=camera,
                direction="entry" if item.event_type == "visitor_entry" else "exit",
                external_event_id=item.event_id,
                track_id=item.track_id,
                pseudonymous_visitor_id=item.pseudonymous_visitor_id,
                visit_session_id=item.visit_session_id,
                consent_granted=item.consent_granted,
                confidence=item.confidence,
                face_image_b64=item.face_image_b64,
                occurred_at=item.timestamp,
            )
            if ok:
                inserted += 1
                occupancy_changed = True
                if hw_ev:
                    recorded_events.append(hw_ev)
            else:
                duplicates_skipped += 1
        elif item.event_type in ("staff_entry", "staff_exit") and item.staff_id:
            ok, hw_ev = record_staff_hardware_event(
                db,
                device=device,
                camera=camera,
                external_event_id=item.event_id,
                staff_code=item.staff_id,
                raw_event_type=item.event_type,
                track_id=item.track_id,
                confidence=item.confidence,
                occurred_at=item.timestamp,
            )
            if ok:
                inserted += 1
                occupancy_changed = True
                if hw_ev:
                    recorded_events.append(hw_ev)
            else:
                duplicates_skipped += 1
        else:
            # Generic person_detection event (deduplicated)
            exists = (
                db.query(HardwareEvent)
                .filter(HardwareEvent.device_id == device.id, HardwareEvent.external_event_id == item.event_id)
                .first()
            )
            if exists:
                duplicates_skipped += 1
                continue
            hw_ev = HardwareEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                device_id=device.id,
                camera_id=camera.id if camera else None,
                external_event_id=item.event_id,
                track_id=item.track_id,
                event_type="person_detection",
                person_category=item.person_category,
                pseudonymous_visitor_code=item.pseudonymous_visitor_id if item.consent_granted else None,
                confidence_score=item.confidence,
                consent_granted=item.consent_granted,
                is_demo=False,
                occurred_at=_utc_ts(item.timestamp),
            )
            db.add(hw_ev)
            db.flush()
            recorded_events.append(hw_ev)
            inserted += 1

    device.status = "Online"
    device.is_demo = False
    mark_device_connection_transition(
        db,
        device=device,
        previous_status=prev_status,
        new_status="Online",
        ip_address=request.client.host if request.client else None,
    )
    snap = reconcile_location_occupancy(db, account_id=device.account_id, location_id=device.location_id, is_demo=False)
    db.commit()

    if occupancy_changed or inserted > 0:
        live_event_broker.publish(
            device.account_id,
            "occupancy_update",
            _snapshot_payload(snap),
            location_id=device.location_id,
        )
        for hw_ev in recorded_events[-5:]:
            live_event_broker.publish(
                device.account_id,
                "camera_event",
                _serialize_recent_event(hw_ev, {device.id: device}, {device.id: camera} if camera else None),
                location_id=device.location_id,
            )

    return {
        "device_id": device.device_code,
        "inserted": inserted,
        "duplicates_skipped": duplicates_skipped,
        "reconciled_occupancy": _snapshot_payload(snap),
    }


@router.post("/hardware/camera/heartbeat")
def hardware_camera_heartbeat(
    payload: HardwareHeartbeatRequest,
    request: Request,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_id,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="heartbeat",
    )
    now = datetime.now(timezone.utc)
    prev_status = device.status
    device.status = payload.status
    device.is_demo = False
    if camera:
        camera.last_heartbeat_at = now
        db.add(
            CameraHealth(
                camera_id=camera.id,
                status=payload.status,
                fps=payload.ai_fps,
                message=payload.message,
                recorded_at=now,
            )
        )
    db.add(
        DeviceHealthLog(
            account_id=device.account_id,
            location_id=device.location_id,
            device_id=device.id,
            status=payload.status,
            ai_fps=payload.ai_fps,
            camera_connected=payload.camera_connected,
            hailo_status=payload.hailo_status,
            error_message=payload.message if payload.status == "Error" else None,
            recorded_at=now,
        )
    )
    mark_device_connection_transition(
        db,
        device=device,
        previous_status=prev_status,
        new_status=payload.status,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    live_event_broker.publish(
        device.account_id,
        "device_status",
        {
            "device_code": device.device_code,
            "location_id": device.location_id,
            "status": device.status,
            "ai_fps": payload.ai_fps,
            "camera_connected": payload.camera_connected,
        },
        location_id=device.location_id,
    )
    return {"status": "ok", "device_id": device.device_code, "recorded_at": now.isoformat()}


@router.get("/hardware/camera/status")
def get_hardware_camera_status(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed_ids = _resolve_authorized_locs(auth, db, location_id)
    locs = {l.id: l.name for l in db.query(Location).filter(Location.id.in_(allowed_ids or [-1])).all()}
    devices = (
        db.query(Device)
        .filter(Device.account_id == auth.account_id, Device.location_id.in_(allowed_ids or [-1]))
        .order_by(Device.id.desc())
        .all()
    )
    cams = {c.device_id: c for c in db.query(Camera).filter(Camera.account_id == auth.account_id).all()}

    items = []
    for d in devices:
        if d.kind not in ("camera", "raspberry_pi"):
            continue
        cam = cams.get(d.id)
        latest_health = (
            db.query(DeviceHealthLog)
            .filter(DeviceHealthLog.device_id == d.id)
            .order_by(DeviceHealthLog.recorded_at.desc())
            .first()
        )
        items.append(
            {
                "id": d.id,
                "device_code": d.device_code,
                "name": d.name,
                "kind": d.kind,
                "location_id": d.location_id,
                "location_name": locs.get(d.location_id, "Location"),
                "status": d.status,
                "is_demo": d.is_demo,
                "last_heartbeat_at": cam.last_heartbeat_at if cam else None,
                "ai_fps": latest_health.ai_fps if latest_health else None,
                "hailo_status": latest_health.hailo_status if latest_health else "Unknown",
                "camera_connected": latest_health.camera_connected if latest_health else (d.status == "Online"),
            }
        )
    return {"items": items}


@router.post("/hardware/visitor/entry")
def hardware_visitor_entry(
    payload: HardwareVisitorEventRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_id,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="visitor_entry",
    )
    inserted, hw_ev = record_visitor_entry_or_exit(
        db,
        device=device,
        camera=camera,
        direction="entry",
        external_event_id=payload.event_id,
        track_id=payload.track_id,
        pseudonymous_visitor_id=payload.pseudonymous_visitor_id,
        visit_session_id=payload.visit_session_id,
        consent_granted=payload.consent_granted,
        confidence=payload.confidence,
        face_image_b64=payload.face_image_b64,
        occurred_at=payload.timestamp,
    )
    snap = reconcile_location_occupancy(db, account_id=device.account_id, location_id=device.location_id, is_demo=False)
    db.commit()

    if inserted:
        live_event_broker.publish(
            device.account_id,
            "occupancy_update",
            _snapshot_payload(snap),
            location_id=device.location_id,
        )
        if hw_ev:
            live_event_broker.publish(
                device.account_id,
                "camera_event",
                _serialize_recent_event(hw_ev, {device.id: device}, {device.id: camera} if camera else None),
                location_id=device.location_id,
            )

    meta = (hw_ev.raw_payload_json or {}) if hw_ev else {}
    is_dup = (not inserted) and (hw_ev is not None and hw_ev.event_type in ("visitor_entry", "visitor_exit"))
    return {
        "inserted": inserted,
        "duplicate": is_dup,
        "visitor_code": hw_ev.pseudonymous_visitor_code if hw_ev else None,
        "match_outcome": meta.get("outcome"),
        "candidate_visitor_code": meta.get("candidate_visitor_code"),
        "match_event_id": meta.get("match_event_id"),
        "is_returning": bool(meta.get("is_returning", False)),
        "visit_count": meta.get("visit_count"),
        "match_confidence": meta.get("confidence"),
        "photo_status": meta.get("photo_status"),
        "reason": meta.get("reason"),
        "reconciled_occupancy": _snapshot_payload(snap),
    }


@router.post("/hardware/visitor/exit")
def hardware_visitor_exit(
    payload: HardwareVisitorEventRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_id,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="visitor_exit",
    )
    inserted, hw_ev = record_visitor_entry_or_exit(
        db,
        device=device,
        camera=camera,
        direction="exit",
        external_event_id=payload.event_id,
        track_id=payload.track_id,
        pseudonymous_visitor_id=payload.pseudonymous_visitor_id,
        visit_session_id=payload.visit_session_id,
        consent_granted=payload.consent_granted,
        confidence=payload.confidence,
        face_image_b64=payload.face_image_b64,
        occurred_at=payload.timestamp,
    )
    snap = reconcile_location_occupancy(db, account_id=device.account_id, location_id=device.location_id, is_demo=False)
    db.commit()

    if inserted:
        live_event_broker.publish(
            device.account_id,
            "occupancy_update",
            _snapshot_payload(snap),
            location_id=device.location_id,
        )
        if hw_ev:
            live_event_broker.publish(
                device.account_id,
                "camera_event",
                _serialize_recent_event(hw_ev, {device.id: device}, {device.id: camera} if camera else None),
                location_id=device.location_id,
            )

    meta = (hw_ev.raw_payload_json or {}) if hw_ev else {}
    is_dup = (not inserted) and (hw_ev is not None and hw_ev.event_type in ("visitor_entry", "visitor_exit"))
    return {
        "inserted": inserted,
        "duplicate": is_dup,
        "visitor_code": hw_ev.pseudonymous_visitor_code if hw_ev else None,
        "match_outcome": meta.get("outcome"),
        "candidate_visitor_code": meta.get("candidate_visitor_code"),
        "match_event_id": meta.get("match_event_id"),
        "is_returning": bool(meta.get("is_returning", False)),
        "visit_count": meta.get("visit_count"),
        "match_confidence": meta.get("confidence"),
        "photo_status": meta.get("photo_status"),
        "reason": meta.get("reason"),
        "reconciled_occupancy": _snapshot_payload(snap),
    }


@router.post("/hardware/staff/events")
def hardware_staff_events(
    payload: HardwareStaffEventsRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_id,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="staff_events",
    )
    inserted = 0
    duplicates = 0
    recorded_events: list[HardwareEvent] = []
    for item in payload.events:
        ok, hw_ev = record_staff_hardware_event(
            db,
            device=device,
            camera=camera,
            external_event_id=item.event_id,
            staff_code=item.staff_id,
            raw_event_type=item.event_type,
            track_id=item.track_id,
            confidence=item.confidence,
            occurred_at=item.timestamp,
        )
        if ok:
            inserted += 1
            if hw_ev:
                recorded_events.append(hw_ev)
        else:
            duplicates += 1

    snap = reconcile_location_occupancy(db, account_id=device.account_id, location_id=device.location_id, is_demo=False)
    db.commit()

    if inserted > 0:
        live_event_broker.publish(
            device.account_id,
            "occupancy_update",
            _snapshot_payload(snap),
            location_id=device.location_id,
        )
        for hw_ev in recorded_events[-5:]:
            live_event_broker.publish(
                device.account_id,
                "camera_event",
                _serialize_recent_event(hw_ev, {device.id: device}, {device.id: camera} if camera else None),
                location_id=device.location_id,
            )

    return {
        "inserted": inserted,
        "duplicates_skipped": duplicates,
        "reconciled_occupancy": _snapshot_payload(snap),
    }


@router.post("/hardware/health")
def hardware_health_report(
    payload: HardwareHealthRequest,
    request: Request,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = verify_hardware_device(
        db,
        device_code=payload.device_id,
        raw_token=x_device_token,
        claimed_location_id=payload.location_id,
        rate_scope="health",
    )
    now = payload.recorded_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    prev_status = device.status
    device.status = payload.status
    device.is_demo = False
    if camera:
        camera.last_heartbeat_at = now

    log = DeviceHealthLog(
        account_id=device.account_id,
        location_id=device.location_id,
        device_id=device.id,
        status=payload.status,
        cpu_temp_c=payload.cpu_temp_c,
        cpu_usage_pct=payload.cpu_usage_pct,
        ram_usage_pct=payload.ram_usage_pct,
        ai_fps=payload.ai_fps,
        camera_connected=payload.camera_connected,
        hailo_status=payload.hailo_status,
        error_message=payload.error_message,
        recorded_at=now,
    )
    db.add(log)
    mark_device_connection_transition(
        db,
        device=device,
        previous_status=prev_status,
        new_status=payload.status,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    live_event_broker.publish(
        device.account_id,
        "device_health",
        {
            "device_code": device.device_code,
            "location_id": device.location_id,
            "status": device.status,
            "cpu_temp_c": payload.cpu_temp_c,
            "cpu_usage_pct": payload.cpu_usage_pct,
            "ram_usage_pct": payload.ram_usage_pct,
            "ai_fps": payload.ai_fps,
            "camera_connected": payload.camera_connected,
            "hailo_status": payload.hailo_status,
            "error_message": payload.error_message,
        },
        location_id=device.location_id,
    )
    return {"status": "recorded", "device_id": device.device_code, "recorded_at": now.isoformat()}


@router.get("/hardware/health/{device_ref}")
def get_hardware_health_history(
    device_ref: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    device = (
        db.query(Device).filter(Device.id == int(device_ref), Device.account_id == auth.account_id).first()
        if device_ref.isdigit()
        else None
    ) or db.query(Device).filter(Device.device_code == device_ref, Device.account_id == auth.account_id).first()

    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)

    logs = (
        db.query(DeviceHealthLog)
        .filter(DeviceHealthLog.device_id == device.id)
        .order_by(DeviceHealthLog.recorded_at.desc())
        .limit(30)
        .all()
    )
    return {
        "device_code": device.device_code,
        "status": device.status,
        "hardware_model": device.hardware_model,
        "latest": (
            {
                "status": logs[0].status,
                "cpu_temp_c": logs[0].cpu_temp_c,
                "cpu_usage_pct": logs[0].cpu_usage_pct,
                "ram_usage_pct": logs[0].ram_usage_pct,
                "ai_fps": logs[0].ai_fps,
                "camera_connected": logs[0].camera_connected,
                "hailo_status": logs[0].hailo_status,
                "error_message": logs[0].error_message,
                "recorded_at": logs[0].recorded_at,
            }
            if logs
            else None
        ),
        "history": [
            {
                "status": l.status,
                "cpu_temp_c": l.cpu_temp_c,
                "cpu_usage_pct": l.cpu_usage_pct,
                "ram_usage_pct": l.ram_usage_pct,
                "ai_fps": l.ai_fps,
                "hailo_status": l.hailo_status,
                "error_message": l.error_message,
                "recorded_at": l.recorded_at,
            }
            for l in logs
        ],
    }


@router.get("/dashboard/live-occupancy")
def get_dashboard_live_occupancy(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed_ids = _resolve_authorized_locs(auth, db, location_id)
    live_snaps = (
        db.query(OccupancySnapshot)
        .filter(
            OccupancySnapshot.account_id == auth.account_id,
            OccupancySnapshot.location_id.in_(allowed_ids or [-1]),
            OccupancySnapshot.is_demo.is_(False),
        )
        .all()
    )
    live_devices = (
        db.query(Device)
        .filter(
            Device.account_id == auth.account_id,
            Device.location_id.in_(allowed_ids or [-1]),
            Device.is_demo.is_(False),
            Device.status == "Online",
        )
        .count()
    )

    recent_events = (
        db.query(HardwareEvent)
        .filter(
            HardwareEvent.account_id == auth.account_id,
            HardwareEvent.location_id.in_(allowed_ids or [-1]),
        )
        .order_by(HardwareEvent.occurred_at.desc(), HardwareEvent.id.desc())
        .limit(25)
        .all()
    )

    has_live_hardware = len(live_snaps) > 0 or live_devices > 0 or any(not e.is_demo for e in recent_events)
    if has_live_hardware:
        live_recent = (
            db.query(HardwareEvent)
            .filter(
                HardwareEvent.account_id == auth.account_id,
                HardwareEvent.location_id.in_(allowed_ids or [-1]),
                HardwareEvent.is_demo.is_(False),
            )
            .order_by(HardwareEvent.occurred_at.desc(), HardwareEvent.id.desc())
            .limit(25)
            .all()
        )
        if live_recent:
            recent_events = live_recent

    dev_ids = {e.device_id for e in recent_events}
    dev_map = (
        {d.id: d for d in db.query(Device).filter(Device.id.in_(dev_ids)).all()}
        if dev_ids
        else {}
    )
    cam_map = (
        {c.device_id: c for c in db.query(Camera).filter(Camera.device_id.in_(dev_ids)).all()}
        if dev_ids
        else {}
    )
    serialized_recent = [_serialize_recent_event(e, dev_map, cam_map) for e in recent_events]
    latest_entry_event = next(
        (e for e in serialized_recent if e["event_type"] in ("visitor_entry", "staff_entry")),
        None,
    )
    latest_exit_event = next(
        (e for e in serialized_recent if e["event_type"] in ("visitor_exit", "staff_exit")),
        None,
    )

    return {
        "has_live_hardware": has_live_hardware,
        "data_mode": "live" if has_live_hardware else "demo",
        "visitor_occupancy": sum(s.visitor_occupancy for s in live_snaps),
        "staff_occupancy": sum(s.staff_occupancy for s in live_snaps),
        "total_people_inside": sum(s.total_occupancy for s in live_snaps),
        "total_entries": sum(s.total_entries for s in live_snaps),
        "total_exits": sum(s.total_exits for s in live_snaps),
        "locations": [_snapshot_payload(s) for s in live_snaps],
        "latest_entry_event": latest_entry_event,
        "latest_exit_event": latest_exit_event,
        "recent_events": serialized_recent,
    }


@router.get("/dashboard/visitor-summary")
def get_dashboard_visitor_summary(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed_ids = _resolve_authorized_locs(auth, db, location_id)
    profiles = db.query(VisitorProfile).filter(VisitorProfile.account_id == auth.account_id).all()
    live_profiles = [p for p in profiles if not p.is_demo]
    demo_profiles = [p for p in profiles if p.is_demo]
    active_list = live_profiles if live_profiles else demo_profiles

    anon_events = (
        db.query(HardwareEvent)
        .filter(
            HardwareEvent.account_id == auth.account_id,
            HardwareEvent.location_id.in_(allowed_ids or [-1]),
            HardwareEvent.consent_granted.is_(False),
        )
        .count()
    )
    staff_count = (
        db.query(StaffProfile)
        .filter(StaffProfile.account_id == auth.account_id, StaffProfile.is_active.is_(True))
        .count()
    )
    staff_events = (
        db.query(StaffAttendanceEvent)
        .filter(
            StaffAttendanceEvent.account_id == auth.account_id,
            StaffAttendanceEvent.location_id.in_(allowed_ids or [-1]),
        )
        .count()
    )

    unique_cnt = len(active_list)
    returning_cnt = sum(1 for p in active_list if p.is_returning)
    return {
        "is_demo_only": len(live_profiles) == 0,
        "unique_visitors": unique_cnt,
        "first_time_visitors": max(0, unique_cnt - returning_cnt),
        "returning_visitors": returning_cnt,
        "anonymous_non_consenting_events": anon_events,
        "registered_staff": staff_count,
        "staff_events_count": staff_events,
    }


@router.get("/dashboard/device-status")
def get_dashboard_device_status(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    allowed_ids = _resolve_authorized_locs(auth, db, location_id)
    locs = {l.id: l.name for l in db.query(Location).filter(Location.id.in_(allowed_ids or [-1])).all()}
    devices = (
        db.query(Device)
        .filter(Device.account_id == auth.account_id, Device.location_id.in_(allowed_ids or [-1]))
        .order_by(Device.id.desc())
        .all()
    )
    cams = {c.device_id: c for c in db.query(Camera).filter(Camera.account_id == auth.account_id).all()}

    items = []
    for d in devices:
        cam = cams.get(d.id)
        latest_health = (
            db.query(DeviceHealthLog)
            .filter(DeviceHealthLog.device_id == d.id)
            .order_by(DeviceHealthLog.recorded_at.desc())
            .first()
        )
        raw_rtsp = decrypt_secret(cam.rtsp_endpoint_encrypted) if (cam and cam.rtsp_endpoint_encrypted) else None
        effective_ip, is_private_ip = parse_rtsp_host_and_private_flag(d.ip_address, raw_rtsp)
        worker_state = rtsp_worker_manager.get_worker_state(d.device_code)
        conn_method = getattr(d, "connection_method", None) or (
            "raspberry_pi_agent"
            if d.kind == "raspberry_pi"
            else "laptop_webcam_agent"
            if d.kind == "laptop_webcam"
            else "pos_webhook"
            if d.kind == "pos"
            else "ip_cctv_stream"
        )
        if d.kind == "pos":
            cam_status = "N/A"
            ai_status = "N/A"
            ai_fps = None
        elif worker_state["running"]:
            cam_status = "Online" if worker_state["ai_status"] == "Active" else d.status
            ai_status = worker_state["ai_status"]
            ai_fps = worker_state["fps"]
        elif latest_health:
            cam_status = "Online" if latest_health.camera_connected else (latest_health.status or d.status)
            ai_status = latest_health.hailo_status or ("Active" if d.status == "Online" else d.status)
            ai_fps = latest_health.ai_fps
        else:
            cam_status = "Online" if d.status == "Online" else (d.status if d.status in ("Offline", "Error") else "Pending")
            ai_status = "Active" if d.status == "Online" else ("Stopped" if d.status == "Offline" else d.status)
            ai_fps = None

        last_hb = latest_health.recorded_at if latest_health else (cam.last_heartbeat_at if cam else None)
        items.append(
            {
                "id": d.id,
                "device_code": d.device_code,
                "name": d.name,
                "kind": d.kind,
                "device_type": d.device_type,
                "connection_method": conn_method,
                "ip_address": d.ip_address or effective_ip,
                "network_access_mode": getattr(d, "network_access_mode", None),
                "camera_index": getattr(d, "camera_index", None),
                "is_private_ip": is_private_ip,
                "has_stream_configured": bool(cam and cam.rtsp_endpoint_encrypted),
                "masked_stream_endpoint": mask_stream_endpoint(raw_rtsp),
                "hardware_model": d.hardware_model,
                "location_id": d.location_id,
                "location_name": locs.get(d.location_id, "Location"),
                "status": d.status,
                "camera_status": cam_status,
                "ai_processing_status": ai_status,
                "ai_fps": ai_fps,
                "is_demo": d.is_demo,
                "activated_at": d.activated_at,
                "last_heartbeat_at": last_hb,
                "last_communication": last_hb,
                "has_live_video": live_frame_relay.get_latest_frame(auth.account_id, d.device_code, max_age_sec=8.0) is not None,
                "health": (
                    {
                        "cpu_temp_c": latest_health.cpu_temp_c,
                        "cpu_usage_pct": latest_health.cpu_usage_pct,
                        "ram_usage_pct": latest_health.ram_usage_pct,
                        "ai_fps": ai_fps if ai_fps is not None else latest_health.ai_fps,
                        "camera_connected": latest_health.camera_connected,
                        "hailo_status": latest_health.hailo_status,
                        "error_message": latest_health.error_message,
                    }
                    if latest_health
                    else None
                ),
            }
        )

    return {
        "total_devices": len(items),
        "online_devices": sum(1 for i in items if i["status"] == "Online" and not i["is_demo"]),
        "demo_devices": sum(1 for i in items if i["is_demo"]),
        "devices": items,
    }


@router.get("/dashboard/live-stream")
async def stream_dashboard_updates(
    request: Request,
    token: str = Query(..., min_length=10),
    location_id: int | None = None,
):
    """Server-Sent Events (SSE) stream pushing live occupancy and hardware health updates."""
    _, account_id, allowed_locs = _authorize_stream_user(token, location_id=location_id, app=request.app)
    effective_locs = {location_id} if location_id is not None else allowed_locs

    async def event_generator():
        entry = live_event_broker.subscribe(account_id, allowed_location_ids=effective_locs)
        _, queue, _ = entry
        try:
            yield 'event: connected\ndata: {"status": "subscribed"}\n\n'
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            live_event_broker.unsubscribe(account_id, entry)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.websocket("/ws/dashboard")
async def ws_dashboard_updates(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    location_id: int | None = Query(default=None),
):
    """Authenticated WebSocket pushing real-time occupancy, camera events, and device status."""
    raw_token = token or websocket.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if not raw_token:
        await websocket.close(code=1008, reason="Missing authentication token.")
        return

    try:
        _, account_id, allowed_locs = _authorize_stream_user(raw_token, location_id=location_id, app=websocket.app)
    except HTTPException:
        await websocket.close(code=1008, reason="Unauthorized.")
        return

    await websocket.accept()
    effective_locs = {location_id} if location_id is not None else allowed_locs
    entry = live_event_broker.subscribe(account_id, allowed_location_ids=effective_locs)
    _, queue, _ = entry

    async def _sender():
        await websocket.send_text(
            json.dumps(
                {
                    "type": "connected",
                    "data": {"account_id": account_id, "location_id": location_id},
                }
            )
        )
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                await websocket.send_text(msg)
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "ping"}))

    async def _receiver():
        while True:
            raw = await websocket.receive_text()
            try:
                parsed = json.loads(raw)
                if parsed.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except Exception:
                pass

    sender_task = asyncio.create_task(_sender())
    receiver_task = asyncio.create_task(_receiver())
    try:
        done, pending = await asyncio.wait(
            [sender_task, receiver_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                raise exc
    except WebSocketDisconnect:
        pass
    finally:
        live_event_broker.unsubscribe(account_id, entry)


@router.post("/hardware/camera/frame")
async def upload_live_camera_frame(
    request: Request,
    device_id: str = Query(..., min_length=3, max_length=64),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
):
    """Receive an ephemeral annotated JPEG preview frame from edge hardware/webcam for Live Monitoring."""
    body = await request.body()
    if not body or len(body) > 1_500_000 or not body.startswith(b"\xff\xd8"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid JPEG frame <= 1.5MB required.")

    with _short_db_session(request.app) as db:
        device, _ = verify_hardware_device(
            db,
            device_code=device_id,
            raw_token=x_device_token,
            rate_scope="video_frame",
        )
        account_id = device.account_id
        device_code = device.device_code
        location_id = device.location_id
        db.commit()

    seq = live_frame_relay.update_frame(account_id, device_code, body)
    if seq == 1 or seq % 50 == 0:
        live_event_broker.publish(
            account_id,
            "video_ready",
            {"device_code": device_code, "seq": seq},
            location_id=location_id,
        )
    return {"status": "ok", "seq": seq}


@router.websocket("/ws/hardware/stream/{device_code}")
async def ws_hardware_camera_ingest(
    websocket: WebSocket,
    device_code: str,
    device_token: str | None = Query(default=None),
):
    """Persistent authenticated WebSocket for edge camera JPEG frame streaming (replaces REST frame polling)."""
    raw_token = websocket.headers.get("x-device-token") or device_token
    if not raw_token:
        await websocket.close(code=1008, reason="Missing X-Device-Token.")
        return

    try:
        with _short_db_session(websocket.app) as db:
            device, camera = verify_hardware_device(
                db,
                device_code=device_code,
                raw_token=raw_token,
                rate_scope="video_ws",
            )
            account_id = device.account_id
            location_id = device.location_id
            resolved_code = device.device_code
            prev_status = device.status
            device.status = "Online"
            device.is_demo = False
            if camera:
                camera.last_heartbeat_at = datetime.now(timezone.utc)
            mark_device_connection_transition(
                db,
                device=device,
                previous_status=prev_status,
                new_status="Online",
                ip_address=websocket.client.host if websocket.client else None,
            )
            db.commit()
    except HTTPException:
        await websocket.close(code=1008, reason="Invalid device credentials.")
        return

    await websocket.accept()
    live_event_broker.publish(
        account_id,
        "video_ready",
        {"device_code": resolved_code, "seq": 0},
        location_id=location_id,
    )

    try:
        while True:
            msg = await asyncio.wait_for(websocket.receive(), timeout=30.0)
            if msg.get("type") == "websocket.disconnect":
                break
            frame_bytes = msg.get("bytes")
            if frame_bytes:
                if len(frame_bytes) <= 1_500_000 and frame_bytes.startswith(b"\xff\xd8"):
                    seq = live_frame_relay.update_frame(account_id, resolved_code, frame_bytes)
                    if seq == 1 or seq % 150 == 0:
                        live_event_broker.publish(
                            account_id,
                            "video_ready",
                            {"device_code": resolved_code, "seq": seq},
                            location_id=location_id,
                        )
            elif msg.get("text"):
                try:
                    ctrl = json.loads(msg["text"])
                    if ctrl.get("type") == "ping":
                        await websocket.send_text(json.dumps({"type": "pong"}))
                    elif ctrl.get("type") == "camera_disconnected":
                        live_frame_relay.mark_offline(account_id, resolved_code)
                        live_event_broker.publish(
                            account_id,
                            "video_offline",
                            {"device_code": resolved_code, "reason": ctrl.get("reason", "Camera disconnected")},
                            location_id=location_id,
                        )
                except Exception:
                    pass
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        live_frame_relay.mark_offline(account_id, resolved_code)
        live_event_broker.publish(
            account_id,
            "video_offline",
            {"device_code": resolved_code, "reason": "Stream closed"},
            location_id=location_id,
        )


def _authorize_camera_device_access(token: str, device_code: str, app=None) -> tuple[int, str, int]:
    _, account_id, allowed_locs = _authorize_stream_user(token, app=app)
    with _short_db_session(app) as db:
        device = (
            db.query(Device)
            .filter(Device.device_code == device_code, Device.account_id == account_id)
            .first()
        )
        if not device:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera stream not available.")
        if allowed_locs is not None and device.location_id not in allowed_locs:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Location stream access denied.")
        return account_id, device.device_code, device.location_id


@router.websocket("/ws/camera/stream/{device_code}")
async def ws_camera_video_stream(
    websocket: WebSocket,
    device_code: str,
    token: str | None = Query(default=None),
):
    """Authenticated low-latency WebSocket streaming live annotated JPEG frames to dashboard viewers."""
    raw_token = token or websocket.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if not raw_token:
        await websocket.close(code=1008, reason="Missing authentication token.")
        return

    try:
        account_id, resolved_code, location_id = _authorize_camera_device_access(raw_token, device_code, app=websocket.app)
    except HTTPException:
        await websocket.close(code=1008, reason="Unauthorized or camera not found.")
        return

    await websocket.accept()
    entry = live_frame_relay.subscribe_frames(account_id, resolved_code)
    _, queue = entry

    async def _stream_sender():
        has_latest = live_frame_relay.get_latest_frame(account_id, resolved_code, max_age_sec=10.0) is not None
        await websocket.send_text(
            json.dumps(
                {
                    "type": "status",
                    "status": "streaming" if has_latest else "waiting",
                    "device_code": resolved_code,
                    "location_id": location_id,
                }
            )
        )
        while True:
            try:
                kind, seq, payload_bytes = await asyncio.wait_for(queue.get(), timeout=15.0)
                if kind == "OFFLINE":
                    await websocket.send_text(
                        json.dumps({"type": "status", "status": "offline", "device_code": resolved_code})
                    )
                elif kind == "FRAME" and payload_bytes:
                    await websocket.send_bytes(payload_bytes)
            except asyncio.TimeoutError:
                latest = live_frame_relay.get_latest_frame(account_id, resolved_code, max_age_sec=10.0)
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "status",
                            "status": "streaming" if latest is not None else "waiting",
                            "device_code": resolved_code,
                        }
                    )
                )

    async def _stream_receiver():
        while True:
            raw = await websocket.receive_text()
            try:
                parsed = json.loads(raw)
                if parsed.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except Exception:
                pass

    sender_task = asyncio.create_task(_stream_sender())
    receiver_task = asyncio.create_task(_stream_receiver())
    try:
        done, pending = await asyncio.wait(
            [sender_task, receiver_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                raise exc
    except WebSocketDisconnect:
        pass
    finally:
        live_frame_relay.unsubscribe_frames(account_id, resolved_code, entry)


@router.websocket("/ws/webrtc/{device_code}")
async def ws_webrtc_signaling(
    websocket: WebSocket,
    device_code: str,
    token: str | None = Query(default=None),
):
    """
    Authenticated WebRTC signaling endpoint ready for SDP Offer/Answer & ICE candidate negotiation.
    Falls back cleanly to authenticated WebSocket binary video streaming when no WebRTC SFU/aiortc peer is attached.
    """
    raw_token = token or websocket.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if not raw_token:
        await websocket.close(code=1008, reason="Missing authentication token.")
        return

    try:
        account_id, resolved_code, location_id = _authorize_camera_device_access(raw_token, device_code, app=websocket.app)
    except HTTPException:
        await websocket.close(code=1008, reason="Unauthorized or camera not found.")
        return

    await websocket.accept()
    await websocket.send_text(
        json.dumps(
            {
                "type": "webrtc_ready",
                "device_code": resolved_code,
                "location_id": location_id,
                "ice_servers": [{"urls": ["stun:stun.l.google.com:19302"]}],
                "webrtc_media_available": False,
                "fallback_transport": "ws_binary_jpeg",
            }
        )
    )
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            mtype = msg.get("type")
            if mtype == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
            elif mtype == "offer":
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "fallback_ws_stream",
                            "device_code": resolved_code,
                            "reason": "WebRTC SFU/aiortc media relay unavailable; using low-latency authenticated WebSocket stream.",
                        }
                    )
                )
    except WebSocketDisconnect:
        pass


@router.get("/hardware/camera/stream/{device_code}")
async def stream_live_camera_mjpeg(
    request: Request,
    device_code: str,
    token: str = Query(..., min_length=10),
):
    """Stream live annotated MJPEG preview frames to the customer's Live Monitoring Console (fallback transport)."""
    account_id, resolved_code, _ = _authorize_camera_device_access(token, device_code, app=request.app)

    async def mjpeg_generator():
        entry = live_frame_relay.subscribe_frames(account_id, resolved_code)
        _, queue = entry
        try:
            while True:
                try:
                    kind, _, jpeg_bytes = await asyncio.wait_for(queue.get(), timeout=20.0)
                    if kind == "OFFLINE":
                        break
                    if kind == "FRAME" and jpeg_bytes:
                        yield (
                            b"--frame\r\n"
                            b"Content-Type: image/jpeg\r\n"
                            + f"Content-Length: {len(jpeg_bytes)}\r\n\r\n".encode("ascii")
                            + jpeg_bytes
                            + b"\r\n"
                        )
                except asyncio.TimeoutError:
                    if live_frame_relay.get_latest_frame(account_id, resolved_code, max_age_sec=20.0) is None:
                        break
        finally:
            live_frame_relay.unsubscribe_frames(account_id, resolved_code, entry)

    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
