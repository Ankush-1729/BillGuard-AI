from datetime import datetime, timezone
import uuid
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models import (
    Camera,
    CameraHealth,
    ConsentRecord,
    Device,
    DeviceAuthToken,
    DeviceConnectionLog,
    HardwareEvent,
    OccupancySnapshot,
    PersonProfile,
    StaffAttendanceEvent,
    StaffProfile,
    VisitorEvent,
    VisitorProfile,
    VisitorVisit,
)
from app.security.passwords import hash_token
from app.security.rate_limit import hardware_rate_limiter


def _utc_ts(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def verify_hardware_device(
    db: Session,
    *,
    device_code: str,
    raw_token: str | None,
    claimed_location_id: int | None = None,
    rate_scope: str = "telemetry",
) -> tuple[Device, Camera | None]:
    """Authenticate a Raspberry Pi / edge camera via X-Device-Token, rate limit, and location lock."""
    max_req = 900 if rate_scope == "video_frame" else 240
    hardware_rate_limiter.check(f"{device_code}:{rate_scope}", max_requests=max_req, window_seconds=60)

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Device-Token header.",
        )

    device = db.query(Device).filter(Device.device_code == device_code.strip()).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hardware device not found.")

    from app.models import Account

    acct = db.query(Account).filter(Account.id == device.account_id).first()
    if not acct or acct.approval_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace is pending Super Admin approval or suspended.",
        )

    token_row = (
        db.query(DeviceAuthToken)
        .filter(
            DeviceAuthToken.device_id == device.id,
            DeviceAuthToken.token_hash == hash_token(raw_token.strip()),
            DeviceAuthToken.is_revoked.is_(False),
        )
        .first()
    )
    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked device token.",
        )

    if claimed_location_id is not None and claimed_location_id != device.location_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-location telemetry rejected: device is bound to a different location.",
        )

    token_row.last_used_at = datetime.now(timezone.utc)
    camera = db.query(Camera).filter(Camera.device_id == device.id).first()
    return device, camera


