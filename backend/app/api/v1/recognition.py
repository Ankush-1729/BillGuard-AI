from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.integrations.vision.event_manager import EntryExitEventManager
from app.integrations.vision.face_detector import FaceDetector
from app.integrations.vision.face_recognizer import FaceRecognizer, normalize_vector
from app.integrations.vision.person_tracker import PersonTracker
from app.integrations.vision.visitor_counter import VisitorCounter
from app.models import (
    Account,
    Camera,
    ConsentRecord,
    Device,
    DeviceAuthToken,
    FaceEmbedding,
    FaceMatchEvent,
    Location,
    PersonDetectionEvent,
    PersonProfile,
    RecognitionLog,
    StaffAttendanceEvent,
    StaffProfile,
    VisitorPhoto,
    VisitorProfile,
    VisitorVisit,
)
from app.schemas.recognition import (
    ConsentWithdrawRequest,
    FrameEventsRequest,
    MergeVisitorsRequest,
    ReclassifyEventRequest,
    ResolveMatchEventRequest,
    SplitVisitorRequest,
    StaffEnrollRequest,
    VisitorRematchRequest,
)
from app.security.deps import (
    AuthContext,
    ensure_location_access,
    filter_authorized_location_ids,
    get_current_auth,
    require_roles,
)
from app.security.encryption import decrypt_json, encrypt_json, encrypt_secret
from app.security.passwords import hash_token
from app.services.audit_service import record_audit_log
from app.services.retention_service import (
    PHOTO_RETENTION_DAYS,
    delete_account_visitor_and_biometric_data,
    delete_vault_ref,
    delete_visitor_biometric_data,
    get_decrypted_vault_ref,
    get_decrypted_visitor_photo,
    get_retention_policy_summary,
    run_retention_cleanup,
    store_visitor_photo,
    sync_visitor_summary_photo,
)

router = APIRouter(tags=["AI Recognition & Privacy"])

_tracker_cache: dict[int, PersonTracker] = {}


def _get_tracker(camera_id: int) -> PersonTracker:
    if camera_id not in _tracker_cache:
        _tracker_cache[camera_id] = PersonTracker()
    return _tracker_cache[camera_id]


def enroll_staff_record(
    db: Session,
    *,
    account_id: int,
    display_name: str,
    role_title: str,
    authorized_location_ids: list[int] | None,
    consent_granted: bool,
    retention_days: int,
    angle_images: dict[str, str] | None = None,
    embedding_vectors: dict[str, list[float]] | None = None,
    account_member_id: int | None = None,
) -> StaffProfile:
    if not consent_granted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit staff consent is required before storing biometric embeddings.",
        )

    recognizer = FaceRecognizer()
    p_num = db.query(PersonProfile).count() + 1
    while db.query(PersonProfile).filter(PersonProfile.person_code == f"PER-{p_num:04d}").first():
        p_num += 1
    s_num = db.query(StaffProfile).count() + 1
    while db.query(StaffProfile).filter(StaffProfile.staff_code == f"STF-{s_num:04d}").first():
        s_num += 1

    person = PersonProfile(
        account_id=account_id,
        person_code=f"PER-{p_num:04d}",
        category="staff",
    )
    db.add(person)
    db.flush()

    staff = StaffProfile(
        account_id=account_id,
        person_profile_id=person.id,
        account_member_id=account_member_id,
        staff_code=f"STF-{s_num:04d}",
        display_name=display_name.strip(),
        role_title=role_title.strip(),
        authorized_location_ids=authorized_location_ids,
        consent_granted=True,
        exclude_from_visitor_stats=True,
    )
    db.add(staff)
    db.flush()

    expires_at = datetime.now(timezone.utc) + timedelta(days=retention_days)
    stored_angles = 0

    if embedding_vectors:
        for angle, vec in embedding_vectors.items():
            db.add(
                FaceEmbedding(
                    account_id=account_id,
                    person_profile_id=person.id,
                    angle_label=angle,
                    encrypted_embedding=encrypt_json({"vector": normalize_vector([float(x) for x in vec])}),
                    model_name="api-vector",
                    quality_score=0.95,
                    retention_expires_at=expires_at,
                )
            )
            stored_angles += 1

    if angle_images:
        for angle, img_val in angle_images.items():
            img_bytes = recognizer.decode_data_url_or_b64(img_val)
            vec, used_model = recognizer.embedding_with_meta_from_bytes(img_bytes)
            db.add(
                FaceEmbedding(
                    account_id=account_id,
                    person_profile_id=person.id,
                    angle_label=angle,
                    encrypted_embedding=encrypt_json({"vector": vec}),
                    encrypted_image_ref=encrypt_secret(img_val[:120]),
                    model_name=used_model,
                    quality_score=0.92,
                    retention_expires_at=expires_at,
                )
            )
            stored_angles += 1

    if stored_angles == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one angle image or embedding vector to enroll staff recognition.",
        )

    db.add(
        ConsentRecord(
            account_id=account_id,
            person_profile_id=person.id,
            subject_type="staff",
            consent_status="granted",
            notice_version="v1.0",
            retention_days=retention_days,
        )
    )
    return staff


@router.post("/staff/enroll", status_code=status.HTTP_201_CREATED)
def enroll_staff(
    payload: StaffEnrollRequest,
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
    staff = enroll_staff_record(
        db,
        account_id=auth.account_id,
        display_name=payload.display_name,
        role_title=payload.role_title,
        authorized_location_ids=payload.authorized_location_ids,
        consent_granted=payload.consent_granted,
        retention_days=payload.retention_days,
        angle_images=payload.angle_images,
        embedding_vectors=payload.embedding_vectors,
    )
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="staff.enroll_biometric",
        resource_type="staff_profile",
        resource_id=staff.staff_code,
    )
    db.commit()
    return {
        "id": staff.id,
        "staff_code": staff.staff_code,
        "display_name": staff.display_name,
        "role_title": staff.role_title,
        "exclude_from_visitor_stats": staff.exclude_from_visitor_stats,
        "consent_granted": staff.consent_granted,
    }


