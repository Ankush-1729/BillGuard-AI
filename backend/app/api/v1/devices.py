from datetime import datetime, timedelta, timezone
import secrets
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import (
    Camera,
    CameraHealth,
    Device,
    DeviceAuthToken,
    DeviceConnectionLog,
    DeviceHealthLog,
    Location,
    VisitorEvent,
)
from app.schemas.devices import (
    CameraHeartbeatRequest,
    DeviceActivateRequest,
    DeviceActivateResponse,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceResponse,
    DeviceUpdateRequest,
    StreamControlResponse,
    StreamVerifyResponse,
    VisitorEventBatchRequest,
)
from app.security.deps import (
    AuthContext,
    ensure_location_access,
    filter_authorized_location_ids,
    get_current_auth,
    require_roles,
)
from app.security.encryption import decrypt_secret, encrypt_json, encrypt_secret
from app.security.passwords import generate_secure_token, hash_token
from app.services.audit_service import record_audit_log
from app.services.rtsp_manager import (
    build_authenticated_rtsp_url,
    mask_stream_endpoint,
    parse_rtsp_host_and_private_flag,
    rtsp_worker_manager,
    verify_rtsp_connectivity,
)

router = APIRouter(tags=["Devices & Cameras"])


def _infer_connection_method(kind: str, requested: str | None) -> str:
    if requested:
        return "ip_cctv_stream" if requested == "ip_cctv_rtsp" else requested
    if kind == "raspberry_pi":
        return "raspberry_pi_agent"
    if kind == "laptop_webcam":
        return "laptop_webcam_agent"
    if kind == "pos":
        return "pos_webhook"
    return "ip_cctv_stream"


def _generate_device_code(db: Session, kind: str, device_type: str = "") -> str:
    if kind == "raspberry_pi" or "raspberry" in device_type.lower() or "pi" in device_type.lower().split():
        prefix = "BG-PI"
    elif kind == "laptop_webcam":
        prefix = "BG-WB"
    elif kind == "camera":
        prefix = "BG-CAM"
    else:
        prefix = "BG-POS"
    while True:
        candidate = f"{prefix}-{secrets.randbelow(900) + 100}"
        if not db.query(Device).filter(Device.device_code == candidate).first():
            return candidate


def _resolve_device_by_ref(db: Session, account_id: int, device_ref: str) -> Device | None:
    if device_ref.isdigit():
        found = db.query(Device).filter(Device.id == int(device_ref), Device.account_id == account_id).first()
        if found:
            return found
    return db.query(Device).filter(Device.device_code == device_ref, Device.account_id == account_id).first()


def _to_device_response(
    device: Device,
    location_name: str,
    camera: Camera | None,
    latest_health: DeviceHealthLog | None = None,
) -> DeviceResponse:
    raw_rtsp = decrypt_secret(camera.rtsp_endpoint_encrypted) if (camera and camera.rtsp_endpoint_encrypted) else None
    effective_host, private_flag = parse_rtsp_host_and_private_flag(device.ip_address, raw_rtsp)
    worker_state = rtsp_worker_manager.get_worker_state(device.device_code)

    if device.kind == "pos":
        cam_status = "N/A"
        ai_status = "N/A"
        ai_fps = None
    else:
        if worker_state["running"]:
            cam_status = "Online" if worker_state["ai_status"] == "Active" else device.status
            ai_status = worker_state["ai_status"]
            ai_fps = worker_state["fps"]
        elif latest_health:
            cam_status = "Online" if latest_health.camera_connected else (latest_health.status or device.status)
            ai_status = latest_health.hailo_status or (
                "Active" if device.status == "Online" else device.status
            )
            ai_fps = latest_health.ai_fps
        else:
            cam_status = "Online" if device.status == "Online" else (
                device.status if device.status in ("Offline", "Error") else "Pending"
            )
            ai_status = "Active" if device.status == "Online" else (
                "Stopped" if device.status == "Offline" else device.status
            )
            ai_fps = None

    return DeviceResponse(
        id=device.id,
        device_code=device.device_code,
        camera_id=camera.id if camera else None,
        camera_code=f"BG-CAM-{device.id:03d}" if camera else None,
        name=device.name,
        kind=device.kind,
        device_type=device.device_type,
        connection_method=_infer_connection_method(device.kind, getattr(device, "connection_method", None)),
        ip_address=device.ip_address or effective_host,
        network_access_mode=getattr(device, "network_access_mode", None),
        camera_index=getattr(device, "camera_index", None),
        is_private_ip=private_flag,
        has_stream_configured=bool(camera and camera.rtsp_endpoint_encrypted),
        masked_stream_endpoint=mask_stream_endpoint(raw_rtsp),
        hardware_model=device.hardware_model,
        installation_notes=device.installation_notes,
        bus_id=device.bus_id,
        location_id=device.location_id,
        location_name=location_name,
        zone=camera.zone if camera else None,
        model_name=camera.model_name if camera else None,
        status=device.status,
        camera_status=cam_status,
        ai_processing_status=ai_status,
        ai_fps=ai_fps,
        is_demo=device.is_demo,
        activated_at=device.activated_at,
        last_heartbeat_at=(
            latest_health.recorded_at if latest_health else (camera.last_heartbeat_at if camera else None)
        ),
        created_at=device.created_at,
    )


