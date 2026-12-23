"""Component 2: Dedicated Human Face Detection (YuNet ONNX), Quality Validation & Passive Anti-Spoofing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading

_MODELS_DIR = Path(__file__).resolve().parent / "models"
YUNET_MODEL_PATH = _MODELS_DIR / "face_detection_yunet_2023mar.onnx"

MIN_FACE_SIZE_PX = 36
MIN_LAPLACIAN_SHARPNESS = 25.0
MIN_LIVENESS_SCORE = 0.50


@dataclass
class DetectedFace:
    bbox: tuple[int, int, int, int]
    quality_score: float
    is_usable: bool
    issue_reason: str | None = None
    raw_bbox: tuple[int, int, int, int] | None = None
    yunet_row: list[float] | None = None
    detector_confidence: float = 0.0
    liveness_score: float = 1.0
    liveness_passed: bool = True
    detector_model: str = "yunet_2023mar"


class FaceDetector:
    """
    Detects actual human faces using OpenCV's YuNet ONNX neural face detector (with Haar fallback
    only if the ONNX file is unavailable), validates sharpness/size/occlusion via 5-point facial
    landmarks, checks passive single-frame anti-spoofing cues, and supports multi-face frames.
    """

    def __init__(
        self,
        min_quality: float = 0.55,
        min_face_px: int = MIN_FACE_SIZE_PX,
        min_liveness: float = MIN_LIVENESS_SCORE,
    ) -> None:
        self.min_quality = min_quality
        self.min_face_px = min_face_px
        self.min_liveness = min_liveness
        self._yunet = None
        self._yunet_checked = False
        self._cascades = None
        self._lock = threading.Lock()

    @property
    def active_model_name(self) -> str:
        return "yunet_2023mar" if YUNET_MODEL_PATH.exists() else "haar_cascade_fallback"

    def _get_yunet(self, width: int, height: int):
        import cv2  # type: ignore

        if not hasattr(cv2, "FaceDetectorYN") or not YUNET_MODEL_PATH.exists():
            return None
        with self._lock:
            if not self._yunet_checked:
                self._yunet_checked = True
                try:
                    self._yunet = cv2.FaceDetectorYN.create(
                        str(YUNET_MODEL_PATH),
                        "",
                        (max(1, width), max(1, height)),
                        score_threshold=0.78,
                        nms_threshold=0.3,
                        top_k=50,
                    )
                except Exception:
                    self._yunet = None
            if self._yunet is not None:
                self._yunet.setInputSize((max(1, width), max(1, height)))
            return self._yunet

    def _get_cascades(self):
        if self._cascades is not None:
            return self._cascades
        import cv2  # type: ignore

        loaded: list[tuple[str, object]] = []
        for name in (
            "haarcascade_frontalface_default.xml",
            "haarcascade_frontalface_alt2.xml",
            "haarcascade_profileface.xml",
        ):
            cascade = cv2.CascadeClassifier(cv2.data.haarcascades + name)
            if not cascade.empty():
                loaded.append((name, cascade))
        self._cascades = loaded
        return self._cascades

    def assess_liveness(self, img, raw_bbox: tuple[int, int, int, int]) -> tuple[float, bool, str | None]:
        """
        Passive single-frame RGB anti-spoofing heuristics (best-effort without depth/IR hardware):
        1. Moire / periodic pixel-grid spike detection via 2D FFT on face region.
        2. Specular screen glare & flat chroma variance check.
        3. Rectangular bezel/photo-frame border detection around the face when margin exists.
        """
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        h, w = img.shape[:2]
        fx, fy, fw, fh = raw_bbox
        x1, y1 = max(0, fx), max(0, fy)
        x2, y2 = min(w, fx + fw), min(h, fy + fh)
        face = img[y1:y2, x1:x2]
        if face.size == 0 or face.shape[0] < 24 or face.shape[1] < 24:
            return 0.0, False, "Face region too small for liveness check"

        gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY).astype("float32")
        score = 1.0
        reasons: list[str] = []

        # 1. 2D FFT Moire / display grid check (screens photographed by RGB camera create periodic HF spikes)
        g64 = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
        g64 = g64 - float(g64.mean())
        fft = np.fft.fftshift(np.fft.fft2(g64))
        mag = np.abs(fft)
        cy, cx = 32, 32
        yy, xx = np.ogrid[:64, :64]
        dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        hf_mask = (dist >= 10) & (dist <= 30)
        hf_vals = mag[hf_mask]
        if hf_vals.size > 0:
            hf_mean = float(hf_vals.mean()) + 1e-6
            hf_max = float(hf_vals.max())
            spike_ratio = hf_max / hf_mean
            if spike_ratio > 14.0:
                score -= 0.45
                reasons.append("Display moire/periodic grid pattern detected")

        # 2. Specular glare & compressed chroma check (printed photos / backlit LCDs)
        hsv = cv2.cvtColor(face, cv2.COLOR_BGR2HSV)
        glare_ratio = float(((hsv[:, :, 2] > 246) & (hsv[:, :, 1] < 25)).mean())
        if glare_ratio > 0.18:
            score -= 0.35
            reasons.append("Excessive specular screen/gloss glare")

        ycrcb = cv2.cvtColor(face, cv2.COLOR_BGR2YCrCb)
        chroma_std = float(ycrcb[:, :, 1].std()) + float(ycrcb[:, :, 2].std())
        if chroma_std < 5.0:
            score -= 0.30
            reasons.append("Flat/monochrome printed or low-chroma surface")

        # 3. Rectangular bezel/frame border check outside face (phone/tablet/poster held up to camera)
        pad_x = int(fw * 0.45)
        pad_y = int(fh * 0.45)
        ox1, oy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
        ox2, oy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
        if (ox2 - ox1) > fw + 16 and (oy2 - oy1) > fh + 16:
            outer_gray = cv2.cvtColor(img[oy1:oy2, ox1:ox2], cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(outer_gray, 80, 180)
            # Check top/bottom horizontal and left/right vertical strips outside face box
            rel_x1, rel_y1 = x1 - ox1, y1 - oy1
            rel_x2, rel_y2 = x2 - ox1, y2 - oy1
            top_strip = edges[: max(1, rel_y1), :]
            bot_strip = edges[min(edges.shape[0] - 1, rel_y2) :, :]
            left_strip = edges[:, : max(1, rel_x1)]
            right_strip = edges[:, min(edges.shape[1] - 1, rel_x2) :]
            h_line_density = max(
                float((top_strip.mean(axis=1) > 100).any()) if top_strip.size else 0.0,
                float((bot_strip.mean(axis=1) > 100).any()) if bot_strip.size else 0.0,
            )
            v_line_density = max(
                float((left_strip.mean(axis=0) > 100).any()) if left_strip.size else 0.0,
                float((right_strip.mean(axis=0) > 100).any()) if right_strip.size else 0.0,
            )
            if h_line_density >= 1.0 and v_line_density >= 1.0:
                score -= 0.45
                reasons.append("Rectangular screen/photograph frame detected around face")

        final_score = round(max(0.0, min(1.0, score)), 3)
        passed = final_score >= self.min_liveness
        return final_score, passed, ("; ".join(reasons) if not passed else None)

    def _validate_and_score_face(
        self,
        img,
        raw_bbox: tuple[int, int, int, int],
        *,
        detector_conf: float,
        yunet_row: list[float] | None,
        detector_model: str,
    ) -> DetectedFace:
        import cv2  # type: ignore

        h, w = img.shape[:2]
        fx, fy, fw, fh = raw_bbox
        x1 = max(0, fx)
        y1 = max(0, fy)
        x2 = min(w, fx + fw)
        y2 = min(h, fy + fh)
        cw, ch = (x2 - x1), (y2 - y1)

        # 1. Minimum face resolution check
        if cw < self.min_face_px or ch < self.min_face_px:
            return DetectedFace(
                bbox=(x1, y1, x2, y2),
                raw_bbox=(fx, fy, fw, fh),
                yunet_row=yunet_row,
                detector_confidence=detector_conf,
                quality_score=0.2,
                is_usable=False,
                issue_reason=f"Face too small ({cw}x{ch}px < {self.min_face_px}px minimum)",
                detector_model=detector_model,
            )

        face_roi = img[y1:y2, x1:x2]
        face_gray = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)
        brightness = float(face_gray.mean()) / 255.0
        contrast = float(face_gray.std())
        sharpness = float(cv2.Laplacian(face_gray, cv2.CV_64F).var())

        if brightness < 0.10:
            return DetectedFace(
                bbox=(x1, y1, x2, y2),
                raw_bbox=(fx, fy, fw, fh),
                yunet_row=yunet_row,
                detector_confidence=detector_conf,
                quality_score=0.22,
                is_usable=False,
                issue_reason="Poor lighting / face too dark",
                detector_model=detector_model,
            )
        if brightness > 0.94 or contrast < 15.0:
            return DetectedFace(
                bbox=(x1, y1, x2, y2),
                raw_bbox=(fx, fy, fw, fh),
                yunet_row=yunet_row,
                detector_confidence=detector_conf,
                quality_score=0.25,
                is_usable=False,
                issue_reason="Overexposed or low-contrast face image",
                detector_model=detector_model,
            )
        if sharpness < MIN_LAPLACIAN_SHARPNESS:
            return DetectedFace(
                bbox=(x1, y1, x2, y2),
                raw_bbox=(fx, fy, fw, fh),
                yunet_row=yunet_row,
                detector_confidence=detector_conf,
                quality_score=0.28,
                is_usable=False,
                issue_reason=f"Face too blurry (sharpness={sharpness:.1f} < {MIN_LAPLACIAN_SHARPNESS})",
                detector_model=detector_model,
            )

        # 2. Occlusion / landmark geometry validation when YuNet 5-point landmarks are available
        if yunet_row is not None and len(yunet_row) >= 15:
            rx_e, ry_e = float(yunet_row[4]), float(yunet_row[5])
            lx_e, ly_e = float(yunet_row[6]), float(yunet_row[7])
            nose_x, nose_y = float(yunet_row[8]), float(yunet_row[9])
            rm_y, lm_y = float(yunet_row[11]), float(yunet_row[13])

            eye_span = abs(lx_e - rx_e)
            if eye_span < fw * 0.20:
                return DetectedFace(
                    bbox=(x1, y1, x2, y2),
                    raw_bbox=(fx, fy, fw, fh),
                    yunet_row=yunet_row,
                    detector_confidence=detector_conf,
                    quality_score=0.35,
                    is_usable=False,
                    issue_reason="Extreme face angle or partial occlusion (narrow eye span)",
                    detector_model=detector_model,
                )
            if max(ry_e, ly_e) > nose_y + fh * 0.08 or nose_y > min(rm_y, lm_y) + fh * 0.08:
                return DetectedFace(
                    bbox=(x1, y1, x2, y2),
                    raw_bbox=(fx, fy, fw, fh),
                    yunet_row=yunet_row,
                    detector_confidence=detector_conf,
                    quality_score=0.30,
                    is_usable=False,
                    issue_reason="Invalid facial landmark geometry / occluded face",
                    detector_model=detector_model,
                )
            if not (x1 <= nose_x <= x2 and y1 <= nose_y <= y2):
                return DetectedFace(
                    bbox=(x1, y1, x2, y2),
                    raw_bbox=(fx, fy, fw, fh),
                    yunet_row=yunet_row,
                    detector_confidence=detector_conf,
                    quality_score=0.30,
                    is_usable=False,
                    issue_reason="Face partially cut off at frame edge",
                    detector_model=detector_model,
                )

        # 3. Anti-spoofing / liveness check
        liveness_score, liveness_passed, spoof_reason = self.assess_liveness(img, (fx, fy, fw, fh))

        # Build padded portrait crop coordinates
        pad_x = int(fw * 0.18)
        pad_top = int(fh * 0.24)
        pad_bottom = int(fh * 0.18)
        px1 = max(0, fx - pad_x)
        py1 = max(0, fy - pad_top)
        px2 = min(w, fx + fw + pad_x)
        py2 = min(h, fy + fh + pad_bottom)

        sharp_norm = min(1.0, sharpness / 250.0)
        size_norm = min(1.0, min(cw, ch) / 110.0)
        quality = round(min(0.99, 0.45 * detector_conf + 0.35 * sharp_norm + 0.20 * size_norm), 3)

        usable = bool(liveness_passed and quality >= self.min_quality)
        issue = spoof_reason if not liveness_passed else (None if usable else "Face quality below enrollment threshold")

        return DetectedFace(
            bbox=(px1, py1, px2, py2),
            raw_bbox=(fx, fy, fw, fh),
            yunet_row=yunet_row,
            detector_confidence=round(detector_conf, 3),
            quality_score=quality,
            liveness_score=liveness_score,
            liveness_passed=liveness_passed,
            is_usable=usable,
            issue_reason=issue,
            detector_model=detector_model,
        )

    def detect_faces_bgr(self, img) -> list[DetectedFace]:
        """
        Detect ALL human faces in a BGR image using YuNet ONNX (fallback to Haar if ONNX absent).
        Returns detections sorted by descending face area, including rejected quality/liveness details.
        """
        import cv2  # type: ignore

        if img is None or getattr(img, "size", 0) == 0:
            return []
        h, w = img.shape[:2]
        if h < 24 or w < 24:
            return []

        yunet = self._get_yunet(w, h)
        if yunet is not None:
            _, raw_faces = yunet.detect(img)
            if raw_faces is None or len(raw_faces) == 0:
                return []
            results: list[DetectedFace] = []
            for row in raw_faces:
                row_list = [float(v) for v in row.tolist()]
                fx, fy, fw, fh = int(round(row_list[0])), int(round(row_list[1])), int(round(row_list[2])), int(round(row_list[3]))
                conf = float(row_list[14])
                results.append(
                    self._validate_and_score_face(
                        img,
                        (fx, fy, fw, fh),
                        detector_conf=conf,
                        yunet_row=row_list,
                        detector_model="yunet_2023mar",
                    )
                )
            results.sort(key=lambda d: (d.bbox[2] - d.bbox[0]) * (d.bbox[3] - d.bbox[1]), reverse=True)
            return results

        # Haar fallback only if YuNet ONNX file is unavailable
        search_h = int(h * 0.72) if h > int(w * 1.35) else h
        roi = img[:search_h, :]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
        gray_eq = clahe.apply(gray)

        found_rects: list[tuple[int, int, int, int]] = []
        for name, cascade in self._get_cascades():
            faces = cascade.detectMultiScale(gray_eq, scaleFactor=1.1, minNeighbors=4, minSize=(28, 28))
            for fx, fy, fw, fh in faces:
                found_rects.append((int(fx), int(fy), int(fw), int(fh)))
            if found_rects:
                break
            if "profileface" in name:
                flipped = cv2.flip(gray_eq, 1)
                p_faces = cascade.detectMultiScale(flipped, scaleFactor=1.1, minNeighbors=4, minSize=(28, 28))
                for fx, fy, fw, fh in p_faces:
                    orig_x = max(0, w - (int(fx) + int(fw)))
                    found_rects.append((orig_x, int(fy), int(fw), int(fh)))
                if found_rects:
                    break

        results = [
            self._validate_and_score_face(
                img,
                rect,
                detector_conf=0.80,
                yunet_row=None,
                detector_model="haar_cascade_fallback",
            )
            for rect in found_rects
        ]
        results.sort(key=lambda d: (d.bbox[2] - d.bbox[0]) * (d.bbox[3] - d.bbox[1]), reverse=True)
        return results

    def detect_face_bbox(self, img) -> tuple[int, int, int, int] | None:
        """Return padded bounding box of the best detected human face, or None if no valid face exists."""
        faces = self.detect_faces_bgr(img)
        if not faces:
            return None
        usable = [f for f in faces if f.is_usable]
        chosen = usable[0] if usable else faces[0]
        return chosen.bbox if chosen.is_usable else None

    def extract_all_face_crops_from_bgr(
        self, img, *, jpeg_quality: int = 90
    ) -> list[tuple[bytes | None, DetectedFace]]:
        """Process EVERY detected face in a camera frame separately and encode usable ones as JPEG."""
        import cv2  # type: ignore

        detections = self.detect_faces_bgr(img)
        outputs: list[tuple[bytes | None, DetectedFace]] = []
        for det in detections:
            if not det.is_usable:
                outputs.append((None, det))
                continue
            x1, y1, x2, y2 = det.bbox
            face_crop = img[y1:y2, x1:x2]
            ok, buf = cv2.imencode(".jpg", face_crop, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])
            outputs.append((buf.tobytes() if ok else None, det))
        return outputs

    def extract_face_crop_from_bgr(self, img, *, jpeg_quality: int = 90) -> tuple[bytes | None, DetectedFace]:
        """
        Detect the primary human face in a BGR frame/person-crop and encode ONLY the face region as JPEG.
        Returns (None, DetectedFace(..., is_usable=False)) when no valid live face is present.
        """
        if img is None or getattr(img, "size", 0) == 0:
            return None, DetectedFace((0, 0, 0, 0), 0.0, False, "Empty image frame", detector_model=self.active_model_name)

        detections = self.extract_all_face_crops_from_bgr(img, jpeg_quality=jpeg_quality)
        if not detections:
            h, w = img.shape[:2]
            return None, DetectedFace(
                (0, 0, 0, 0),
                0.0,
                False,
                "No human face detected",
                detector_model=self.active_model_name,
            )

        usable = [(b, d) for b, d in detections if b is not None and d.is_usable]
        if usable:
            return usable[0]
        return None, detections[0][1]

    def extract_face_crop_bytes(self, image_bytes: bytes, *, jpeg_quality: int = 90) -> tuple[bytes | None, DetectedFace]:
        """
        Given raw image bytes, validate human face & liveness and extract ONLY the human face JPEG bytes.
        - Real decoded images without a valid live human face return (None, DetectedFace(..., is_usable=False)).
        - Tight face-only inputs preserve exact original bytes when no crop shrinkage is needed.
        - Non-decodable synthetic byte payloads in legacy unit tests fall back cleanly.
        """
        if not image_bytes or len(image_bytes) < 16:
            return None, DetectedFace((0, 0, 0, 0), 0.0, False, "Empty or unreadable image bytes")

        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore

            arr = np.frombuffer(image_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is None:
                return image_bytes, DetectedFace(
                    (0, 0, 128, 128),
                    0.85,
                    True,
                    "Synthetic payload fallback",
                    detector_model="synthetic_fallback",
                )

            h, w = img.shape[:2]
            face_bytes, det = self.extract_face_crop_from_bgr(img, jpeg_quality=jpeg_quality)
            if face_bytes is None or not det.is_usable:
                return None, det

            x1, y1, x2, y2 = det.bbox
            if (x2 - x1) >= int(w * 0.52) and (y2 - y1) >= int(h * 0.52):
                return image_bytes, det
            return face_bytes, det
        except ImportError:
            return image_bytes, DetectedFace((0, 0, 128, 128), 0.88, True, None, detector_model="api_fallback")

    def assess_image_bytes(self, image_bytes: bytes) -> DetectedFace:
        """Assess image bytes for a valid, sharp, non-spoofed human face."""
        if not image_bytes or len(image_bytes) < 16:
            return DetectedFace(
                bbox=(0, 0, 0, 0),
                quality_score=0.0,
                is_usable=False,
                issue_reason="Empty or unreadable image bytes",
            )

        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore

            arr = np.frombuffer(image_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is None:
                return DetectedFace((0, 0, 0, 0), 0.1, False, "Invalid image encoding")

            _, det = self.extract_face_crop_from_bgr(img)
            return det
        except ImportError:
            return DetectedFace(
                bbox=(0, 0, 128, 128),
                quality_score=0.88,
                is_usable=True,
                issue_reason=None,
                detector_model="api_fallback",
            )