@router.get("/staff")
def list_staff_profiles(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    staff_rows = (
        db.query(StaffProfile)
        .filter(StaffProfile.account_id == auth.account_id)
        .order_by(StaffProfile.id.asc())
        .all()
    )
    result = []
    for s in staff_rows:
        entries = (
            db.query(StaffAttendanceEvent)
            .filter(
                StaffAttendanceEvent.staff_profile_id == s.id,
                StaffAttendanceEvent.event_type == "entry",
            )
            .count()
        )
        exits = (
            db.query(StaffAttendanceEvent)
            .filter(
                StaffAttendanceEvent.staff_profile_id == s.id,
                StaffAttendanceEvent.event_type == "exit",
            )
            .count()
        )
        angles_count = (
            db.query(FaceEmbedding)
            .filter(FaceEmbedding.person_profile_id == s.person_profile_id)
            .count()
        )
        result.append(
            {
                "id": s.id,
                "staff_code": s.staff_code,
                "display_name": s.display_name,
                "role_title": s.role_title,
                "entry_events": entries,
                "exit_events": exits,
                "visitor_count_contribution": 0,
                "enrolled_angles": angles_count,
                "consent_granted": s.consent_granted,
                "is_active": s.is_active,
                "is_demo": s.is_demo,
            }
        )
    return result


@router.post("/recognition/process-frame-events")
def process_frame_events(
    payload: FrameEventsRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
):
    """
    Process multi-person camera detections through the 7-component pipeline:
    Person Detection -> Face Detection -> Face Recognition -> Tracking -> Staff Classifier -> Visitor Counter -> Event Manager.
    Accepts either X-Device-Token (edge camera worker) or Bearer JWT (authorized manager testing).
    """
    device = db.query(Device).filter(Device.device_code == payload.device_code).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera device not found.")
    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    if not camera:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Device is not a camera.")

    if x_device_token:
        tok_hash = hash_token(x_device_token)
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
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked device token.")
    elif authorization:
        # Validate manager JWT if called directly without device token
        from fastapi.security import HTTPAuthorizationCredentials
        raw = authorization.replace("Bearer ", "").strip()
        auth = get_current_auth(HTTPAuthorizationCredentials(scheme="Bearer", credentials=raw), db)
        if auth.account_id != device.account_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-tenant device access denied.")
        ensure_location_access(auth, device.location_id)
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Provide X-Device-Token or Bearer token.")

    tracker = _get_tracker(camera.id)
    manager = EntryExitEventManager()
    outcomes = []
    for det in payload.detections:
        tracked_dir = tracker.evaluate_zone_crossing(
            track_id=det.track_id,
            center_y_ratio=det.center_y_ratio,
            explicit_direction=det.direction if det.direction in ("entry", "exit") else None,
        )
        if tracked_dir == "in_view":
            outcomes.append({"status": "tracked_in_view_skipped", "track_id": det.track_id})
            continue

        res = manager.process_detection(
            db,
            device=device,
            camera=camera,
            external_event_id=det.external_event_id,
            track_id=det.track_id,
            direction=tracked_dir,
            consent_biometric=det.consent_biometric,
            face_image_b64=det.face_image_b64,
            embedding_vector=det.embedding_vector,
            quality_score=det.quality_score,
            occupancy_estimate=det.occupancy_estimate,
            occurred_at=det.occurred_at,
        )
        outcomes.append(res)

    db.commit()
    return {"device_code": device.device_code, "processed": len(outcomes), "results": outcomes}


@router.get("/recognition/visitors")
def list_pseudonymous_visitors(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(VisitorProfile)
        .filter(
            VisitorProfile.account_id == auth.account_id,
            VisitorProfile.verification_status != "merged",
        )
        .order_by(VisitorProfile.last_seen_at.desc())
        .limit(100)
        .all()
    )
    vis_ids = [v.id for v in rows]
    photo_counts: dict[int, int] = {}
    if vis_ids:
        active_photos = (
            db.query(VisitorPhoto)
            .filter(
                VisitorPhoto.account_id == auth.account_id,
                VisitorPhoto.visitor_profile_id.in_(vis_ids),
                VisitorPhoto.status == "active",
            )
            .all()
        )
        for p in active_photos:
            photo_counts[p.visitor_profile_id] = photo_counts.get(p.visitor_profile_id, 0) + 1

    return [
        {
            "id": v.id,
            "visitor_code": v.visitor_code,  # Pseudonymous ID only, never real name
            "visit_count": v.visit_count,
            "is_returning": v.is_returning,
            "consent_granted": v.consent_granted,
            "verification_status": v.verification_status,
            "is_demo": v.is_demo,
            "photo_status": v.photo_status,
            "active_photo_count": photo_counts.get(v.id, 1 if v.photo_status == "active" else 0),
            "photo_captured_at": v.photo_captured_at,
            "photo_expires_at": v.photo_expires_at,
            "photo_deleted_at": v.photo_deleted_at,
            "first_seen_at": v.first_seen_at,
            "last_seen_at": v.last_seen_at,
        }
        for v in rows
    ]


@router.get("/recognition/summary")
def recognition_dashboard_summary(
    location_id: int | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    all_loc_ids = [
        l.id for l in db.query(Location).filter(Location.account_id == auth.account_id).all()
    ]
    allowed_ids = filter_authorized_location_ids(auth, all_loc_ids)
    if location_id is not None:
        ensure_location_access(auth, location_id)
        allowed_ids = [location_id] if location_id in allowed_ids else []

    # 1. Visitor Dashboard Metrics
    visitors = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == auth.account_id)
        .all()
    )
    visitor_map = {v.id: v for v in visitors}
    unique_visitors = len(visitors)
    returning_visitors = sum(1 for v in visitors if v.is_returning or v.visit_count > 1)
    first_time_visitors = max(0, unique_visitors - returning_visitors)
    total_visits = sum(v.visit_count for v in visitors)
    repeat_visitor_pct = (
        round((returning_visitors / unique_visitors) * 100, 1) if unique_visitors > 0 else 0.0
    )
    repeat_visit_frequency = (
        round(total_visits / unique_visitors, 2) if unique_visitors > 0 else 0.0
    )

    visit_rows = (
        db.query(VisitorVisit)
        .filter(
            VisitorVisit.account_id == auth.account_id,
            VisitorVisit.location_id.in_(allowed_ids or [-1]),
        )
        .order_by(VisitorVisit.entered_at.desc())
        .limit(25)
        .all()
    )

    det_events = (
        db.query(PersonDetectionEvent)
        .filter(
            PersonDetectionEvent.account_id == auth.account_id,
            PersonDetectionEvent.location_id.in_(allowed_ids or [-1]),
        )
        .order_by(PersonDetectionEvent.occurred_at.desc())
        .all()
    )
    total_entry_events = sum(1 for e in det_events if e.classification != "staff" and e.direction == "entry")
    total_exit_events = sum(1 for e in det_events if e.classification != "staff" and e.direction == "exit")

    # 2. Staff Dashboard Metrics
    staff_rows = (
        db.query(StaffProfile)
        .filter(StaffProfile.account_id == auth.account_id, StaffProfile.is_active.is_(True))
        .all()
    )
    staff_map = {s.id: s for s in staff_rows}
    staff_events = (
        db.query(StaffAttendanceEvent)
        .filter(
            StaffAttendanceEvent.account_id == auth.account_id,
            StaffAttendanceEvent.location_id.in_(allowed_ids or [-1]),
        )
        .order_by(StaffAttendanceEvent.occurred_at.desc())
        .all()
    )
    staff_entry_events = sum(1 for e in staff_events if e.event_type == "entry")
    staff_exit_events = sum(1 for e in staff_events if e.event_type == "exit")

    # 3. Recognition Accuracy Dashboard Metrics
    logs = (
        db.query(RecognitionLog)
        .filter(
            RecognitionLog.account_id == auth.account_id,
            RecognitionLog.location_id.in_(allowed_ids or [-1]),
        )
        .order_by(RecognitionLog.created_at.desc())
        .all()
    )
    successful_matches = sum(
        1 for l in logs if l.outcome in ("matched_staff", "matched_visitor", "new_visitor")
    )
    unmatched_detections = sum(
        1 for l in logs if l.outcome in ("unmatched_low_confidence", "anonymous_fallback")
    )
    low_confidence_matches = sum(1 for l in logs if l.outcome == "unmatched_low_confidence")
    recognition_errors = sum(1 for l in logs if l.outcome == "error")

    return {
        "visitor_dashboard": {
            "unique_visitors": unique_visitors,
            "first_time_visitors": first_time_visitors,
            "returning_visitors": returning_visitors,
            "total_visits": total_visits,
            "repeat_visitor_percentage": repeat_visitor_pct,
            "repeat_visit_frequency": repeat_visit_frequency,
            "total_entry_events": total_entry_events,
            "total_exit_events": total_exit_events,
            "visit_history": [
                {
                    "id": vr.id,
                    "visitor_code": visitor_map[vr.visitor_profile_id].visitor_code
                    if vr.visitor_profile_id in visitor_map
                    else "VIS",
                    "visit_type": vr.visit_type,
                    "entered_at": vr.entered_at,
                    "exited_at": vr.exited_at,
                    "is_demo": vr.is_demo,
                }
                for vr in visit_rows
            ],
        },
        "staff_dashboard": {
            "total_registered_staff": len(staff_rows),
            "staff_entry_events": staff_entry_events,
            "staff_exit_events": staff_exit_events,
            "staff_visitor_contribution": 0,  # Recognized staff are strictly excluded
            "attendance_history": [
                {
                    "id": ev.id,
                    "staff_code": staff_map[ev.staff_profile_id].staff_code
                    if ev.staff_profile_id in staff_map
                    else "STF",
                    "display_name": staff_map[ev.staff_profile_id].display_name
                    if ev.staff_profile_id in staff_map
                    else "Staff",
                    "event_type": ev.event_type,
                    "confidence_score": ev.confidence_score,
                    "occurred_at": ev.occurred_at,
                }
                for ev in staff_events[:25]
            ],
        },
        "recognition_dashboard": {
            "successful_matches": successful_matches,
            "unmatched_detections": unmatched_detections,
            "low_confidence_matches": low_confidence_matches,
            "recognition_errors": recognition_errors,
            "recent_logs": [
                {
                    "id": l.id,
                    "track_id": l.track_id,
                    "outcome": l.outcome,
                    "confidence_score": l.confidence_score,
                    "threshold_used": l.threshold_used,
                    "reason": l.reason,
                    "created_at": l.created_at,
                }
                for l in logs[:25]
            ],
        },
        "recent_detections": [
            {
                "id": e.id,
                "track_id": e.track_id,
                "direction": e.direction,
                "classification": e.classification,
                "confidence_score": e.confidence_score,
                "processing_mode": e.processing_mode,
                "occurred_at": e.occurred_at,
            }
            for e in det_events[:20]
        ],
        "privacy_policy": {
            "anonymous_mode_supported": True,
            "embeddings_encrypted": True,
            "default_visitor_retention_days": PHOTO_RETENTION_DAYS,
            "pseudonymous_visitor_ids": True,
        },
    }


