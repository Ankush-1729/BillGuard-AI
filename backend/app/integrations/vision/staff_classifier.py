"""Component 5: Staff Classification (always excludes recognized staff from visitor stats)."""

from sqlalchemy.orm import Session
from app.integrations.vision.face_recognizer import DEFAULT_STAFF_THRESHOLD, SFACE_MODEL_NAME, FaceRecognizer
from app.models.recognition import FaceEmbedding, StaffProfile
from app.security.encryption import decrypt_json


class StaffClassifier:
    def __init__(self, recognizer: FaceRecognizer | None = None) -> None:
        self.recognizer = recognizer or FaceRecognizer()

    def match_staff(
        self,
        db: Session,
        *,
        account_id: int,
        probe_embedding: list[float],
        probe_model_name: str | None = None,
        threshold: float | None = None,
    ) -> tuple[StaffProfile | None, float]:
        active_staff = (
            db.query(StaffProfile)
            .filter(
                StaffProfile.account_id == account_id,
                StaffProfile.is_active.is_(True),
                StaffProfile.consent_granted.is_(True),
            )
            .all()
        )
        if not active_staff:
            return None, 0.0

        model_name = probe_model_name or self.recognizer.last_model_name
        used_thresh = threshold if threshold is not None else self.recognizer.staff_threshold_for_model(model_name)

        staff_by_person = {s.person_profile_id: s for s in active_staff}
        embeddings = (
            db.query(FaceEmbedding)
            .filter(
                FaceEmbedding.account_id == account_id,
                FaceEmbedding.person_profile_id.in_(list(staff_by_person.keys())),
                FaceEmbedding.is_active.is_(True),
            )
            .all()
        )
        candidates: list[tuple[int, list[float]]] = []
        for emb in embeddings:
            if model_name == SFACE_MODEL_NAME and emb.model_name != SFACE_MODEL_NAME:
                continue
            if model_name == "billguard-face-embedder-v2" and emb.model_name == SFACE_MODEL_NAME:
                continue
            try:
                vec = decrypt_json(emb.encrypted_embedding).get("vector", [])
                if isinstance(vec, list) and vec and len(vec) == len(probe_embedding):
                    candidates.append((emb.person_profile_id, [float(v) for v in vec]))
            except Exception:
                continue

        matched_person_id, score = self.recognizer.best_match(probe_embedding, candidates, used_thresh)
        if matched_person_id is None:
            return None, score
        return staff_by_person.get(matched_person_id), score
