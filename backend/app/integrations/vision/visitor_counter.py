"""Component 6: Unique Visitor Counter, Duplicate Prevention & Multi-Visit Identity Resolution."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from app.integrations.vision.face_recognizer import (
    DEFAULT_VISITOR_THRESHOLD,
    SFACE_MODEL_NAME,
    FaceRecognizer,
)
from app.models.identity import Account
from app.models.recognition import ConsentRecord, FaceEmbedding, PersonProfile, VisitorProfile
from app.security.encryption import decrypt_json, encrypt_json
from app.services.retention_service import PHOTO_RETENTION_DAYS


def _utc(dt: datetime | None = None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


@dataclass
class VisitorMatchOutcome:
    visitor: VisitorProfile | None
    candidate_visitor: VisitorProfile | None
    outcome: str  # matched_visitor | new_visitor | pending_verification
    score: float
    second_best_score: float
    threshold_used: float
    reason: str


class VisitorCounter:
    def __init__(self, recognizer: FaceRecognizer | None = None) -> None:
        self.recognizer = recognizer or FaceRecognizer()

    def _next_codes(self, db: Session) -> tuple[str, str]:
        p_count = db.query(PersonProfile).count() + 1
        v_count = db.query(VisitorProfile).count() + 1
        while db.query(PersonProfile).filter(PersonProfile.person_code == f"PER-{p_count:04d}").first():
            p_count += 1
        while db.query(VisitorProfile).filter(VisitorProfile.visitor_code == f"VIS-{v_count:04d}").first():
            v_count += 1
        return f"PER-{p_count:04d}", f"VIS-{v_count:04d}"

    def _load_active_visitor_candidates(
        self,
        db: Session,
        *,
        account_id: int,
        current_ts: datetime,
        probe_dim: int | None = None,
        probe_model_name: str | None = None,
    ) -> tuple[dict[int, VisitorProfile], list[tuple[int, list[float]]], bool]:
        account = db.query(Account).filter(Account.id == account_id).first()
        is_mode_a = bool(
            account
            and account.embedding_retention_mode == "mode_a"
            and account.biometric_policy_authorized
        )
        mode_b_cutoff = current_ts - timedelta(days=PHOTO_RETENTION_DAYS)

        visitors = (
            db.query(VisitorProfile)
            .filter(
                VisitorProfile.account_id == account_id,
                VisitorProfile.consent_granted.is_(True),
                VisitorProfile.verification_status != "merged",
            )
            .all()
        )
        visitor_by_person = {v.person_profile_id: v for v in visitors}
        candidates: list[tuple[int, list[float]]] = []
        if not visitor_by_person:
            return visitor_by_person, candidates, is_mode_a

        embeddings = (
            db.query(FaceEmbedding)
            .filter(
                FaceEmbedding.account_id == account_id,
                FaceEmbedding.person_profile_id.in_(list(visitor_by_person.keys())),
                FaceEmbedding.is_active.is_(True),
            )
            .all()
        )
        for emb in embeddings:
            # Never falsely identify a visitor after embedding expiry
            if emb.retention_expires_at is not None and _utc(emb.retention_expires_at) <= current_ts:
                continue
            if not is_mode_a and _utc(emb.created_at) <= mode_b_cutoff:
                continue
            if probe_model_name == SFACE_MODEL_NAME and emb.model_name != SFACE_MODEL_NAME:
                continue
            if probe_model_name == "billguard-face-embedder-v2" and emb.model_name == SFACE_MODEL_NAME:
                continue
            try:
                vec = decrypt_json(emb.encrypted_embedding).get("vector", [])
                if isinstance(vec, list) and vec:
                    if probe_dim is not None and len(vec) != probe_dim:
                        continue
                    candidates.append((emb.person_profile_id, [float(v) for v in vec]))
            except Exception:
                continue

        return visitor_by_person, candidates, is_mode_a

    def find_best_matches(
        self,
        db: Session,
        *,
        account_id: int,
        probe_embedding: list[float],
        probe_model_name: str | None = None,
        threshold: float | None = None,
        now: datetime | None = None,
        limit: int = 5,
    ) -> dict:
        """Read-only similarity search against active, non-expired consented visitor embeddings."""
        from app.integrations.vision.face_recognizer import cosine_similarity

        current_ts = _utc(now)
        model_name = probe_model_name or self.recognizer.last_model_name
        default_thresh, uncertain_floor, ambiguity_margin = self.recognizer.thresholds_for_model(model_name)
        used_thresh = threshold if threshold is not None else default_thresh

        visitor_by_person, candidates, _ = self._load_active_visitor_candidates(
            db,
            account_id=account_id,
            current_ts=current_ts,
            probe_dim=len(probe_embedding),
            probe_model_name=model_name,
        )
        best_per_person: dict[int, float] = {}
        for person_id, stored_vec in candidates:
            score = cosine_similarity(probe_embedding, stored_vec)
            prev = best_per_person.get(person_id)
            if prev is None or score > prev:
                best_per_person[person_id] = score

        ranked = sorted(best_per_person.items(), key=lambda item: item[1], reverse=True)
        eval_res = self.recognizer.evaluate_candidates(
            probe_embedding,
            candidates,
            match_threshold=used_thresh,
            uncertain_floor=min(uncertain_floor, used_thresh),
            ambiguity_margin=ambiguity_margin,
        )

        top_candidates = []
        for person_id, score in ranked[:limit]:
            v = visitor_by_person[person_id]
            top_candidates.append(
                {
                    "visitor_code": v.visitor_code,
                    "confidence": round(score, 4),
                    "matched": score >= used_thresh,
                    "visit_count": v.visit_count,
                    "is_returning": v.is_returning,
                    "photo_status": v.photo_status,
                    "last_seen_at": v.last_seen_at,
                }
            )

        best_match = top_candidates[0] if eval_res.decision == "matched_existing" and top_candidates else None
        return {
            "matched": eval_res.decision == "matched_existing",
            "decision": eval_res.decision,
            "threshold_used": used_thresh,
            "best_match": best_match,
            "candidates": top_candidates,
            "searched_visitors": len(best_per_person),
            "reason": eval_res.reason,
        }

    def evaluate_or_create_visitor(
        self,
        db: Session,
        *,
        account_id: int,
        probe_embedding: list[float],
        direction: str,
        probe_model_name: str | None = None,
        quality_score: float = 0.9,
        threshold: float | None = None,
        now: datetime | None = None,
        location_id: int | None = None,
    ) -> VisitorMatchOutcome:
        """
        Conservative visitor matching:
        - High-confidence match -> reuse existing VisitorProfile, increment visit_count, add distinct embedding sample.
        - Uncertain / similar-looking ambiguity -> return pending_verification WITHOUT creating duplicate or merging.
        - Clear non-match -> create one new pseudonymous VIS-xxxx profile.
        """
        current_ts = _utc(now)
        model_name = probe_model_name or self.recognizer.last_model_name
        default_thresh, uncertain_floor, ambiguity_margin = self.recognizer.thresholds_for_model(model_name)
        used_thresh = threshold if threshold is not None else default_thresh
        # Allow callers passing explicit lower custom thresholds to scale uncertain_floor cleanly
        eff_uncertain = min(uncertain_floor, max(0.0, used_thresh - 0.12))

        account = db.query(Account).filter(Account.id == account_id).first()
        visitor_by_person, candidates, is_mode_a = self._load_active_visitor_candidates(
            db,
            account_id=account_id,
            current_ts=current_ts,
            probe_dim=len(probe_embedding),
            probe_model_name=model_name,
        )

        if candidates:
            eval_res = self.recognizer.evaluate_candidates(
                probe_embedding,
                candidates,
                match_threshold=used_thresh,
                uncertain_floor=eff_uncertain,
                ambiguity_margin=ambiguity_margin,
            )
            if eval_res.decision == "matched_existing" and eval_res.matched_person_id is not None:
                visitor = visitor_by_person[eval_res.matched_person_id]
                if direction == "entry":
                    visitor.visit_count += 1
                    visitor.is_returning = True
                visitor.last_seen_at = current_ts
                # Store distinct sample (up to 8 per visitor) to strengthen lighting/angle recall
                if eval_res.best_score < 0.92:
                    existing_count = (
                        db.query(FaceEmbedding)
                        .filter(
                            FaceEmbedding.account_id == account_id,
                            FaceEmbedding.person_profile_id == eval_res.matched_person_id,
                            FaceEmbedding.is_active.is_(True),
                        )
                        .count()
                    )
                    if existing_count < 8:
                        emb_expires_at = None if is_mode_a else (current_ts + timedelta(days=PHOTO_RETENTION_DAYS))
                        db.add(
                            FaceEmbedding(
                                account_id=account_id,
                                person_profile_id=eval_res.matched_person_id,
                                angle_label="auto",
                                encrypted_embedding=encrypt_json({"vector": probe_embedding}),
                                encrypted_image_ref=visitor.photo_storage_ref,
                                model_name=model_name,
                                quality_score=round(quality_score, 3),
                                is_active=True,
                                retention_expires_at=emb_expires_at,
                            )
                        )
                return VisitorMatchOutcome(
                    visitor=visitor,
                    candidate_visitor=visitor,
                    outcome="matched_visitor",
                    score=eval_res.best_score,
                    second_best_score=eval_res.second_best_score,
                    threshold_used=used_thresh,
                    reason=eval_res.reason,
                )

            if eval_res.decision == "pending_verification":
                cand = (
                    visitor_by_person.get(eval_res.candidate_person_id)
                    if eval_res.candidate_person_id is not None
                    else None
                )
                return VisitorMatchOutcome(
                    visitor=None,
                    candidate_visitor=cand,
                    outcome="pending_verification",
                    score=eval_res.best_score,
                    second_best_score=eval_res.second_best_score,
                    threshold_used=used_thresh,
                    reason=eval_res.reason,
                )

            last_second = eval_res.second_best_score
            last_best = eval_res.best_score
        else:
            last_second = 0.0
            last_best = 0.0

        # Clear new visitor -> create ONE permanent pseudonymous profile
        person_code, visitor_code = self._next_codes(db)
        person = PersonProfile(account_id=account_id, person_code=person_code, category="visitor")
        db.add(person)
        db.flush()

        visitor = VisitorProfile(
            account_id=account_id,
            person_profile_id=person.id,
            visitor_code=visitor_code,
            visit_count=1,
            is_returning=False,
            consent_granted=True,
            verification_status="verified",
            first_seen_at=current_ts,
            last_seen_at=current_ts,
        )
        db.add(visitor)
        db.flush()

        emb_expires_at = None if is_mode_a else (current_ts + timedelta(days=PHOTO_RETENTION_DAYS))
        db.add(
            FaceEmbedding(
                account_id=account_id,
                person_profile_id=person.id,
                angle_label="auto",
                encrypted_embedding=encrypt_json({"vector": probe_embedding}),
                model_name=model_name,
                quality_score=round(quality_score, 3),
                is_active=True,
                retention_expires_at=emb_expires_at,
            )
        )
        db.add(
            ConsentRecord(
                account_id=account_id,
                person_profile_id=person.id,
                subject_type="visitor",
                scope="biometric_recognition",
                location_id=location_id,
                consent_status="granted",
                notice_version=(account.privacy_notice_version if account else "v1.0"),
                retention_days=PHOTO_RETENTION_DAYS if not is_mode_a else 365,
            )
        )
        return VisitorMatchOutcome(
            visitor=visitor,
            candidate_visitor=None,
            outcome="new_visitor",
            score=last_best if candidates else 1.0,
            second_best_score=last_second,
            threshold_used=used_thresh,
            reason="New unique visitor enrolled.",
        )

    def match_or_create_visitor(
        self,
        db: Session,
        *,
        account_id: int,
        probe_embedding: list[float],
        direction: str,
        threshold: float = DEFAULT_VISITOR_THRESHOLD,
        now: datetime | None = None,
    ) -> tuple[VisitorProfile, str, float]:
        res = self.evaluate_or_create_visitor(
            db,
            account_id=account_id,
            probe_embedding=probe_embedding,
            direction=direction,
            threshold=threshold,
            now=now,
        )
        return res.visitor, res.outcome, res.score