@router.post("/recognition/events/{event_id}/reclassify")
def reclassify_detection_event(
    event_id: int,
    payload: ReclassifyEventRequest,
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
    det = (
        db.query(PersonDetectionEvent)
        .filter(
            PersonDetectionEvent.id == event_id,
            PersonDetectionEvent.account_id == auth.account_id,
        )
        .first()
    )
    if not det:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Detection event not found.")
    ensure_location_access(auth, det.location_id)

    if payload.new_classification == "staff":
        if not payload.staff_code:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="staff_code is required.")
        staff = (
            db.query(StaffProfile)
            .filter(
                StaffProfile.account_id == auth.account_id,
                StaffProfile.staff_code == payload.staff_code,
            )
            .first()
        )
        if not staff:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff profile not found.")
        det.classification = "staff"
        det.person_profile_id = staff.person_profile_id
        det.corrected_by_user_id = auth.user.id
        db.add(
            StaffAttendanceEvent(
                account_id=auth.account_id,
                location_id=det.location_id,
                staff_profile_id=staff.id,
                camera_id=det.camera_id,
                detection_event_id=det.id,
                event_type=det.direction if det.direction in ("entry", "exit") else "entry",
                confidence_score=det.confidence_score,
                corrected_by_user_id=auth.user.id,
            )
        )
        # Remove any erroneously linked visitor visit entry for this detection
        db.query(VisitorVisit).filter(VisitorVisit.entry_event_id == det.id).delete()
    else:
        det.classification = "visitor"
        det.corrected_by_user_id = auth.user.id

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="recognition.reclassify",
        resource_type="person_detection_event",
        resource_id=str(det.id),
        details={"new_classification": payload.new_classification, "reason": payload.reason},
    )
    db.commit()
    return {"event_id": det.id, "classification": det.classification, "corrected": True}


@router.post("/recognition/consent/withdraw")
def withdraw_biometric_consent(
    payload: ConsentWithdrawRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    if payload.subject_code.startswith("VIS-"):
        try:
            res = delete_visitor_biometric_data(
                db,
                account_id=auth.account_id,
                visitor_code=payload.subject_code,
                actor_user_id=auth.user.id,
                reason=payload.reason,
            )
            return {
                "subject_code": res["visitor_code"],
                "consent_status": "withdrawn",
                "deleted_embeddings": res["deleted_embeddings"],
                "deleted_photo": res["deleted_photo"],
            }
        except FileNotFoundError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject code not found.")

    person_id: int | None = None
    if payload.subject_code.startswith("STF-"):
        stf = (
            db.query(StaffProfile)
            .filter(
                StaffProfile.account_id == auth.account_id,
                StaffProfile.staff_code == payload.subject_code,
            )
            .first()
        )
        if stf:
            stf.consent_granted = False
            person_id = stf.person_profile_id

    if person_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject code not found.")

    deleted_embeddings = (
        db.query(FaceEmbedding)
        .filter(
            FaceEmbedding.account_id == auth.account_id,
            FaceEmbedding.person_profile_id == person_id,
        )
        .delete()
    )
    now = datetime.now(timezone.utc)
    db.query(ConsentRecord).filter(
        ConsentRecord.account_id == auth.account_id,
        ConsentRecord.person_profile_id == person_id,
    ).update({"consent_status": "withdrawn", "withdrawn_at": now, "deleted_at": now})

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="privacy.withdraw_consent",
        resource_type="person_profile",
        resource_id=payload.subject_code,
        details={"deleted_embeddings": deleted_embeddings, "reason": payload.reason},
    )
    db.commit()
    return {
        "subject_code": payload.subject_code,
        "consent_status": "withdrawn",
        "deleted_embeddings": deleted_embeddings,
    }


