"""
Live OpenCV + YuNet + SFace + YOLO Pipeline tying together the 7 strictly separated components:
1. PersonDetector
2. FaceDetector (YuNet ONNX + quality + passive anti-spoofing)
3. FaceRecognizer (SFace ONNX + conservative margin matching)
4. PersonTracker
5. StaffClassifier
6. VisitorCounter
7. EntryExitEventManager
"""

import base64
from datetime import datetime, timezone
import uuid
from sqlalchemy.orm import Session
from app.integrations.vision.event_manager import EntryExitEventManager
from app.integrations.vision.face_detector import FaceDetector
from app.integrations.vision.face_recognizer import FaceRecognizer
from app.integrations.vision.person_detector import PersonDetector
from app.integrations.vision.person_tracker import PersonTracker
from app.models.devices import Camera, Device


class VisionPipeline:
    """Processes camera frames using separate detection, recognition, tracking, and counting modules."""

    def __init__(self, model_path: str = "yolov8n.pt") -> None:
        self.person_detector = PersonDetector(model_path=model_path)
        self.face_detector = FaceDetector()
        self.face_recognizer = FaceRecognizer()
        self.person_tracker = PersonTracker()
        self.event_manager = EntryExitEventManager()

    def process_frame_bgr(
        self,
        db: Session,
        *,
        device: Device,
        camera: Camera,
        frame,
        direction: str = "entry",
        consent_biometric: bool = True,
        occurred_at: datetime | None = None,
    ) -> list[dict]:
        """
        Process a BGR camera frame supporting multiple faces simultaneously.
        Each detected human face is validated, checked for liveness, embedded with SFace,
        and matched/enrolled separately without merging distinct individuals.
        """
        height, width = frame.shape[:2]
        face_detections = self.face_detector.extract_all_face_crops_from_bgr(frame)
        results: list[dict] = []
        ts = occurred_at or datetime.now(timezone.utc)

        if not face_detections:
            return []

        for idx, (face_bytes, face_det) in enumerate(face_detections):
            track_id = f"FACE-{camera.id}-{idx}-{uuid.uuid4().hex[:6]}"
            ext_id = f"{device.device_code}-{uuid.uuid4().hex[:12]}"

            if face_bytes is None or not face_det.is_usable:
                # Reject blurry, tiny, occluded, or spoofed face without creating any visitor ID
                import cv2  # type: ignore

                x1, y1, x2, y2 = face_det.bbox
                raw_crop = frame[max(0, y1) : min(height, y2), max(0, x1) : min(width, x2)]
                raw_b64 = None
                if raw_crop.size > 0:
                    ok_r, buf_r = cv2.imencode(".jpg", raw_crop)
                    if ok_r:
                        raw_b64 = base64.b64encode(buf_r.tobytes()).decode("ascii")
                outcome = self.event_manager.process_detection(
                    db,
                    device=device,
                    camera=camera,
                    external_event_id=ext_id,
                    track_id=track_id,
                    direction=direction,
                    consent_biometric=consent_biometric,
                    face_image_b64=raw_b64,
                    quality_score=face_det.quality_score,
                    liveness_score=face_det.liveness_score,
                    liveness_passed=face_det.liveness_passed,
                    detector_model=face_det.detector_model,
                    occupancy_estimate=len(face_detections),
                    occurred_at=ts,
                )
                results.append(outcome)
                continue

            embedding: list[float] | None = None
            model_name: str | None = None
            if consent_biometric:
                embedding, model_name = self.face_recognizer.embedding_with_meta_from_bgr(
                    frame, yunet_row=face_det.yunet_row
                )

            face_b64 = base64.b64encode(face_bytes).decode("ascii")
            outcome = self.event_manager.process_detection(
                db,
                device=device,
                camera=camera,
                external_event_id=ext_id,
                track_id=track_id,
                direction=direction,
                consent_biometric=consent_biometric,
                face_image_b64=face_b64,
                embedding_vector=embedding,
                probe_model_name=model_name,
                quality_score=face_det.quality_score,
                liveness_score=face_det.liveness_score,
                liveness_passed=face_det.liveness_passed,
                detector_model=face_det.detector_model,
                occupancy_estimate=len(face_detections),
                occurred_at=ts,
            )
            results.append(outcome)

        db.commit()
        return results

    def process_rtsp_frame(
        self,
        db: Session,
        *,
        device: Device,
        camera: Camera,
        rtsp_url: str,
        consent_biometric: bool = True,
    ) -> list[dict]:
        """Read one frame from an RTSP camera stream and process all detected faces separately."""
        import cv2  # type: ignore

        cap = cv2.VideoCapture(rtsp_url)
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            raise RuntimeError("Unable to read video frame from RTSP source.")

        return self.process_frame_bgr(
            db,
            device=device,
            camera=camera,
            frame=frame,
            direction="entry",
            consent_biometric=consent_biometric,
        )