def _verify_device_token(
    db: Session,
    *,
    device_code: str,
    raw_token: str | None,
) -> tuple[Device, Camera]:
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Device-Token header.",
        )

    device = db.query(Device).filter(Device.device_code == device_code).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    tok_hash = hash_token(raw_token)
    token_row = (
        db.query(DeviceAuthToken)
        .filter(
            DeviceAuthToken.device_id == device.id,
            DeviceAuthToken.token_hash == tok_hash,
            DeviceAuthToken.is_revoked.is_(False),
        )
        .first()
    )
    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked device authentication token.",
        )

    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    if not camera:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Device is not a camera.")

    token_row.last_used_at = datetime.now(timezone.utc)
    return device, camera


@router.post(
    "/devices/register",
    response_model=DeviceRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_device(
    payload: DeviceRegisterRequest,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "fleet_owner",
            "fleet_admin",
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

    device_code = _generate_device_code(db, payload.kind, payload.device_type)
    raw_reg_code = f"BG-REG-{secrets.token_hex(4).upper()}"
    conn_method = _infer_connection_method(payload.kind, payload.connection_method)
    effective_ip, _ = parse_rtsp_host_and_private_flag(payload.ip_address, payload.rtsp_url)
    device = Device(
        account_id=auth.account_id,
        organization_id=location.organization_id,
        location_id=location.id,
        device_code=device_code,
        name=payload.name.strip(),
        kind=payload.kind,
        device_type=payload.device_type.strip(),
        connection_method=conn_method,
        ip_address=effective_ip,
        network_access_mode=payload.network_access_mode or ("direct" if conn_method == "ip_cctv_stream" else None),
        camera_index=payload.camera_index if payload.kind == "laptop_webcam" else None,
        hardware_model=payload.hardware_model,
        installation_notes=payload.installation_notes,
        bus_id=payload.bus_id,
        registration_code_hash=hash_token(raw_reg_code),
        registration_expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        status="Pending",  # Truthfully Pending until activated / verified online
        is_demo=False,
    )
    db.add(device)
    db.flush()

    camera: Camera | None = None
    if payload.kind in ("camera", "raspberry_pi", "laptop_webcam"):
        encrypted_rtsp = encrypt_secret(payload.rtsp_url.strip()) if payload.rtsp_url else None
        encrypted_creds = (
            encrypt_json({"username": payload.rtsp_username.strip(), "password": payload.rtsp_password or ""})
            if (payload.rtsp_username and payload.rtsp_username.strip())
            else None
        )
        default_model = (
            "Laptop / PC Webcam (OpenCV)"
            if payload.kind == "laptop_webcam"
            else payload.model_name.strip()
        )
        camera = Camera(
            device_id=device.id,
            account_id=auth.account_id,
            location_id=location.id,
            zone=payload.zone.strip(),
            model_name=default_model,
            rtsp_endpoint_encrypted=encrypted_rtsp,
            rtsp_credentials_encrypted=encrypted_creds,
            supports_occupancy=payload.supports_occupancy,
        )
        db.add(camera)
        db.flush()

    raw_token = generate_secure_token("bgdev")
    token_row = DeviceAuthToken(
        device_id=device.id,
        token_prefix=raw_token[:10],
        token_hash=hash_token(raw_token),
        is_revoked=False,
    )
    db.add(token_row)
    db.add(
        DeviceConnectionLog(
            account_id=auth.account_id,
            location_id=location.id,
            device_id=device.id,
            event_type="registered",
            details=f"Registered {device_code} ({payload.kind}) pending hardware activation.",
        )
    )

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="device.register",
        resource_type="device",
        resource_id=device_code,
        details={"location_id": location.id, "kind": payload.kind},
    )
    db.commit()
    db.refresh(device)

    return DeviceRegisterResponse(
        device=_to_device_response(device, location.name, camera),
        registration_code=raw_reg_code,
        device_token=raw_token,
    )


@router.post("/devices/activate", response_model=DeviceActivateResponse)
def activate_device(
    payload: DeviceActivateRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Raspberry Pi exchanges its one-time registration_code for a revocable device_token."""
    device = db.query(Device).filter(Device.device_code == payload.device_code.strip()).first()
    if not device or not device.registration_code_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid device code or device is already activated.",
        )

    now = datetime.now(timezone.utc)
    if device.registration_expires_at:
        exp = (
            device.registration_expires_at.replace(tzinfo=timezone.utc)
            if device.registration_expires_at.tzinfo is None
            else device.registration_expires_at
        )
        if now > exp:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Registration code expired. Generate a new device registration.",
            )

    if hash_token(payload.registration_code.strip()) != device.registration_code_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid registration code.",
        )

    # Consume registration code (single-use) and rotate into a fresh revocable token
    device.registration_code_hash = None
    device.registration_expires_at = None
    device.activated_at = now
    device.status = "Online"
    device.is_demo = False
    if payload.hardware_model:
        device.hardware_model = payload.hardware_model
    if payload.installation_notes:
        device.installation_notes = payload.installation_notes

    db.query(DeviceAuthToken).filter(DeviceAuthToken.device_id == device.id).update({"is_revoked": True})
    raw_token = generate_secure_token("bgdev")
    db.add(
        DeviceAuthToken(
            device_id=device.id,
            token_prefix=raw_token[:10],
            token_hash=hash_token(raw_token),
            is_revoked=False,
        )
    )

    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    if camera:
        camera.last_heartbeat_at = now
    loc = db.query(Location).filter(Location.id == device.location_id).first()

    db.add(
        DeviceConnectionLog(
            account_id=device.account_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type="activated",
            details=f"Activated by edge hardware ({device.hardware_model or device.device_type}).",
            ip_address=request.client.host if request.client else None,
        )
    )
    record_audit_log(
        db,
        account_id=device.account_id,
        actor_user_id=None,
        action="device.activate",
        resource_type="device",
        resource_id=device.device_code,
        details={"hardware_model": device.hardware_model},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(device)

    return DeviceActivateResponse(
        device=_to_device_response(device, loc.name if loc else "Location", camera),
        device_token=raw_token,
        account_id=device.account_id,
        organization_id=device.organization_id,
        location_id=device.location_id,
        camera_id=camera.id if camera else None,
    )


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(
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

    devices = (
        db.query(Device)
        .filter(Device.account_id == auth.account_id, Device.location_id.in_(allowed_ids or [-1]))
        .order_by(Device.id.desc())
        .all()
    )

    cam_by_dev = {
        c.device_id: c
        for c in db.query(Camera).filter(Camera.account_id == auth.account_id).all()
    }
    latest_health_by_dev: dict[int, DeviceHealthLog] = {}
    for row in (
        db.query(DeviceHealthLog)
        .filter(DeviceHealthLog.account_id == auth.account_id)
        .order_by(DeviceHealthLog.recorded_at.desc())
        .all()
    ):
        if row.device_id not in latest_health_by_dev:
            latest_health_by_dev[row.device_id] = row

    return [
        _to_device_response(d, loc_map.get(d.location_id, "Location"), cam_by_dev.get(d.id), latest_health_by_dev.get(d.id))
        for d in devices
    ]


@router.get("/devices/{device_ref}", response_model=DeviceResponse)
def get_device_detail(
    device_ref: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    device = _resolve_device_by_ref(db, auth.account_id, device_ref)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)
    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    loc = db.query(Location).filter(Location.id == device.location_id).first()
    latest_health = (
        db.query(DeviceHealthLog)
        .filter(DeviceHealthLog.device_id == device.id)
        .order_by(DeviceHealthLog.recorded_at.desc())
        .first()
    )
    return _to_device_response(device, loc.name if loc else "Location", camera, latest_health)


@router.patch("/devices/{device_ref}", response_model=DeviceResponse)
def update_device_config(
    device_ref: str,
    payload: DeviceUpdateRequest,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "fleet_owner",
            "fleet_admin",
            "organization_admin",
            "regional_manager",
            "location_manager",
        )
    ),
    db: Session = Depends(get_db),
):
    device = _resolve_device_by_ref(db, auth.account_id, device_ref)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)
    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    loc = db.query(Location).filter(Location.id == device.location_id).first()

    if payload.name is not None:
        device.name = payload.name.strip()
    if payload.ip_address is not None:
        device.ip_address = payload.ip_address.strip() or None
    if payload.network_access_mode is not None:
        device.network_access_mode = payload.network_access_mode
    if payload.camera_index is not None:
        device.camera_index = payload.camera_index
    if payload.installation_notes is not None:
        device.installation_notes = payload.installation_notes
    if camera:
        if payload.zone is not None:
            camera.zone = payload.zone.strip()
        if payload.rtsp_url is not None and payload.rtsp_url.strip():
            camera.rtsp_endpoint_encrypted = encrypt_secret(payload.rtsp_url.strip())
            effective_ip, _ = parse_rtsp_host_and_private_flag(device.ip_address, payload.rtsp_url)
            if effective_ip:
                device.ip_address = effective_ip
        if payload.rtsp_username is not None or payload.rtsp_password is not None:
            if payload.rtsp_username and payload.rtsp_username.strip():
                camera.rtsp_credentials_encrypted = encrypt_json(
                    {"username": payload.rtsp_username.strip(), "password": payload.rtsp_password or ""}
                )

    db.commit()
    db.refresh(device)
    latest_health = (
        db.query(DeviceHealthLog)
        .filter(DeviceHealthLog.device_id == device.id)
        .order_by(DeviceHealthLog.recorded_at.desc())
        .first()
    )
    return _to_device_response(device, loc.name if loc else "Location", camera, latest_health)


@router.post("/devices/{device_ref}/verify-stream", response_model=StreamVerifyResponse)
def verify_device_stream(
    device_ref: str,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "fleet_owner",
            "fleet_admin",
            "organization_admin",
            "regional_manager",
            "location_manager",
        )
    ),
    db: Session = Depends(get_db),
):
    device = _resolve_device_by_ref(db, auth.account_id, device_ref)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)
    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    if not camera or not camera.rtsp_endpoint_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No RTSP stream URL is configured for this device.",
        )

    auth_url = build_authenticated_rtsp_url(camera)
    probe = verify_rtsp_connectivity(auth_url or "", timeout_sec=8.0)
    now = datetime.now(timezone.utc)

    resolved_url = probe.get("resolved_url")
    if probe["reachable"] and resolved_url and resolved_url != (auth_url or ""):
        # Persist resolved video endpoint (e.g., http://ip:8080/video) while keeping encrypted credentials separate
        if "@" in resolved_url:
            from urllib.parse import urlparse as _up, urlunparse as _uup

            p = _up(resolved_url)
            host_port = f"{p.hostname}{':' + str(p.port) if p.port else ''}"
            camera.rtsp_endpoint_encrypted = encrypt_secret(
                _uup((p.scheme, host_port, p.path, p.params, p.query, p.fragment))
            )
        else:
            camera.rtsp_endpoint_encrypted = encrypt_secret(resolved_url)

    new_status = "Online" if probe["reachable"] else "Offline"
    cam_status = "Online" if probe["reachable"] else "Unreachable"
    ai_status = "Ready" if probe["reachable"] else "Blocked"
    device.status = new_status
    if probe["reachable"] and device.activated_at is None:
        device.activated_at = now
    if probe["reachable"]:
        camera.last_heartbeat_at = now

    db.add(
        CameraHealth(
            camera_id=camera.id,
            status=new_status,
            latency_ms=probe.get("latency_ms"),
            message=probe["detail"][:255],
            recorded_at=now,
        )
    )
    db.add(
        DeviceHealthLog(
            account_id=device.account_id,
            location_id=device.location_id,
            device_id=device.id,
            status=new_status,
            ai_fps=None,
            camera_connected=bool(probe["reachable"]),
            hailo_status=ai_status,
            error_message=None if probe["reachable"] else probe["detail"][:255],
            recorded_at=now,
        )
    )
    db.add(
        DeviceConnectionLog(
            account_id=device.account_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type="stream_verified" if probe["reachable"] else "stream_verify_failed",
            details=probe["detail"][:255],
        )
    )
    db.commit()

    return StreamVerifyResponse(
        device_code=device.device_code,
        reachable=probe["reachable"],
        status=new_status,
        camera_status=cam_status,
        is_private_ip=probe["is_private_ip"],
        network_access_mode=device.network_access_mode,
        host=probe.get("host"),
        width=probe.get("width"),
        height=probe.get("height"),
        latency_ms=probe.get("latency_ms"),
        detail=probe["detail"],
    )


@router.post("/devices/{device_ref}/stream/start", response_model=StreamControlResponse)
def start_device_stream(
    device_ref: str,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "fleet_owner",
            "fleet_admin",
            "organization_admin",
            "regional_manager",
            "location_manager",
        )
    ),
    db: Session = Depends(get_db),
):
    device = _resolve_device_by_ref(db, auth.account_id, device_ref)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)
    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    auth_url = build_authenticated_rtsp_url(camera)
    if not camera or not auth_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No RTSP stream URL configured for server-side YOLO ingestion.",
        )

    worker_state = rtsp_worker_manager.start_stream(
        device_id=device.id,
        device_code=device.device_code,
        account_id=device.account_id,
        location_id=device.location_id,
        camera_id=camera.id,
        rtsp_url=auth_url,
    )
    return StreamControlResponse(
        device_code=device.device_code,
        running=worker_state["running"],
        status=device.status,
        camera_status="Connecting" if worker_state["running"] else device.status,
        ai_processing_status=worker_state["ai_status"],
        fps=worker_state.get("fps"),
        detail=f"RTSP YOLO pipeline started for {device.device_code}.",
    )


@router.post("/devices/{device_ref}/stream/stop", response_model=StreamControlResponse)
def stop_device_stream(
    device_ref: str,
    auth: AuthContext = Depends(
        require_roles(
            "customer_account_owner",
            "fleet_owner",
            "fleet_admin",
            "organization_admin",
            "regional_manager",
            "location_manager",
        )
    ),
    db: Session = Depends(get_db),
):
    device = _resolve_device_by_ref(db, auth.account_id, device_ref)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)
    worker_state = rtsp_worker_manager.stop_stream(device.device_code)
    return StreamControlResponse(
        device_code=device.device_code,
        running=worker_state["running"],
        status="Offline",
        camera_status="Offline",
        ai_processing_status=worker_state["ai_status"],
        fps=worker_state.get("fps"),
        detail=f"RTSP YOLO pipeline stopped for {device.device_code}.",
    )


@router.get("/cameras")
def list_cameras(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    locs = db.query(Location).filter(Location.account_id == auth.account_id).all()
    loc_map = {l.id: l for l in locs}
    allowed_ids = set(filter_authorized_location_ids(auth, list(loc_map.keys())))
    if location_id is not None:
        ensure_location_access(auth, location_id)
        allowed_ids = {location_id} & allowed_ids

    rows = (
        db.query(Camera, Device)
        .join(Device, Device.id == Camera.device_id)
        .filter(Camera.account_id == auth.account_id, Camera.location_id.in_(allowed_ids or [-1]))
        .order_by(Camera.id.asc())
        .all()
    )

    result = []
    for cam, dev in rows:
        latest_health = (
            db.query(CameraHealth)
            .filter(CameraHealth.camera_id == cam.id)
            .order_by(CameraHealth.recorded_at.desc())
            .first()
        )
        loc = loc_map.get(cam.location_id)
        result.append(
            {
                "id": cam.id,
                "device_id": dev.id,
                "device_code": dev.device_code,
                "name": dev.name,
                "location_id": cam.location_id,
                "location_name": loc.name if loc else "Location",
                "zone": cam.zone,
                "model_name": cam.model_name,
                "supports_occupancy": cam.supports_occupancy,
                "status": dev.status,
                "is_demo": dev.is_demo,
                "last_heartbeat_at": cam.last_heartbeat_at,
                "latest_health": {
                    "fps": latest_health.fps,
                    "latency_ms": latest_health.latency_ms,
                    "message": latest_health.message,
                }
                if latest_health
                else None,
            }
        )
    return result


def _revoke_tokens_impl(device_ref: str, auth: AuthContext, db: Session) -> dict:
    device = _resolve_device_by_ref(db, auth.account_id, device_ref)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    ensure_location_access(auth, device.location_id)

    db.query(DeviceAuthToken).filter(DeviceAuthToken.device_id == device.id).update(
        {"is_revoked": True}
    )
    device.status = "Offline"
    db.add(
        DeviceConnectionLog(
            account_id=auth.account_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type="token_revoked",
            details=f"Authentication tokens revoked for {device.device_code}.",
        )
    )
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="device.revoke_tokens",
        resource_type="device",
        resource_id=device.device_code,
    )
    db.commit()
    return {"message": f"Tokens revoked for {device.device_code}.", "device_code": device.device_code}


@router.post("/devices/{device_ref}/tokens/revoke")
def revoke_device_tokens(
    device_ref: str,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "fleet_owner", "organization_admin", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    return _revoke_tokens_impl(device_ref, auth, db)


@router.post("/devices/{device_ref}/revoke")
def revoke_device_alias(
    device_ref: str,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "fleet_owner", "organization_admin", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    return _revoke_tokens_impl(device_ref, auth, db)


@router.post("/camera/heartbeat")
def camera_heartbeat(
    payload: CameraHeartbeatRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = _verify_device_token(
        db, device_code=payload.device_code, raw_token=x_device_token
    )
    now = datetime.now(timezone.utc)
    device.status = payload.status
    device.is_demo = False
    camera.last_heartbeat_at = now

    health = CameraHealth(
        camera_id=camera.id,
        status=payload.status,
        fps=payload.fps,
        latency_ms=payload.latency_ms,
        cpu_usage_pct=payload.cpu_usage_pct,
        message=payload.message,
        recorded_at=now,
    )
    db.add(health)
    db.commit()
    return {"status": "ok", "device_code": device.device_code, "recorded_at": now.isoformat()}


@router.post("/camera/events")
def ingest_camera_events(
    payload: VisitorEventBatchRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: Session = Depends(get_db),
):
    device, camera = _verify_device_token(
        db, device_code=payload.device_code, raw_token=x_device_token
    )
    inserted = 0
    duplicates_skipped = 0
    seen_in_batch: set[str] = set()

    for item in payload.events:
        if item.external_event_id in seen_in_batch:
            duplicates_skipped += 1
            continue
        seen_in_batch.add(item.external_event_id)

        exists = (
            db.query(VisitorEvent)
            .filter(
                VisitorEvent.camera_id == camera.id,
                VisitorEvent.external_event_id == item.external_event_id,
            )
            .first()
        )
        if exists:
            duplicates_skipped += 1
            continue

        occurred = item.occurred_at or datetime.now(timezone.utc)
        if occurred.tzinfo is None:
            occurred = occurred.replace(tzinfo=timezone.utc)

        db.add(
            VisitorEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                external_event_id=item.external_event_id,
                entries_count=item.entries_count,
                exits_count=item.exits_count,
                occupancy_estimate=item.occupancy_estimate,
                is_demo=False,
                occurred_at=occurred,
            )
        )
        inserted += 1

    device.status = "Online"
    device.is_demo = False
    camera.last_heartbeat_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "device_code": device.device_code,
        "inserted": inserted,
        "duplicates_skipped": duplicates_skipped,
    }