class VisitorPhotoCaptureRequest(BaseModel):
    image_b64: str = Field(..., min_length=24)
    captured_at: datetime | None = None
    consent_granted: bool = True


class RetentionPolicyUpdateRequest(BaseModel):
    embedding_retention_mode: str = Field(..., pattern="^(mode_a|mode_b)$")
    biometric_policy_authorized: bool = False
    accept_privacy_notice: bool = False
    privacy_notice_version: str = Field(default="v1.0", max_length=32)


@router.post("/recognition/visitors/{visitor_code}/photo", status_code=status.HTTP_201_CREATED)
def capture_visitor_photo(
    visitor_code: str,
    payload: VisitorPhotoCaptureRequest,
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
):
    """Capture and encrypt a visitor photo bound to Visitor ID with a strict 7-day expiry."""
    account_id: int | None = None
    actor_user_id: int | None = None
    if x_device_token:
        tok_row = (
            db.query(DeviceAuthToken)
            .filter(DeviceAuthToken.token_hash == hash_token(x_device_token), DeviceAuthToken.is_revoked.is_(False))
            .first()
        )
        if not tok_row:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked device token.")
        dev = db.query(Device).filter(Device.id == tok_row.device_id).first()
        account_id = dev.account_id if dev else None
    elif authorization:
        from fastapi.security import HTTPAuthorizationCredentials

        raw = authorization.replace("Bearer ", "").strip()
        auth = get_current_auth(HTTPAuthorizationCredentials(scheme="Bearer", credentials=raw), db)
        account_id = auth.account_id
        actor_user_id = auth.user.id
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Provide X-Device-Token or Bearer token.")

    visitor = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == account_id, VisitorProfile.visitor_code == visitor_code.strip())
        .first()
    )
    if not visitor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visitor ID not found.")
    if not payload.consent_granted or not visitor.consent_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Visitor photo cannot be stored without explicit consent.",
        )

    img_bytes = FaceRecognizer().decode_data_url_or_b64(payload.image_b64)
    face_bytes, face_det = FaceDetector().extract_face_crop_bytes(img_bytes)
    if face_bytes is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=face_det.issue_reason or "No human face detected in image; only human face pictures can be saved.",
        )
    try:
        store_visitor_photo(
            db,
            visitor=visitor,
            image_bytes=face_bytes,
            captured_at=payload.captured_at,
            consent_granted=payload.consent_granted,
        )
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    record_audit_log(
        db,
        account_id=account_id,
        actor_user_id=actor_user_id,
        action="privacy.visitor_photo_captured",
        resource_type="visitor_profile",
        resource_id=visitor.visitor_code,
        details={
            "captured_at": visitor.photo_captured_at.isoformat() if visitor.photo_captured_at else None,
            "expires_at": visitor.photo_expires_at.isoformat() if visitor.photo_expires_at else None,
        },
    )
    db.commit()
    return {
        "visitor_code": visitor.visitor_code,
        "photo_status": visitor.photo_status,
        "photo_captured_at": visitor.photo_captured_at,
        "photo_expires_at": visitor.photo_expires_at,
        "retention_days": PHOTO_RETENTION_DAYS,
    }


@router.get("/recognition/visitors/{visitor_code}/photo")
def get_visitor_photo(
    visitor_code: str,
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
    """Retrieve a decrypted visitor photo ONLY for authorized account admins and strictly before 7-day expiry."""
    visitor = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == auth.account_id, VisitorProfile.visitor_code == visitor_code.strip())
        .first()
    )
    if not visitor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visitor not found.")
    try:
        jpeg_bytes = get_decrypted_visitor_photo(visitor)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(exc))
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@router.post("/recognition/visitors/rematch")
def rematch_visitor_image(
    payload: VisitorRematchRequest,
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
    """Compare a captured/uploaded visitor image against active, consented stored visitor embeddings."""
    recognizer = FaceRecognizer()
    img_bytes = recognizer.decode_data_url_or_b64(payload.image_b64)
    if not img_bytes or len(img_bytes) < 16:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid non-empty image required.")

    face_bytes, face_det = FaceDetector().extract_face_crop_bytes(img_bytes)
    if face_bytes is None or not face_det.is_usable:
        return {
            "matched": False,
            "decision": "rejected_invalid_face" if face_det.liveness_passed else "rejected_spoof",
            "threshold_used": payload.threshold or 0.42,
            "best_match": None,
            "candidates": [],
            "searched_visitors": 0,
            "reason": face_det.issue_reason or "No valid live human face detected in probe image.",
        }

    probe_vec, used_model = recognizer.embedding_with_meta_from_bytes(face_bytes)
    result = VisitorCounter(recognizer).find_best_matches(
        db,
        account_id=auth.account_id,
        probe_embedding=probe_vec,
        probe_model_name=used_model,
        threshold=payload.threshold,
    )
    return result


@router.get("/recognition/visitors/{visitor_code}/photos")
def list_visitor_photos(
    visitor_code: str,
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
    """List all photo records (across multiple visits) associated with one Visitor ID."""
    visitor = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == auth.account_id, VisitorProfile.visitor_code == visitor_code.strip())
        .first()
    )
    if not visitor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visitor not found.")

    rows = (
        db.query(VisitorPhoto)
        .filter(VisitorPhoto.visitor_profile_id == visitor.id)
        .order_by(VisitorPhoto.captured_at.desc(), VisitorPhoto.id.desc())
        .all()
    )
    return {
        "visitor_code": visitor.visitor_code,
        "visit_count": visitor.visit_count,
        "total_photo_records": len(rows),
        "photos": [
            {
                "id": p.id,
                "visit_id": p.visit_id,
                "status": p.status,
                "captured_at": p.captured_at,
                "expires_at": p.expires_at,
                "deleted_at": p.deleted_at,
                "quality_score": p.quality_score,
                "liveness_score": p.liveness_score,
                "liveness_passed": p.liveness_passed,
                "detector_model": p.detector_model,
            }
            for p in rows
        ],
    }