def reconcile_location_occupancy(
    db: Session,
    *,
    account_id: int,
    location_id: int,
    is_demo: bool = False,
) -> OccupancySnapshot:
    """
    Reconcile visitor and staff occupancy independently from verified database events.
    Never blindly trust raw occupancy counts supplied by edge devices.
    """
    events = (
        db.query(HardwareEvent)
        .filter(
            HardwareEvent.account_id == account_id,
            HardwareEvent.location_id == location_id,
            HardwareEvent.is_demo.is_(is_demo),
        )
        .all()
    )

    visitor_entries = sum(1 for e in events if e.event_type == "visitor_entry")
    visitor_exits = sum(1 for e in events if e.event_type == "visitor_exit")
    staff_entries = sum(1 for e in events if e.event_type == "staff_entry")
    staff_exits = sum(1 for e in events if e.event_type == "staff_exit")

    visitor_occ = max(0, visitor_entries - visitor_exits)
    staff_occ = max(0, staff_entries - staff_exits)

    snap = (
        db.query(OccupancySnapshot)
        .filter(
            OccupancySnapshot.account_id == account_id,
            OccupancySnapshot.location_id == location_id,
            OccupancySnapshot.is_demo.is_(is_demo),
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    if not snap:
        snap = OccupancySnapshot(
            account_id=account_id,
            location_id=location_id,
            visitor_occupancy=visitor_occ,
            staff_occupancy=staff_occ,
            total_occupancy=visitor_occ + staff_occ,
            total_entries=visitor_entries + staff_entries,
            total_exits=visitor_exits + staff_exits,
            is_demo=is_demo,
            updated_at=now,
        )
        db.add(snap)
    else:
        snap.visitor_occupancy = visitor_occ
        snap.staff_occupancy = staff_occ
        snap.total_occupancy = visitor_occ + staff_occ
        snap.total_entries = visitor_entries + staff_entries
        snap.total_exits = visitor_exits + staff_exits
        snap.updated_at = now
    db.flush()
    return snap


def record_visitor_entry_or_exit(
    db: Session,
    *,
    device: Device,
    camera: Camera | None,
    direction: str,  # "entry" | "exit"
    external_event_id: str,
    track_id: str | None = None,
    pseudonymous_visitor_id: str | None = None,
    visit_session_id: str | None = None,
    consent_granted: bool = True,
    confidence: float | None = None,
    face_image_b64: str | None = None,
    occurred_at: datetime | None = None,
) -> tuple[bool, HardwareEvent | None]:
    """
    Idempotently store a visitor entry/exit event with consent-respecting visitor profiling.
    Returns (inserted, hardware_event).
    """
    existing = (
        db.query(HardwareEvent)
        .filter(
            HardwareEvent.device_id == device.id,
            HardwareEvent.external_event_id == external_event_id,
        )
        .first()
    )
    if existing:
        return False, existing

    ts = _utc_ts(occurred_at)
    hw_type = "visitor_entry" if direction == "entry" else "visitor_exit"
    category = "visitor" if consent_granted else "anonymous"
    vis_code = pseudonymous_visitor_id if consent_granted else None

    # Privacy-first: only maintain pseudonymous VisitorProfile when consent is granted
    vp: VisitorProfile | None = None
    match_meta: dict | None = None
    if consent_granted:
        code = vis_code or f"VIS-HW-{uuid.uuid4().hex[:6].upper()}"
        vp = (
            db.query(VisitorProfile)
            .filter(VisitorProfile.account_id == device.account_id, VisitorProfile.visitor_code == code)
            .first()
        )

        # If edge sent a session-scoped track ID on exit, resolve the rematched VIS-xxxx from the matching entry
        if not vp and direction == "exit" and (visit_session_id or track_id):
            entry_q = db.query(HardwareEvent).filter(
                HardwareEvent.account_id == device.account_id,
                HardwareEvent.device_id == device.id,
                HardwareEvent.event_type == "visitor_entry",
                HardwareEvent.pseudonymous_visitor_code.isnot(None),
            )
            if visit_session_id:
                matched_entry = (
                    entry_q.filter(HardwareEvent.visit_session_id == visit_session_id)
                    .order_by(HardwareEvent.occurred_at.desc())
                    .first()
                )
            else:
                matched_entry = None
            if not matched_entry and track_id:
                matched_entry = (
                    entry_q.filter(HardwareEvent.track_id == track_id)
                    .order_by(HardwareEvent.occurred_at.desc())
                    .first()
                )
            if matched_entry and matched_entry.pseudonymous_visitor_code:
                vp = (
                    db.query(VisitorProfile)
                    .filter(
                        VisitorProfile.account_id == device.account_id,
                        VisitorProfile.visitor_code == matched_entry.pseudonymous_visitor_code,
                    )
                    .first()
                )

        # Decode captured image once when provided on entry and validate human face + liveness
        img_bytes: bytes | None = None
        face_bytes: bytes | None = None
        face_det = None
        if face_image_b64 and direction == "entry":
            from app.integrations.vision.face_detector import FaceDetector
            from app.integrations.vision.face_recognizer import FaceRecognizer

            decoded = FaceRecognizer().decode_data_url_or_b64(face_image_b64)
            if decoded and len(decoded) >= 16:
                img_bytes = decoded
                face_bytes, face_det = FaceDetector().extract_face_crop_bytes(decoded)

        # Reject non-face objects, posters, blurry/tiny faces, and spoofed screens without creating a Visitor ID
        if direction == "entry" and img_bytes is not None and (face_bytes is None or (face_det is not None and not face_det.is_usable)):
            from app.models import FaceMatchEvent, RecognitionLog

            liv_ok = face_det.liveness_passed if face_det else False
            liv_score = face_det.liveness_score if face_det else 0.0
            q_score = face_det.quality_score if face_det else 0.0
            reject_reason = (face_det.issue_reason if face_det else None) or "No valid live human face detected"
            decision = "rejected_spoof" if not liv_ok else "rejected_invalid_face"

            db.add(
                FaceMatchEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id if camera else None,
                    device_id=device.id,
                    track_id=track_id,
                    external_event_id=external_event_id,
                    decision=decision,
                    verification_status="rejected",
                    confidence_score=0.0,
                    second_best_score=0.0,
                    threshold_used=0.0,
                    liveness_score=liv_score,
                    quality_score=q_score,
                    reason=reject_reason[:255],
                )
            )
            if camera:
                db.add(
                    RecognitionLog(
                        account_id=device.account_id,
                        location_id=device.location_id,
                        camera_id=camera.id,
                        track_id=track_id or "unknown",
                        outcome="unmatched_low_confidence",
                        confidence_score=q_score,
                        threshold_used=0.0,
                        reason=reject_reason[:255],
                        is_demo=False,
                    )
                )
            hw_reject = HardwareEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                device_id=device.id,
                camera_id=camera.id if camera else None,
                external_event_id=external_event_id,
                track_id=track_id,
                event_type="rejected_non_face",
                person_category="unknown",
                pseudonymous_visitor_code=None,
                visit_session_id=visit_session_id,
                confidence_score=q_score,
                consent_granted=consent_granted,
                raw_payload_json={
                    "outcome": decision,
                    "visitor_code": None,
                    "is_returning": False,
                    "visit_count": None,
                    "confidence": 0.0,
                    "photo_status": "none",
                    "reason": reject_reason,
                },
                is_demo=False,
                occurred_at=ts,
            )
            db.add(hw_reject)
            db.flush()
            return False, hw_reject

        visit_row: VisitorVisit | None = None
        if vp:
            if direction == "entry":
                vp.visit_count += 1
                vp.is_returning = vp.visit_count > 1
            vp.last_seen_at = ts
            match_meta = {
                "outcome": "matched_visitor" if vp.is_returning else "existing_visitor",
                "visitor_code": vp.visitor_code,
                "is_returning": vp.is_returning,
                "visit_count": vp.visit_count,
                "confidence": confidence or 1.0,
                "photo_status": vp.photo_status,
            }
        elif direction == "entry" and face_bytes is not None:
            # Rematch against active consented visitor embeddings or create ONE new VIS-xxxx profile
            from app.integrations.vision.face_recognizer import FaceRecognizer
            from app.integrations.vision.visitor_counter import VisitorCounter
            from app.models import FaceEmbedding, FaceMatchEvent, PersonDetectionEvent, RecognitionLog
            from app.security.encryption import encrypt_json
            from app.services.retention_service import store_pending_probe_photo, store_visitor_photo

            recognizer = FaceRecognizer()
            probe_vec, model_name = recognizer.embedding_with_meta_from_bytes(face_bytes)
            counter = VisitorCounter(recognizer)
            q_score = face_det.quality_score if face_det else (confidence or 0.85)
            liv_score = face_det.liveness_score if face_det else 0.9
            liv_ok = face_det.liveness_passed if face_det else True
            det_model = face_det.detector_model if face_det else "yunet_2023mar"

            match_res = counter.evaluate_or_create_visitor(
                db,
                account_id=device.account_id,
                probe_embedding=probe_vec,
                direction="entry",
                probe_model_name=model_name,
                quality_score=q_score,
                now=ts,
                location_id=device.location_id,
            )

            if match_res.outcome == "pending_verification":
                probe_ref = store_pending_probe_photo(
                    account_id=device.account_id,
                    image_bytes=face_bytes,
                )
                match_ev = FaceMatchEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id if camera else None,
                    device_id=device.id,
                    track_id=track_id,
                    external_event_id=external_event_id,
                    candidate_visitor_id=match_res.candidate_visitor.id if match_res.candidate_visitor else None,
                    decision="pending_verification",
                    verification_status="pending_verification",
                    confidence_score=match_res.score,
                    second_best_score=match_res.second_best_score,
                    threshold_used=match_res.threshold_used,
                    liveness_score=liv_score,
                    quality_score=q_score,
                    probe_photo_ref=probe_ref,
                    probe_embedding_encrypted=encrypt_json({"vector": probe_vec, "model_name": model_name}),
                    reason=match_res.reason[:255],
                )
                db.add(match_ev)
                db.flush()
                if camera:
                    db.add(
                        RecognitionLog(
                            account_id=device.account_id,
                            location_id=device.location_id,
                            camera_id=camera.id,
                            track_id=track_id or "pending",
                            outcome="unmatched_low_confidence",
                            confidence_score=match_res.score,
                            threshold_used=match_res.threshold_used,
                            reason=match_res.reason[:255],
                            is_demo=False,
                        )
                    )
                hw_pending = HardwareEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    device_id=device.id,
                    camera_id=camera.id if camera else None,
                    external_event_id=external_event_id,
                    track_id=track_id,
                    event_type="pending_verification",
                    person_category="unknown",
                    pseudonymous_visitor_code=None,
                    visit_session_id=visit_session_id,
                    confidence_score=match_res.score,
                    consent_granted=consent_granted,
                    raw_payload_json={
                        "outcome": "pending_verification",
                        "match_event_id": match_ev.id,
                        "candidate_visitor_code": match_res.candidate_visitor.visitor_code if match_res.candidate_visitor else None,
                        "visitor_code": None,
                        "is_returning": False,
                        "visit_count": None,
                        "confidence": match_res.score,
                        "second_best_score": match_res.second_best_score,
                        "photo_status": "pending_verification",
                        "reason": match_res.reason,
                    },
                    is_demo=False,
                    occurred_at=ts,
                )
                db.add(hw_pending)
                db.flush()
                return False, hw_pending

            vp = match_res.visitor
            outcome = match_res.outcome
            match_score = match_res.score

            if camera:
                visit_row = VisitorVisit(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    visitor_profile_id=vp.id,
                    camera_id=camera.id,
                    visit_type="returning" if vp.is_returning else "first_time",
                    entered_at=ts,
                    is_demo=False,
                )
                db.add(visit_row)
                db.flush()

            photo_row = store_visitor_photo(
                db,
                visitor=vp,
                image_bytes=face_bytes,
                captured_at=ts,
                consent_granted=consent_granted,
                visit_id=visit_row.id if visit_row else None,
                camera_id=camera.id if camera else None,
                quality_score=q_score,
                liveness_score=liv_score,
                liveness_passed=liv_ok,
                detector_model=det_model,
            )
            db.query(FaceEmbedding).filter(
                FaceEmbedding.account_id == device.account_id,
                FaceEmbedding.person_profile_id == vp.person_profile_id,
                FaceEmbedding.encrypted_image_ref.is_(None),
            ).update({"encrypted_image_ref": photo_row.photo_storage_ref})

            db.add(
                FaceMatchEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id if camera else None,
                    device_id=device.id,
                    track_id=track_id,
                    external_event_id=external_event_id,
                    matched_visitor_id=vp.id,
                    visit_id=visit_row.id if visit_row else None,
                    decision="matched_existing" if outcome == "matched_visitor" else "new_visitor",
                    verification_status="verified",
                    confidence_score=match_score,
                    second_best_score=match_res.second_best_score,
                    threshold_used=match_res.threshold_used,
                    liveness_score=liv_score,
                    quality_score=q_score,
                    reason=match_res.reason[:255],
                )
            )

            if camera:
                det_exists = (
                    db.query(PersonDetectionEvent)
                    .filter(
                        PersonDetectionEvent.camera_id == camera.id,
                        PersonDetectionEvent.external_event_id == external_event_id,
                    )
                    .first()
                )
                if not det_exists:
                    db.add(
                        PersonDetectionEvent(
                            account_id=device.account_id,
                            location_id=device.location_id,
                            camera_id=camera.id,
                            track_id=track_id or vp.visitor_code,
                            external_event_id=external_event_id,
                            direction="entry",
                            classification="visitor",
                            person_profile_id=vp.person_profile_id,
                            confidence_score=match_score,
                            processing_mode="recognized",
                            is_demo=False,
                            occurred_at=ts,
                        )
                    )
                db.add(
                    RecognitionLog(
                        account_id=device.account_id,
                        location_id=device.location_id,
                        camera_id=camera.id,
                        track_id=track_id or vp.visitor_code,
                        outcome=outcome,
                        confidence_score=match_score,
                        threshold_used=match_res.threshold_used,
                        reason=(
                            f"Rematched returning visitor {vp.visitor_code} (visit #{vp.visit_count})"
                            if outcome == "matched_visitor"
                            else f"New visitor {vp.visitor_code} captured with encrypted face photo & embedding"
                        ),
                        is_demo=False,
                    )
                )

            match_meta = {
                "outcome": outcome,
                "visitor_code": vp.visitor_code,
                "is_returning": vp.is_returning,
                "visit_count": vp.visit_count,
                "confidence": round(match_score, 4),
                "photo_status": vp.photo_status,
            }
        elif direction == "entry":
            # No captured image provided -> fall back to explicit/edge visitor code
            if db.query(VisitorProfile).filter(VisitorProfile.visitor_code == code).first():
                code = f"{code[:22]}-A{device.account_id}"
                while db.query(VisitorProfile).filter(VisitorProfile.visitor_code == code).first():
                    code = f"VIS-{uuid.uuid4().hex[:8].upper()}"
            pp = PersonProfile(
                account_id=device.account_id,
                person_code=f"PER-{uuid.uuid4().hex[:6].upper()}",
                category="visitor",
            )
            db.add(pp)
            db.flush()
            vp = VisitorProfile(
                account_id=device.account_id,
                person_profile_id=pp.id,
                visitor_code=code,
                visit_count=1,
                is_returning=False,
                consent_granted=True,
                is_demo=False,
                first_seen_at=ts,
                last_seen_at=ts,
            )
            db.add(vp)
            db.flush()
            db.add(
                ConsentRecord(
                    account_id=device.account_id,
                    person_profile_id=pp.id,
                    subject_type="visitor",
                    scope="biometric_recognition",
                    location_id=device.location_id,
                    consent_status="granted",
                    notice_version="v1.0",
                )
            )
            match_meta = {
                "outcome": "new_visitor",
                "visitor_code": vp.visitor_code,
                "is_returning": False,
                "visit_count": 1,
                "confidence": confidence or 1.0,
                "photo_status": vp.photo_status,
            }

        vis_code = vp.visitor_code if vp else code

        if vp and camera:
            if direction == "entry":
                if visit_row is None:
                    visit_row = VisitorVisit(
                        account_id=device.account_id,
                        location_id=device.location_id,
                        visitor_profile_id=vp.id,
                        camera_id=camera.id,
                        visit_type="returning" if vp.is_returning else "first_time",
                        entered_at=ts,
                        is_demo=False,
                    )
                    db.add(visit_row)
                    db.flush()
            else:
                open_visit = (
                    db.query(VisitorVisit)
                    .filter(
                        VisitorVisit.account_id == device.account_id,
                        VisitorVisit.visitor_profile_id == vp.id,
                        VisitorVisit.exited_at.is_(None),
                    )
                    .order_by(VisitorVisit.entered_at.desc())
                    .first()
                )
                if open_visit:
                    open_visit.exited_at = ts

        if vp and face_bytes is not None and direction == "entry" and match_meta and match_meta.get("outcome") not in ("matched_visitor", "new_visitor"):
            # Pre-existing visitor matched by explicit visitor_code with a newly captured face photo
            from datetime import timedelta as _td
            from app.integrations.vision.face_recognizer import FaceRecognizer
            from app.models import Account, FaceEmbedding
            from app.security.encryption import encrypt_json
            from app.services.retention_service import PHOTO_RETENTION_DAYS, store_visitor_photo

            store_visitor_photo(
                db,
                visitor=vp,
                image_bytes=face_bytes,
                captured_at=ts,
                consent_granted=consent_granted,
                visit_id=visit_row.id if visit_row else None,
                camera_id=camera.id if camera else None,
                quality_score=face_det.quality_score if face_det else 0.85,
                liveness_score=face_det.liveness_score if face_det else 0.9,
                liveness_passed=face_det.liveness_passed if face_det else True,
                detector_model=face_det.detector_model if face_det else "yunet_2023mar",
            )
            has_emb = (
                db.query(FaceEmbedding)
                .filter(
                    FaceEmbedding.account_id == device.account_id,
                    FaceEmbedding.person_profile_id == vp.person_profile_id,
                    FaceEmbedding.is_active.is_(True),
                )
                .first()
            )
            if not has_emb:
                recognizer = FaceRecognizer()
                acct = db.query(Account).filter(Account.id == device.account_id).first()
                is_mode_a = bool(
                    acct and acct.embedding_retention_mode == "mode_a" and acct.biometric_policy_authorized
                )
                vec, used_model = recognizer.embedding_with_meta_from_bytes(face_bytes)
                db.add(
                    FaceEmbedding(
                        account_id=device.account_id,
                        person_profile_id=vp.person_profile_id,
                        angle_label="auto",
                        encrypted_embedding=encrypt_json({"vector": vec}),
                        encrypted_image_ref=vp.photo_storage_ref,
                        model_name=used_model,
                        quality_score=confidence or 0.85,
                        is_active=True,
                        retention_expires_at=None if is_mode_a else (ts + _td(days=PHOTO_RETENTION_DAYS)),
                    )
                )
            match_meta["photo_status"] = vp.photo_status

    # Also write to visitor_events (deduped) so analytics_service picks up live entries/exits cleanly
    if camera:
        ve_exists = (
            db.query(VisitorEvent)
            .filter(VisitorEvent.camera_id == camera.id, VisitorEvent.external_event_id == external_event_id)
            .first()
        )
        if not ve_exists:
            db.add(
                VisitorEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    external_event_id=external_event_id,
                    entries_count=1 if direction == "entry" else 0,
                    exits_count=1 if direction == "exit" else 0,
                    occupancy_estimate=None,
                    is_demo=False,
                    occurred_at=ts,
                )
            )

    hw = HardwareEvent(
        account_id=device.account_id,
        location_id=device.location_id,
        device_id=device.id,
        camera_id=camera.id if camera else None,
        external_event_id=external_event_id,
        track_id=track_id,
        event_type=hw_type,
        person_category=category,
        pseudonymous_visitor_code=vis_code,
        visit_session_id=visit_session_id,
        confidence_score=confidence,
        consent_granted=consent_granted,
        raw_payload_json=match_meta,
        is_demo=False,
        occurred_at=ts,
    )
    db.add(hw)
    device.status = "Online"
    device.is_demo = False
    if camera:
        camera.last_heartbeat_at = datetime.now(timezone.utc)
    db.flush()
    return True, hw


