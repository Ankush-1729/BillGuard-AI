"""Component 7: Entry/Exit Event Manager (orchestrates components 1–6 cleanly)."""

from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.integrations.vision.face_detector import FaceDetector
from app.integrations.vision.face_recognizer import (
    DEFAULT_STAFF_THRESHOLD,
    DEFAULT_VISITOR_THRESHOLD,
    LOW_CONFIDENCE_FLOOR,
    FaceRecognizer,
    normalize_vector,
)
from app.integrations.vision.person_tracker import PersonTracker
from app.integrations.vision.staff_classifier import StaffClassifier
from app.integrations.vision.visitor_counter import VisitorCounter
from app.models.devices import Camera, Device, VisitorEvent
from app.models.recognition import (
    FaceMatchEvent,
    PersonDetectionEvent,
    RecognitionLog,
    StaffAttendanceEvent,
    VisitorVisit,
)
from app.security.encryption import encrypt_json


class EntryExitEventManager:
    def __init__(self) -> None:
        self.face_detector = FaceDetector()
        self.recognizer = FaceRecognizer()
        self.tracker = PersonTracker()
        self.staff_classifier = StaffClassifier(self.recognizer)
        self.visitor_counter = VisitorCounter(self.recognizer)

    def process_detection(
        self,
        db: Session,
        *,
        device: Device,
        camera: Camera,
        external_event_id: str,
        track_id: str,
        direction: str,
        consent_biometric: bool = True,
        face_image_b64: str | None = None,
        embedding_vector: list[float] | None = None,
        probe_model_name: str | None = None,
        quality_score: float | None = None,
        liveness_score: float | None = None,
        liveness_passed: bool = True,
        detector_model: str = "yunet_2023mar",
        occupancy_estimate: int | None = None,
        occurred_at: datetime | None = None,
    ) -> dict:
        # 1. Deduplicate event by (camera_id, external_event_id)
        existing = (
            db.query(PersonDetectionEvent)
            .filter(
                PersonDetectionEvent.camera_id == camera.id,
                PersonDetectionEvent.external_event_id == external_event_id,
            )
            .first()
        )
        if existing:
            return {"status": "duplicate_skipped", "external_event_id": external_event_id}

        ts = occurred_at or datetime.now(timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)

        # 2. Privacy-preserving anonymous counting alternative when visitor declines consent
        if not consent_biometric:
            det = PersonDetectionEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                track_id=track_id,
                external_event_id=external_event_id,
                direction=direction,
                classification="anonymous",
                person_profile_id=None,
                confidence_score=0.0,
                processing_mode="anonymous_counting",
                occurred_at=ts,
            )
            db.add(det)
            db.add(
                VisitorEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    external_event_id=external_event_id,
                    entries_count=1 if direction == "entry" else 0,
                    exits_count=1 if direction == "exit" else 0,
                    occupancy_estimate=occupancy_estimate,
                    is_demo=False,
                    occurred_at=ts,
                )
            )
            db.add(
                RecognitionLog(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    track_id=track_id,
                    outcome="anonymous_fallback",
                    confidence_score=0.0,
                    threshold_used=0.0,
                    reason="Biometric consent declined; recorded anonymous count only.",
                )
            )
            return {
                "status": "processed",
                "classification": "anonymous",
                "processing_mode": "anonymous_counting",
                "visitor_contribution": 1 if direction == "entry" else 0,
            }

        # 3. Extract or validate face embedding, quality & liveness
        probe_vec: list[float] | None = None
        captured_face_bytes: bytes | None = None
        q_score = quality_score if quality_score is not None else 0.9
        liv_score = liveness_score if liveness_score is not None else 0.95
        liv_ok = liveness_passed
        det_model = detector_model
        used_model_name = probe_model_name
        reject_reason: str | None = None

        if face_image_b64:
            img_bytes = self.recognizer.decode_data_url_or_b64(face_image_b64)
            if img_bytes and len(img_bytes) >= 16:
                face_bytes, face_check = self.face_detector.extract_face_crop_bytes(img_bytes)
                q_score = face_check.quality_score
                liv_score = face_check.liveness_score
                liv_ok = face_check.liveness_passed
                det_model = face_check.detector_model
                if face_bytes is not None and face_check.is_usable:
                    captured_face_bytes = face_bytes
                    if not embedding_vector:
                        probe_vec, used_model_name = self.recognizer.embedding_with_meta_from_bytes(face_bytes)
                elif not embedding_vector:
                    reject_reason = face_check.issue_reason or "Invalid or spoofed face image"

        if embedding_vector:
            probe_vec = normalize_vector([float(v) for v in embedding_vector])
            if not used_model_name:
                used_model_name = "api-vector"

        if reject_reason is not None:
            decision = "rejected_spoof" if not liv_ok else "rejected_invalid_face"
            db.add(
                FaceMatchEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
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
            db.add(
                RecognitionLog(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    track_id=track_id,
                    outcome="unmatched_low_confidence",
                    confidence_score=q_score,
                    threshold_used=DEFAULT_VISITOR_THRESHOLD,
                    reason=reject_reason[:255],
                )
            )
            return {
                "status": "rejected",
                "classification": "unknown",
                "outcome": "unmatched_low_confidence",
                "decision": decision,
                "reason": reject_reason,
                "visitor_contribution": 0,
            }

        if probe_vec is None or q_score < LOW_CONFIDENCE_FLOOR:
            det = PersonDetectionEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                track_id=track_id,
                external_event_id=external_event_id,
                direction=direction,
                classification="unknown",
                person_profile_id=None,
                confidence_score=q_score,
                processing_mode="recognized",
                occurred_at=ts,
            )
            db.add(det)
            db.add(
                VisitorEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    external_event_id=external_event_id,
                    entries_count=1 if direction == "entry" else 0,
                    exits_count=1 if direction == "exit" else 0,
                    occupancy_estimate=occupancy_estimate,
                    is_demo=False,
                    occurred_at=ts,
                )
            )
            db.add(
                RecognitionLog(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    track_id=track_id,
                    outcome="unmatched_low_confidence",
                    confidence_score=q_score,
                    threshold_used=DEFAULT_VISITOR_THRESHOLD,
                    reason="Face occluded, poor lighting, or low quality — did not force match.",
                )
            )
            return {
                "status": "processed",
                "classification": "unknown",
                "outcome": "unmatched_low_confidence",
                "visitor_contribution": 1 if direction == "entry" else 0,
            }

        # 4. Staff Classification FIRST (never count recognized staff as visitors)
        staff, staff_score = self.staff_classifier.match_staff(
            db, account_id=device.account_id, probe_embedding=probe_vec, probe_model_name=used_model_name
        )
        if staff is not None:
            det = PersonDetectionEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                track_id=track_id,
                external_event_id=external_event_id,
                direction=direction,
                classification="staff",
                person_profile_id=staff.person_profile_id,
                confidence_score=staff_score,
                processing_mode="recognized",
                occurred_at=ts,
            )
            db.add(det)
            db.flush()
            db.add(
                StaffAttendanceEvent(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    staff_profile_id=staff.id,
                    camera_id=camera.id,
                    detection_event_id=det.id,
                    event_type=direction if direction in ("entry", "exit") else "entry",
                    confidence_score=staff_score,
                    occurred_at=ts,
                )
            )
            db.add(
                RecognitionLog(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    track_id=track_id,
                    outcome="matched_staff",
                    confidence_score=staff_score,
                    threshold_used=DEFAULT_STAFF_THRESHOLD,
                    reason=f"Matched staff {staff.staff_code}; excluded from visitor stats.",
                )
            )
            return {
                "status": "processed",
                "classification": "staff",
                "staff_code": staff.staff_code,
                "confidence": staff_score,
                "visitor_contribution": 0,
            }

        # 5. Unique Visitor Identification (First-time vs Returning vs Pending Verification)
        match_res = self.visitor_counter.evaluate_or_create_visitor(
            db,
            account_id=device.account_id,
            probe_embedding=probe_vec,
            direction=direction,
            probe_model_name=used_model_name,
            quality_score=q_score,
            now=ts,
            location_id=device.location_id,
        )

        if match_res.outcome == "pending_verification":
            from app.services.retention_service import store_pending_probe_photo

            probe_ref = None
            if captured_face_bytes:
                probe_ref = store_pending_probe_photo(
                    account_id=device.account_id,
                    image_bytes=captured_face_bytes,
                )
            match_ev = FaceMatchEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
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
                probe_embedding_encrypted=encrypt_json({"vector": probe_vec, "model_name": used_model_name}),
                reason=match_res.reason[:255],
            )
            db.add(match_ev)
            db.flush()
            db.add(
                RecognitionLog(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    track_id=track_id,
                    outcome="unmatched_low_confidence",
                    confidence_score=match_res.score,
                    threshold_used=match_res.threshold_used,
                    reason=match_res.reason[:255],
                )
            )
            return {
                "status": "processed",
                "classification": "unknown",
                "outcome": "pending_verification",
                "match_event_id": match_ev.id,
                "candidate_visitor_code": match_res.candidate_visitor.visitor_code if match_res.candidate_visitor else None,
                "confidence": match_res.score,
                "second_best_score": match_res.second_best_score,
                "reason": match_res.reason,
                "visitor_contribution": 0,
            }

        visitor = match_res.visitor
        outcome = match_res.outcome
        vis_score = match_res.score

        det = PersonDetectionEvent(
            account_id=device.account_id,
            location_id=device.location_id,
            camera_id=camera.id,
            track_id=track_id,
            external_event_id=external_event_id,
            direction=direction,
            classification="visitor",
            person_profile_id=visitor.person_profile_id,
            confidence_score=vis_score,
            processing_mode="recognized",
            occurred_at=ts,
        )
        db.add(det)
        db.flush()

        visit_row: VisitorVisit | None = None
        if direction == "entry":
            visit_row = VisitorVisit(
                account_id=device.account_id,
                location_id=device.location_id,
                visitor_profile_id=visitor.id,
                camera_id=camera.id,
                entry_event_id=det.id,
                visit_type="returning" if outcome == "matched_visitor" else "first_time",
                entered_at=ts,
            )
            db.add(visit_row)
            db.flush()
        elif direction == "exit":
            open_visit = (
                db.query(VisitorVisit)
                .filter(
                    VisitorVisit.visitor_profile_id == visitor.id,
                    VisitorVisit.exited_at.is_(None),
                )
                .order_by(VisitorVisit.entered_at.desc())
                .first()
            )
            if open_visit:
                open_visit.exit_event_id = det.id
                open_visit.exited_at = ts
                visit_row = open_visit

        if captured_face_bytes and visitor.consent_granted:
            from app.models import FaceEmbedding
            from app.services.retention_service import store_visitor_photo

            photo_row = store_visitor_photo(
                db,
                visitor=visitor,
                image_bytes=captured_face_bytes,
                captured_at=ts,
                consent_granted=True,
                visit_id=visit_row.id if visit_row else None,
                camera_id=camera.id,
                quality_score=q_score,
                liveness_score=liv_score,
                liveness_passed=liv_ok,
                detector_model=det_model,
            )
            db.query(FaceEmbedding).filter(
                FaceEmbedding.account_id == device.account_id,
                FaceEmbedding.person_profile_id == visitor.person_profile_id,
                FaceEmbedding.encrypted_image_ref.is_(None),
            ).update({"encrypted_image_ref": photo_row.photo_storage_ref})

        db.add(
            FaceMatchEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                device_id=device.id,
                track_id=track_id,
                external_event_id=external_event_id,
                matched_visitor_id=visitor.id,
                visit_id=visit_row.id if visit_row else None,
                decision="matched_existing" if outcome == "matched_visitor" else "new_visitor",
                verification_status="verified",
                confidence_score=vis_score,
                second_best_score=match_res.second_best_score,
                threshold_used=match_res.threshold_used,
                liveness_score=liv_score,
                quality_score=q_score,
                reason=match_res.reason[:255],
            )
        )

        db.add(
            VisitorEvent(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                external_event_id=external_event_id,
                entries_count=1 if direction == "entry" else 0,
                exits_count=1 if direction == "exit" else 0,
                occupancy_estimate=occupancy_estimate,
                is_demo=False,
                occurred_at=ts,
            )
        )
        db.add(
            RecognitionLog(
                account_id=device.account_id,
                location_id=device.location_id,
                camera_id=camera.id,
                track_id=track_id,
                outcome=outcome,
                confidence_score=vis_score,
                threshold_used=match_res.threshold_used,
                reason=f"Pseudonymous visitor {visitor.visitor_code} ({outcome}).",
            )
        )
        return {
            "status": "processed",
            "classification": "visitor",
            "visitor_code": visitor.visitor_code,
            "outcome": outcome,
            "is_returning": visitor.is_returning,
            "visit_count": visitor.visit_count,
            "confidence": vis_score,
            "photo_status": visitor.photo_status,
            "photo_expires_at": visitor.photo_expires_at.isoformat() if visitor.photo_expires_at else None,
            "visitor_contribution": 1 if direction == "entry" else 0,
        }