@router.get("/recognition/visitors/{visitor_code}/photos/{photo_id}")
def get_visitor_photo_by_id(
    visitor_code: str,
    photo_id: int,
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
    """Retrieve a specific decrypted photo record for a visitor before 7-day expiry."""
    visitor = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == auth.account_id, VisitorProfile.visitor_code == visitor_code.strip())
        .first()
    )
    if not visitor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visitor not found.")
    try:
        jpeg_bytes = get_decrypted_visitor_photo(visitor, photo_id=photo_id, db=db)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(exc))
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@router.get("/recognition/match-events")
def list_face_match_events(
    verification_status: str | None = None,
    limit: int = 50,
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
    """List face match decisions including pending_verification events requiring admin review."""
    q = db.query(FaceMatchEvent).filter(FaceMatchEvent.account_id == auth.account_id)
    if verification_status:
        q = q.filter(FaceMatchEvent.verification_status == verification_status)
    rows = q.order_by(FaceMatchEvent.created_at.desc(), FaceMatchEvent.id.desc()).limit(max(1, min(200, limit))).all()

    vis_ids = {
        vid
        for r in rows
        for vid in (r.matched_visitor_id, r.candidate_visitor_id)
        if vid is not None
    }
    vis_map = {}
    if vis_ids:
        vis_map = {
            v.id: v.visitor_code
            for v in db.query(VisitorProfile).filter(VisitorProfile.id.in_(list(vis_ids))).all()
        }

    return [
        {
            "id": r.id,
            "location_id": r.location_id,
            "track_id": r.track_id,
            "decision": r.decision,
            "verification_status": r.verification_status,
            "matched_visitor_code": vis_map.get(r.matched_visitor_id) if r.matched_visitor_id else None,
            "candidate_visitor_code": vis_map.get(r.candidate_visitor_id) if r.candidate_visitor_id else None,
            "confidence_score": r.confidence_score,
            "second_best_score": r.second_best_score,
            "threshold_used": r.threshold_used,
            "liveness_score": r.liveness_score,
            "quality_score": r.quality_score,
            "has_probe_photo": bool(r.probe_photo_ref),
            "reason": r.reason,
            "reviewed_at": r.reviewed_at,
            "review_notes": r.review_notes,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/recognition/match-events/{match_event_id}/probe-photo")
def get_match_event_probe_photo(
    match_event_id: int,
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
    ev = (
        db.query(FaceMatchEvent)
        .filter(FaceMatchEvent.id == match_event_id, FaceMatchEvent.account_id == auth.account_id)
        .first()
    )
    if not ev or not ev.probe_photo_ref:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Probe photo not available.")
    try:
        jpeg_bytes = get_decrypted_vault_ref(ev.probe_photo_ref)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@router.post("/recognition/match-events/{match_event_id}/resolve")
def resolve_pending_match_event(
    match_event_id: int,
    payload: ResolveMatchEventRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    """Admin review workflow for uncertain / pending_verification face matches."""
    ev = (
        db.query(FaceMatchEvent)
        .filter(FaceMatchEvent.id == match_event_id, FaceMatchEvent.account_id == auth.account_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match event not found.")
    if ev.verification_status != "pending_verification":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Match event is already resolved.")

    now = datetime.now(timezone.utc)
    probe_bytes: bytes | None = None
    if ev.probe_photo_ref:
        try:
            probe_bytes = get_decrypted_vault_ref(ev.probe_photo_ref)
        except Exception:
            probe_bytes = None

    probe_emb: list[float] | None = None
    probe_model = "opencv-sface-2021dec"
    if ev.probe_embedding_encrypted:
        try:
            dec = decrypt_json(ev.probe_embedding_encrypted)
            probe_emb = dec.get("vector")
            probe_model = dec.get("model_name") or probe_model
        except Exception:
            probe_emb = None

    if payload.action == "reject":
        delete_vault_ref(ev.probe_photo_ref)
        ev.probe_photo_ref = None
        ev.probe_embedding_encrypted = None
        ev.verification_status = "rejected"
        ev.reviewed_by_user_id = auth.user.id
        ev.reviewed_at = now
        ev.review_notes = payload.notes or "Admin rejected uncertain match"
        record_audit_log(
            db,
            account_id=auth.account_id,
            actor_user_id=auth.user.id,
            action="recognition.match_rejected",
            resource_type="face_match_event",
            resource_id=str(ev.id),
            details={"notes": ev.review_notes},
        )
        db.commit()
        return {"match_event_id": ev.id, "verification_status": ev.verification_status, "visitor_code": None}

    acct = db.query(Account).filter(Account.id == auth.account_id).first()
    is_mode_a = bool(acct and acct.embedding_retention_mode == "mode_a" and acct.biometric_policy_authorized)

    if payload.action == "confirm_existing":
        code = (payload.visitor_code or "").strip()
        if not code and ev.candidate_visitor_id:
            cand = db.query(VisitorProfile).filter(VisitorProfile.id == ev.candidate_visitor_id).first()
            code = cand.visitor_code if cand else ""
        target = (
            db.query(VisitorProfile)
            .filter(
                VisitorProfile.account_id == auth.account_id,
                VisitorProfile.visitor_code == code,
                VisitorProfile.verification_status != "merged",
            )
            .first()
        )
        if not target:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target visitor_code not found.")

        target.visit_count += 1
        target.is_returning = True
        target.last_seen_at = now

        visit_row = None
        if ev.location_id and ev.camera_id:
            visit_row = VisitorVisit(
                account_id=auth.account_id,
                location_id=ev.location_id,
                visitor_profile_id=target.id,
                camera_id=ev.camera_id,
                visit_type="returning",
                entered_at=ev.created_at or now,
            )
            db.add(visit_row)
            db.flush()

        photo_ref = None
        if probe_bytes and target.consent_granted:
            photo_row = store_visitor_photo(
                db,
                visitor=target,
                image_bytes=probe_bytes,
                captured_at=ev.created_at or now,
                consent_granted=True,
                visit_id=visit_row.id if visit_row else None,
                camera_id=ev.camera_id,
                quality_score=ev.quality_score,
                liveness_score=ev.liveness_score,
            )
            photo_ref = photo_row.photo_storage_ref

        if probe_emb:
            db.add(
                FaceEmbedding(
                    account_id=auth.account_id,
                    person_profile_id=target.person_profile_id,
                    angle_label="admin_verified",
                    encrypted_embedding=encrypt_json({"vector": probe_emb}),
                    encrypted_image_ref=photo_ref,
                    model_name=probe_model,
                    quality_score=ev.quality_score or 0.9,
                    is_active=True,
                    retention_expires_at=None if is_mode_a else (now + timedelta(days=PHOTO_RETENTION_DAYS)),
                )
            )

        delete_vault_ref(ev.probe_photo_ref)
        ev.probe_photo_ref = None
        ev.probe_embedding_encrypted = None
        ev.matched_visitor_id = target.id
        ev.visit_id = visit_row.id if visit_row else None
        ev.decision = "admin_approved_match"
        ev.verification_status = "resolved"
        ev.reviewed_by_user_id = auth.user.id
        ev.reviewed_at = now
        ev.review_notes = payload.notes or f"Confirmed match to {target.visitor_code}"
        record_audit_log(
            db,
            account_id=auth.account_id,
            actor_user_id=auth.user.id,
            action="recognition.match_resolved_existing",
            resource_type="face_match_event",
            resource_id=str(ev.id),
            details={"visitor_code": target.visitor_code, "notes": ev.review_notes},
        )
        db.commit()
        return {"match_event_id": ev.id, "verification_status": ev.verification_status, "visitor_code": target.visitor_code}

    # action == "create_new"
    counter = VisitorCounter()
    person_code, visitor_code = counter._next_codes(db)
    person = PersonProfile(account_id=auth.account_id, person_code=person_code, category="visitor")
    db.add(person)
    db.flush()
    new_vp = VisitorProfile(
        account_id=auth.account_id,
        person_profile_id=person.id,
        visitor_code=visitor_code,
        visit_count=1,
        is_returning=False,
        consent_granted=True,
        verification_status="verified",
        first_seen_at=ev.created_at or now,
        last_seen_at=ev.created_at or now,
    )
    db.add(new_vp)
    db.flush()
    db.add(
        ConsentRecord(
            account_id=auth.account_id,
            person_profile_id=person.id,
            subject_type="visitor",
            scope="biometric_recognition",
            location_id=ev.location_id,
            consent_status="granted",
            notice_version=(acct.privacy_notice_version if acct else "v1.0"),
            retention_days=PHOTO_RETENTION_DAYS if not is_mode_a else 365,
        )
    )
    visit_row = None
    if ev.location_id and ev.camera_id:
        visit_row = VisitorVisit(
            account_id=auth.account_id,
            location_id=ev.location_id,
            visitor_profile_id=new_vp.id,
            camera_id=ev.camera_id,
            visit_type="first_time",
            entered_at=ev.created_at or now,
        )
        db.add(visit_row)
        db.flush()

    photo_ref = None
    if probe_bytes:
        photo_row = store_visitor_photo(
            db,
            visitor=new_vp,
            image_bytes=probe_bytes,
            captured_at=ev.created_at or now,
            consent_granted=True,
            visit_id=visit_row.id if visit_row else None,
            camera_id=ev.camera_id,
            quality_score=ev.quality_score,
            liveness_score=ev.liveness_score,
        )
        photo_ref = photo_row.photo_storage_ref

    if probe_emb:
        db.add(
            FaceEmbedding(
                account_id=auth.account_id,
                person_profile_id=person.id,
                angle_label="admin_created",
                encrypted_embedding=encrypt_json({"vector": probe_emb}),
                encrypted_image_ref=photo_ref,
                model_name=probe_model,
                quality_score=ev.quality_score or 0.9,
                is_active=True,
                retention_expires_at=None if is_mode_a else (now + timedelta(days=PHOTO_RETENTION_DAYS)),
            )
        )

    delete_vault_ref(ev.probe_photo_ref)
    ev.probe_photo_ref = None
    ev.probe_embedding_encrypted = None
    ev.matched_visitor_id = new_vp.id
    ev.visit_id = visit_row.id if visit_row else None
    ev.decision = "admin_created_new"
    ev.verification_status = "resolved"
    ev.reviewed_by_user_id = auth.user.id
    ev.reviewed_at = now
    ev.review_notes = payload.notes or f"Created distinct visitor {new_vp.visitor_code}"
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="recognition.match_resolved_new",
        resource_type="face_match_event",
        resource_id=str(ev.id),
        details={"visitor_code": new_vp.visitor_code, "notes": ev.review_notes},
    )
    db.commit()
    return {"match_event_id": ev.id, "verification_status": ev.verification_status, "visitor_code": new_vp.visitor_code}


@router.post("/recognition/visitors/merge")
def merge_visitor_identities(
    payload: MergeVisitorsRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    """Merge duplicate source visitor into target visitor while preserving all photos, visits, and audit trail."""
    src_code = payload.source_visitor_code.strip()
    tgt_code = payload.target_visitor_code.strip()
    if src_code == tgt_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source and target visitor codes must differ.")

    src = (
        db.query(VisitorProfile)
        .filter(
            VisitorProfile.account_id == auth.account_id,
            VisitorProfile.visitor_code == src_code,
            VisitorProfile.verification_status != "merged",
        )
        .first()
    )
    tgt = (
        db.query(VisitorProfile)
        .filter(
            VisitorProfile.account_id == auth.account_id,
            VisitorProfile.visitor_code == tgt_code,
            VisitorProfile.verification_status != "merged",
        )
        .first()
    )
    if not src or not tgt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source or target Visitor ID not found.")

    moved_visits = (
        db.query(VisitorVisit)
        .filter(VisitorVisit.visitor_profile_id == src.id)
        .update({"visitor_profile_id": tgt.id}, synchronize_session=False)
    )
    moved_photos = (
        db.query(VisitorPhoto)
        .filter(VisitorPhoto.visitor_profile_id == src.id)
        .update({"visitor_profile_id": tgt.id}, synchronize_session=False)
    )
    moved_embeddings = (
        db.query(FaceEmbedding)
        .filter(FaceEmbedding.person_profile_id == src.person_profile_id)
        .update({"person_profile_id": tgt.person_profile_id}, synchronize_session=False)
    )
    db.query(PersonDetectionEvent).filter(
        PersonDetectionEvent.account_id == auth.account_id,
        PersonDetectionEvent.person_profile_id == src.person_profile_id,
    ).update({"person_profile_id": tgt.person_profile_id}, synchronize_session=False)
    db.query(FaceMatchEvent).filter(
        FaceMatchEvent.account_id == auth.account_id,
        FaceMatchEvent.matched_visitor_id == src.id,
    ).update({"matched_visitor_id": tgt.id}, synchronize_session=False)

    tgt.visit_count = int(tgt.visit_count or 0) + int(src.visit_count or 0)
    tgt.is_returning = tgt.visit_count > 1
    if src.first_seen_at and (not tgt.first_seen_at or src.first_seen_at < tgt.first_seen_at):
        tgt.first_seen_at = src.first_seen_at
    if src.last_seen_at and (not tgt.last_seen_at or src.last_seen_at > tgt.last_seen_at):
        tgt.last_seen_at = src.last_seen_at
    sync_visitor_summary_photo(db, tgt)

    src.verification_status = "merged"
    src.merged_into_visitor_id = tgt.id
    src.photo_storage_ref = None
    src.photo_status = "deleted"
    db.query(PersonProfile).filter(PersonProfile.id == src.person_profile_id).update({"is_active": False})

    now = datetime.now(timezone.utc)
    db.add(
        FaceMatchEvent(
            account_id=auth.account_id,
            matched_visitor_id=tgt.id,
            candidate_visitor_id=src.id,
            decision="admin_merged",
            verification_status="resolved",
            confidence_score=1.0,
            threshold_used=0.0,
            reason=f"Merged {src.visitor_code} into {tgt.visitor_code}: {payload.reason}"[:255],
            reviewed_by_user_id=auth.user.id,
            reviewed_at=now,
            review_notes=payload.reason,
        )
    )
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="recognition.identity_merge",
        resource_type="visitor_profile",
        resource_id=tgt.visitor_code,
        details={
            "source_visitor_code": src.visitor_code,
            "target_visitor_code": tgt.visitor_code,
            "moved_visits": moved_visits,
            "moved_photos": moved_photos,
            "moved_embeddings": moved_embeddings,
            "reason": payload.reason,
        },
    )
    db.commit()
    return {
        "merged": True,
        "source_visitor_code": src.visitor_code,
        "target_visitor_code": tgt.visitor_code,
        "target_visit_count": tgt.visit_count,
        "moved_visits": moved_visits,
        "moved_photos": moved_photos,
    }


@router.post("/recognition/visitors/{visitor_code}/split")
def split_visitor_identity(
    visitor_code: str,
    payload: SplitVisitorRequest,
    auth: AuthContext = Depends(
        require_roles("customer_account_owner", "organization_admin", "location_manager")
    ),
    db: Session = Depends(get_db),
):
    """Split specified visit_ids/photo_ids from an existing Visitor ID into a separate new Visitor ID."""
    if not payload.visit_ids and not payload.photo_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide visit_ids and/or photo_ids to split into a new Visitor ID.",
        )

    src = (
        db.query(VisitorProfile)
        .filter(
            VisitorProfile.account_id == auth.account_id,
            VisitorProfile.visitor_code == visitor_code.strip(),
            VisitorProfile.verification_status != "merged",
        )
        .first()
    )
    if not src:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visitor ID not found.")

    counter = VisitorCounter()
    person_code, new_vis_code = counter._next_codes(db)
    acct = db.query(Account).filter(Account.id == auth.account_id).first()
    new_person = PersonProfile(account_id=auth.account_id, person_code=person_code, category="visitor")
    db.add(new_person)
    db.flush()
    new_vp = VisitorProfile(
        account_id=auth.account_id,
        person_profile_id=new_person.id,
        visitor_code=new_vis_code,
        visit_count=0,
        is_returning=False,
        consent_granted=src.consent_granted,
        verification_status="verified",
    )
    db.add(new_vp)
    db.flush()
    db.add(
        ConsentRecord(
            account_id=auth.account_id,
            person_profile_id=new_person.id,
            subject_type="visitor",
            scope="biometric_recognition",
            consent_status="granted" if src.consent_granted else "declined_anonymous",
            notice_version=(acct.privacy_notice_version if acct else "v1.0"),
        )
    )

    moved_visits = 0
    if payload.visit_ids:
        moved_visits = (
            db.query(VisitorVisit)
            .filter(VisitorVisit.visitor_profile_id == src.id, VisitorVisit.id.in_(payload.visit_ids))
            .update({"visitor_profile_id": new_vp.id}, synchronize_session=False)
        )
    moved_photos = 0
    if payload.photo_ids:
        moved_photos = (
            db.query(VisitorPhoto)
            .filter(VisitorPhoto.visitor_profile_id == src.id, VisitorPhoto.id.in_(payload.photo_ids))
            .update({"visitor_profile_id": new_vp.id}, synchronize_session=False)
        )
    # Also move photos linked to split visits
    if payload.visit_ids:
        moved_photos += (
            db.query(VisitorPhoto)
            .filter(VisitorPhoto.visitor_profile_id == src.id, VisitorPhoto.visit_id.in_(payload.visit_ids))
            .update({"visitor_profile_id": new_vp.id}, synchronize_session=False)
        )

    if moved_visits == 0 and moved_photos == 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No matching visits or photos found on this visitor to split.",
        )

    # Recompute visit counts & summary photos cleanly on both visitors
    src_visits = db.query(VisitorVisit).filter(VisitorVisit.visitor_profile_id == src.id).order_by(VisitorVisit.entered_at.asc()).all()
    new_visits = db.query(VisitorVisit).filter(VisitorVisit.visitor_profile_id == new_vp.id).order_by(VisitorVisit.entered_at.asc()).all()

    src.visit_count = max(len(src_visits), max(0, int(src.visit_count or 0) - moved_visits))
    src.is_returning = src.visit_count > 1
    if src_visits:
        src.first_seen_at = src_visits[0].entered_at
        src.last_seen_at = src_visits[-1].entered_at

    new_vp.visit_count = max(len(new_visits), moved_visits or 1)
    new_vp.is_returning = new_vp.visit_count > 1
    if new_visits:
        new_vp.first_seen_at = new_visits[0].entered_at
        new_vp.last_seen_at = new_visits[-1].entered_at

    sync_visitor_summary_photo(db, src)
    sync_visitor_summary_photo(db, new_vp)

    now = datetime.now(timezone.utc)
    db.add(
        FaceMatchEvent(
            account_id=auth.account_id,
            matched_visitor_id=new_vp.id,
            candidate_visitor_id=src.id,
            decision="admin_split",
            verification_status="resolved",
            confidence_score=0.0,
            threshold_used=0.0,
            reason=f"Split {moved_visits} visit(s) & {moved_photos} photo(s) from {src.visitor_code} -> {new_vp.visitor_code}"[:255],
            reviewed_by_user_id=auth.user.id,
            reviewed_at=now,
            review_notes=payload.reason,
        )
    )
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="recognition.identity_split",
        resource_type="visitor_profile",
        resource_id=src.visitor_code,
        details={
            "source_visitor_code": src.visitor_code,
            "new_visitor_code": new_vp.visitor_code,
            "moved_visits": moved_visits,
            "moved_photos": moved_photos,
            "reason": payload.reason,
        },
    )
    db.commit()
    return {
        "split": True,
        "source_visitor_code": src.visitor_code,
        "source_visit_count": src.visit_count,
        "new_visitor_code": new_vp.visitor_code,
        "new_visit_count": new_vp.visit_count,
        "moved_visits": moved_visits,
        "moved_photos": moved_photos,
    }


@router.get("/privacy/retention-policy")
def get_retention_policy(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    acct = db.query(Account).filter(Account.id == auth.account_id).first()
    if not acct:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    return get_retention_policy_summary(db, account=acct)


@router.put("/privacy/retention-policy")
def update_retention_policy(
    payload: RetentionPolicyUpdateRequest,
    auth: AuthContext = Depends(require_roles("customer_account_owner", "organization_admin")),
    db: Session = Depends(get_db),
):
    acct = db.query(Account).filter(Account.id == auth.account_id).first()
    if not acct:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    if payload.embedding_retention_mode == "mode_a":
        if not payload.biometric_policy_authorized or not payload.accept_privacy_notice:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mode A requires explicit administrator biometric authorization and privacy notice acceptance.",
            )
        acct.embedding_retention_mode = "mode_a"
        acct.biometric_policy_authorized = True
        acct.privacy_notice_version = payload.privacy_notice_version
        acct.privacy_notice_accepted_at = datetime.now(timezone.utc)
        acct.privacy_notice_accepted_by_user_id = auth.user.id
    else:
        acct.embedding_retention_mode = "mode_b"
        acct.biometric_policy_authorized = False
        if payload.accept_privacy_notice:
            acct.privacy_notice_version = payload.privacy_notice_version
            acct.privacy_notice_accepted_at = datetime.now(timezone.utc)
            acct.privacy_notice_accepted_by_user_id = auth.user.id

    acct.photo_retention_days = PHOTO_RETENTION_DAYS  # Hard 7-day cap
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="privacy.retention_policy_updated",
        resource_type="account",
        resource_id=str(auth.account_id),
        details={
            "embedding_retention_mode": acct.embedding_retention_mode,
            "biometric_policy_authorized": acct.biometric_policy_authorized,
            "photo_retention_days": PHOTO_RETENTION_DAYS,
            "privacy_notice_version": acct.privacy_notice_version,
        },
    )
    db.commit()
    db.refresh(acct)
    return get_retention_policy_summary(db, account=acct)


@router.post("/privacy/retention/cleanup")
def trigger_retention_cleanup(
    auth: AuthContext = Depends(require_roles("customer_account_owner", "organization_admin")),
    db: Session = Depends(get_db),
):
    result = run_retention_cleanup(db, account_id=auth.account_id, actor_user_id=auth.user.id)
    acct = db.query(Account).filter(Account.id == auth.account_id).first()
    return {
        "cleanup": result,
        "policy": get_retention_policy_summary(db, account=acct) if acct else None,
    }


@router.delete("/privacy/visitors/{visitor_code}")
def delete_single_visitor_data(
    visitor_code: str,
    reason: str = "Visitor data deletion request",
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
    try:
        return delete_visitor_biometric_data(
            db,
            account_id=auth.account_id,
            visitor_code=visitor_code,
            actor_user_id=auth.user.id,
            reason=reason,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.delete("/privacy/account-data")
def delete_account_retention_data(
    auth: AuthContext = Depends(require_roles("customer_account_owner")),
    db: Session = Depends(get_db),
):
    return delete_account_visitor_and_biometric_data(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
    )


@router.post("/recognition/retention/purge")
def purge_expired_embeddings(
    auth: AuthContext = Depends(require_roles("customer_account_owner", "organization_admin")),
    db: Session = Depends(get_db),
):
    res = run_retention_cleanup(db, account_id=auth.account_id, actor_user_id=auth.user.id)
    return {
        "purged_expired_embeddings": res["deleted_embeddings"],
        "deleted_expired_photos": res["deleted_photos"],
    }


class SimulateRecognitionRequest(BaseModel):
    scenario: str = Field(
        ...,
        pattern="^(new_visitor|returning_visitor|staff_entry|low_confidence|anonymous_opt_out)$",
    )
    location_id: int | None = None


@router.post("/recognition/simulate")
def simulate_recognition_scenario(
    payload: SimulateRecognitionRequest,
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
    """
    Runs a clearly labeled Demo Recognition scenario through the 7-component pipeline
    without falsely marking any hardware camera as live/Online.
    """
    cam_query = (
        db.query(Camera, Device)
        .join(Device, Device.id == Camera.device_id)
        .filter(Camera.account_id == auth.account_id)
    )
    if payload.location_id is not None:
        ensure_location_access(auth, payload.location_id)
        cam_query = cam_query.filter(Camera.location_id == payload.location_id)
    row = cam_query.order_by(Camera.id.asc()).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No registered camera found for simulation.")
    camera, device = row

    manager = EntryExitEventManager()
    ext_id = f"SIM-{uuid.uuid4().hex[:10]}"
    trk_id = f"TRK-SIM-{uuid.uuid4().hex[:6]}"

    if payload.scenario == "anonymous_opt_out":
        res = manager.process_detection(
            db,
            device=device,
            camera=camera,
            external_event_id=ext_id,
            track_id=trk_id,
            direction="entry",
            consent_biometric=False,
        )
    elif payload.scenario == "low_confidence":
        res = manager.process_detection(
            db,
            device=device,
            camera=camera,
            external_event_id=ext_id,
            track_id=trk_id,
            direction="entry",
            consent_biometric=True,
            quality_score=0.28,
            embedding_vector=[0.1] * 16,
        )
    elif payload.scenario == "staff_entry":
        staff = (
            db.query(StaffProfile)
            .filter(StaffProfile.account_id == auth.account_id, StaffProfile.is_active.is_(True))
            .first()
        )
        if not staff:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enroll a staff member first.")
        # Ensure staff has a deterministic demo embedding if seeded without one
        emb = (
            db.query(FaceEmbedding)
            .filter(FaceEmbedding.person_profile_id == staff.person_profile_id)
            .first()
        )
        vec = [1.0 if i == 0 else 0.0 for i in range(16)]
        if not emb:
            db.add(
                FaceEmbedding(
                    account_id=auth.account_id,
                    person_profile_id=staff.person_profile_id,
                    angle_label="front",
                    encrypted_embedding=encrypt_json({"vector": vec}),
                    model_name="billguard-face-embedder-v1",
                    quality_score=0.95,
                )
            )
            db.flush()
        else:
            from app.security.encryption import decrypt_json
            vec = decrypt_json(emb.encrypted_embedding).get("vector", vec)
        res = manager.process_detection(
            db,
            device=device,
            camera=camera,
            external_event_id=ext_id,
            track_id=trk_id,
            direction="entry",
            consent_biometric=True,
            embedding_vector=vec,
        )
    elif payload.scenario == "returning_visitor":
        first_vis = (
            db.query(VisitorProfile)
            .filter(VisitorProfile.account_id == auth.account_id, VisitorProfile.consent_granted.is_(True))
            .order_by(VisitorProfile.id.asc())
            .first()
        )
        vec = [1.0 if i == 5 else 0.0 for i in range(16)]
        if first_vis:
            emb = (
                db.query(FaceEmbedding)
                .filter(FaceEmbedding.person_profile_id == first_vis.person_profile_id)
                .first()
            )
            if not emb:
                db.add(
                    FaceEmbedding(
                        account_id=auth.account_id,
                        person_profile_id=first_vis.person_profile_id,
                        angle_label="auto",
                        encrypted_embedding=encrypt_json({"vector": vec}),
                        model_name="billguard-face-embedder-v1",
                        quality_score=0.92,
                    )
                )
                db.flush()
            else:
                from app.security.encryption import decrypt_json
                vec = decrypt_json(emb.encrypted_embedding).get("vector", vec)
        res = manager.process_detection(
            db,
            device=device,
            camera=camera,
            external_event_id=ext_id,
            track_id=trk_id,
            direction="entry",
            consent_biometric=True,
            embedding_vector=vec,
        )
    else:
        # new_visitor with a distinct 16-d vector avoiding seeded staff (0) and VIS-0001 (5)
        seed_val = uuid.uuid4().int
        slot_a = 6 + (seed_val % 5)
        slot_b = 11 + ((seed_val >> 4) % 5)
        vec = [0.0] * 16
        vec[slot_a] = 1.0
        vec[slot_b] = round(0.15 + ((seed_val >> 8) % 70) / 100.0, 3)
        res = manager.process_detection(
            db,
            device=device,
            camera=camera,
            external_event_id=ext_id,
            track_id=trk_id,
            direction="entry",
            consent_biometric=True,
            embedding_vector=vec,
        )

    db.commit()
    return res