def record_staff_hardware_event(
    db: Session,
    *,
    device: Device,
    camera: Camera | None,
    external_event_id: str,
    staff_code: str,
    raw_event_type: str,  # staff_entry | staff_exit | entry | exit
    track_id: str | None = None,
    confidence: float | None = None,
    occurred_at: datetime | None = None,
) -> tuple[bool, HardwareEvent | None]:
    existing = (
        db.query(HardwareEvent)
        .filter(
            HardwareEvent.device_id == device.id,
            HardwareEvent.external_event_id == external_event_id,
        )
        .first()
    )
    if existing:
        return False, existing

    ts = _utc_ts(occurred_at)
    normalized = "staff_entry" if raw_event_type in ("staff_entry", "entry") else "staff_exit"
    direction = "entry" if normalized == "staff_entry" else "exit"

    staff = (
        db.query(StaffProfile)
        .filter(StaffProfile.account_id == device.account_id, StaffProfile.staff_code == staff_code.strip())
        .first()
    )
    if staff and camera:
        db.add(
            StaffAttendanceEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                staff_profile_id=staff.id,
                camera_id=camera.id,
                event_type=direction,
                confidence_score=confidence or 0.9,
                is_demo=False,
                occurred_at=ts,
            )
        )

    hw = HardwareEvent(
        account_id=device.account_id,
        location_id=device.location_id,
        device_id=device.id,
        camera_id=camera.id if camera else None,
        external_event_id=external_event_id,
        track_id=track_id,
        event_type=normalized,
        person_category="staff",
        staff_code=staff_code.strip(),
        confidence_score=confidence,
        consent_granted=True,
        is_demo=False,
        occurred_at=ts,
    )
    db.add(hw)
    device.status = "Online"
    device.is_demo = False
    if camera:
        camera.last_heartbeat_at = datetime.now(timezone.utc)
    db.flush()
    return True, hw


def mark_device_connection_transition(
    db: Session,
    *,
    device: Device,
    previous_status: str,
    new_status: str,
    ip_address: str | None = None,
) -> None:
    if previous_status == new_status:
        return
    ev_type = "heartbeat_online" if new_status == "Online" else "disconnected"
    db.add(
        DeviceConnectionLog(
            account_id=device.account_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type=ev_type,
            details=f"Status transitioned {previous_status} -> {new_status}",
            ip_address=ip_address,
        )
    )
    if new_status == "Online":
        db.add(
            CameraHealth(
                camera_id=device.camera.id,
                status=new_status,
                message="Edge device online",
            )
        ) if device.camera else None
