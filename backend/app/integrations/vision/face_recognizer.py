"""Component 3: Face Recognition (OpenCV SFace ONNX) & Conservative Threshold/Margin Matching."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import threading

_MODELS_DIR = Path(__file__).resolve().parent / "models"
SFACE_MODEL_PATH = _MODELS_DIR / "face_recognition_sface_2021dec.onnx"

DEFAULT_STAFF_THRESHOLD = 0.72
DEFAULT_VISITOR_THRESHOLD = 0.68
LOW_CONFIDENCE_FLOOR = 0.45

# Calibrated conservative thresholds for OpenCV SFace (official Zoo threshold is 0.363)
SFACE_MODEL_NAME = "opencv-sface-2021dec"
SFACE_STAFF_THRESHOLD = 0.46
SFACE_VISITOR_MATCH_THRESHOLD = 0.42
SFACE_UNCERTAIN_FLOOR = 0.30
SFACE_AMBIGUITY_MARGIN = 0.05

# Conservative thresholds for fallback / API vector models
FALLBACK_UNCERTAIN_FLOOR = 0.55
FALLBACK_AMBIGUITY_MARGIN = 0.04


@dataclass
class MatchEvaluation:
    decision: str  # matched_existing | pending_verification | no_match
    matched_person_id: int | None
    candidate_person_id: int | None
    best_score: float
    second_best_score: float
    threshold_used: float
    reason: str


def normalize_vector(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


class FaceRecognizer:
    """
    Generates normalized 128-d face embeddings using OpenCV SFace ONNX (with aligned 5-point
    YuNet landmarks when available) and evaluates candidates conservatively with ambiguity margin checks.
    """

    model_name = SFACE_MODEL_NAME if SFACE_MODEL_PATH.exists() else "billguard-face-embedder-v2"

    def __init__(self) -> None:
        self._sface = None
        self._sface_checked = False
        self._lock = threading.Lock()
        self.last_model_name: str = self.model_name

    def _get_sface(self):
        import cv2  # type: ignore

        if not hasattr(cv2, "FaceRecognizerSF") or not SFACE_MODEL_PATH.exists():
            return None
        with self._lock:
            if not self._sface_checked:
                self._sface_checked = True
                try:
                    self._sface = cv2.FaceRecognizerSF.create(str(SFACE_MODEL_PATH), "")
                except Exception:
                    self._sface = None
            return self._sface

    def decode_data_url_or_b64(self, value: str) -> bytes:
        raw = value.split(",", 1)[1] if "," in value else value
        try:
            return base64.b64decode(raw, validate=False)
        except Exception:
            return value.encode("utf-8")

    def thresholds_for_model(self, model_name: str | None) -> tuple[float, float, float]:
        """Return (match_threshold, uncertain_floor, ambiguity_margin) calibrated for the embedding model."""
        if model_name == SFACE_MODEL_NAME:
            return SFACE_VISITOR_MATCH_THRESHOLD, SFACE_UNCERTAIN_FLOOR, SFACE_AMBIGUITY_MARGIN
        return DEFAULT_VISITOR_THRESHOLD, FALLBACK_UNCERTAIN_FLOOR, FALLBACK_AMBIGUITY_MARGIN

    def staff_threshold_for_model(self, model_name: str | None) -> float:
        if model_name == SFACE_MODEL_NAME:
            return SFACE_STAFF_THRESHOLD
        return DEFAULT_STAFF_THRESHOLD

    def _extract_fallback_descriptor(self, img) -> list[float]:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
        gray_eq = clahe.apply(gray)

        patch = cv2.resize(gray_eq, (8, 8), interpolation=cv2.INTER_AREA).astype("float32").flatten()
        mean = float(patch.mean())
        std = float(patch.std()) or 1.0
        struct_vec = normalize_vector([float((v - mean) / std) for v in patch.tolist()])

        g32 = cv2.resize(gray_eq, (32, 32), interpolation=cv2.INTER_AREA).astype("float32")
        gx = cv2.Sobel(g32, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(g32, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        ang = (np.arctan2(gy, gx) + np.pi) * (8.0 / (2.0 * np.pi))
        ang_bins = np.clip(ang.astype("int32"), 0, 7)

        hog_raw: list[float] = []
        for cy in (0, 16):
            for cx in (0, 16):
                cell_mag = mag[cy : cy + 16, cx : cx + 16]
                cell_bin = ang_bins[cy : cy + 16, cx : cx + 16]
                hog_raw.extend([float(cell_mag[cell_bin == b].sum()) for b in range(8)])
        hog_vec = normalize_vector(hog_raw)

        hsv = cv2.cvtColor(cv2.resize(img, (32, 32), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
        hsv_raw: list[float] = []
        for half in (hsv[:16, :, :], hsv[16:, :, :]):
            h_hist = cv2.calcHist([half], [0, 1], None, [4, 4], [0, 180, 0, 256]).flatten()
            hsv_raw.extend(float(v) for v in h_hist.tolist())
        hsv_vec = normalize_vector(hsv_raw)

        combined = (
            [v * 0.55 for v in struct_vec]
            + [v * 0.30 for v in hog_vec]
            + [v * 0.15 for v in hsv_vec]
        )
        return normalize_vector(combined)

    def embedding_with_meta_from_bgr(
        self,
        img,
        *,
        yunet_row: list[float] | None = None,
    ) -> tuple[list[float], str]:
        """
        Compute a 128-d face embedding from a BGR image.
        Uses OpenCV SFace ONNX aligned with YuNet 5-point landmarks when available;
        falls back to the local 128-d descriptor when landmarks/SFace are absent.
        """
        import numpy as np  # type: ignore

        sface = self._get_sface()
        row = yunet_row
        if sface is not None and row is None:
            from app.integrations.vision.face_detector import FaceDetector

            faces = FaceDetector().detect_faces_bgr(img)
            if faces and faces[0].yunet_row is not None:
                row = faces[0].yunet_row

        if sface is not None and row is not None and len(row) >= 15:
            aligned = sface.alignCrop(img, np.array(row, dtype=np.float32))
            feat = sface.feature(aligned)
            vec = normalize_vector([float(v) for v in feat.flatten().tolist()])
            self.last_model_name = SFACE_MODEL_NAME
            return vec, SFACE_MODEL_NAME

        vec = self._extract_fallback_descriptor(img)
        self.last_model_name = "billguard-face-embedder-v2"
        return vec, "billguard-face-embedder-v2"

    def embedding_with_meta_from_bytes(self, image_bytes: bytes) -> tuple[list[float], str]:
        """Compute embedding + actual model name used from raw image bytes."""
        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore

            arr = np.frombuffer(image_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is not None and img.size > 0:
                return self.embedding_with_meta_from_bgr(img)
        except ImportError:
            pass

        digest = hashlib.sha512(image_bytes).digest()
        raw_vec = [(b - 127.5) / 127.5 for b in digest]
        self.last_model_name = "billguard-sha512-fallback"
        return normalize_vector(raw_vec), "billguard-sha512-fallback"

    def embedding_from_image_bytes(self, image_bytes: bytes) -> list[float]:
        vec, _ = self.embedding_with_meta_from_bytes(image_bytes)
        return vec

    def evaluate_candidates(
        self,
        probe_embedding: list[float],
        candidates: list[tuple[int, list[float]]],
        *,
        match_threshold: float,
        uncertain_floor: float,
        ambiguity_margin: float,
    ) -> MatchEvaluation:
        """
        Compare probe against stored embeddings grouped by person_id.
        - Enforces conservative threshold AND separation margin between top-1 and top-2 persons.
        - Returns 'pending_verification' instead of falsely merging or duplicating uncertain matches.
        """
        if not candidates:
            return MatchEvaluation(
                decision="no_match",
                matched_person_id=None,
                candidate_person_id=None,
                best_score=0.0,
                second_best_score=0.0,
                threshold_used=match_threshold,
                reason="No existing consented embeddings to compare against.",
            )

        best_per_person: dict[int, float] = {}
        for person_id, stored_vec in candidates:
            score = cosine_similarity(probe_embedding, stored_vec)
            prev = best_per_person.get(person_id)
            if prev is None or score > prev:
                best_per_person[person_id] = score

        ranked = sorted(best_per_person.items(), key=lambda item: item[1], reverse=True)
        best_person_id, best_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0
        best_r = round(best_score, 4)
        second_r = round(second_score, 4)

        if best_score < uncertain_floor:
            return MatchEvaluation(
                decision="no_match",
                matched_person_id=None,
                candidate_person_id=None,
                best_score=best_r,
                second_best_score=second_r,
                threshold_used=match_threshold,
                reason=f"Top similarity {best_r:.3f} below uncertain floor {uncertain_floor:.2f}; distinct visitor.",
            )

        if best_score < match_threshold:
            return MatchEvaluation(
                decision="pending_verification",
                matched_person_id=None,
                candidate_person_id=best_person_id,
                best_score=best_r,
                second_best_score=second_r,
                threshold_used=match_threshold,
                reason=(
                    f"Uncertain similarity {best_r:.3f} in review band "
                    f"[{uncertain_floor:.2f}, {match_threshold:.2f}); queued for admin verification."
                ),
            )

        if len(ranked) > 1 and (best_score - second_score) < ambiguity_margin:
            return MatchEvaluation(
                decision="pending_verification",
                matched_person_id=None,
                candidate_person_id=best_person_id,
                best_score=best_r,
                second_best_score=second_r,
                threshold_used=match_threshold,
                reason=(
                    f"Ambiguous match between similar-looking visitors "
                    f"(top1={best_r:.3f}, top2={second_r:.3f}, gap < {ambiguity_margin:.2f})."
                ),
            )

        return MatchEvaluation(
            decision="matched_existing",
            matched_person_id=best_person_id,
            candidate_person_id=best_person_id,
            best_score=best_r,
            second_best_score=second_r,
            threshold_used=match_threshold,
            reason=f"Confident match (score={best_r:.3f} >= {match_threshold:.2f}).",
        )

    def best_match(
        self,
        probe_embedding: list[float],
        candidates: list[tuple[int, list[float]]],
        threshold: float,
    ) -> tuple[int | None, float]:
        best_id: int | None = None
        best_score = 0.0
        for person_id, stored_vec in candidates:
            score = cosine_similarity(probe_embedding, stored_vec)
            if score > best_score:
                best_score = score
                best_id = person_id

        if best_score < threshold:
            return None, round(best_score, 4)
        return best_id, round(best_score, 4)
