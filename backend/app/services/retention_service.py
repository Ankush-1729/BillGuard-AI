from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from typing import Any, Callable
import uuid
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.identity import Account
from app.models.recognition import (
    ConsentRecord,
    FaceEmbedding,
    FaceMatchEvent,
    PersonProfile,
    VisitorPhoto,
    VisitorProfile,
)
from app.security.encryption import decrypt_bytes, encrypt_bytes
from app.services.audit_service import record_audit_log

PHOTO_RETENTION_DAYS = 7
CLEANUP_INTERVAL_SECONDS = 6 * 3600  # Runs every 6 hours (at least 4x daily, independent of UI)
_DEFAULT_VAULT_DIR = Path(__file__).resolve().parents[2] / "storage" / "visitor_photos"


def _utc_ts(dt: datetime | None = None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def get_visitor_photo_vault_dir(override: Path | None = None) -> Path:
    base = override or Path(os.getenv("BILLGUARD_VISITOR_PHOTO_DIR", str(_DEFAULT_VAULT_DIR)))
    base.mkdir(parents=True, exist_ok=True)
    # Mark vault as backup-excluded / ephemeral encrypted storage
    marker = base / ".nobackup"
    if not marker.exists():
        marker.write_text(
            "BillGuard AI ephemeral encrypted visitor photos (7-day hard expiry). Exclude from ordinary backups.\n",
            encoding="utf-8",
        )
    return base


def _resolve_vault_file(storage_ref: str, vault_dir: Path | None = None) -> Path:
    base = get_visitor_photo_vault_dir(vault_dir).resolve()
    candidate = (base / storage_ref).resolve()
    if base not in candidate.parents and candidate != base:
        raise ValueError("Invalid visitor photo storage reference.")
    return candidate


def _default_delete_file(path: Path) -> None:
    if path.exists():
        path.unlink(missing_ok=True)


def _write_encrypted_vault_file(
    *,
    account_id: int,
    prefix: str,
    image_bytes: bytes,
    vault_dir: Path | None = None,
) -> str:
    base = get_visitor_photo_vault_dir(vault_dir)
    acct_dir = base / f"acct_{account_id}"
    acct_dir.mkdir(parents=True, exist_ok=True)
    rel_ref = f"acct_{account_id}/{prefix}_{uuid.uuid4().hex[:10]}.enc"
    dest_path = _resolve_vault_file(rel_ref, vault_dir=base)
    tmp_path = dest_path.with_suffix(".tmp")
    tmp_path.write_bytes(encrypt_bytes(image_bytes))
    tmp_path.replace(dest_path)
    return rel_ref


def store_pending_probe_photo(
    *,
    account_id: int,
    image_bytes: bytes,
    vault_dir: Path | None = None,
) -> str:
    """Encrypt and store a pending-verification probe crop for admin review (subject to 7-day purge)."""
    if not image_bytes or len(image_bytes) < 16:
        raise ValueError("Valid non-empty image bytes required.")
    return _write_encrypted_vault_file(
        account_id=account_id,
        prefix="pending",
        image_bytes=image_bytes,
        vault_dir=vault_dir,
    )


def get_decrypted_vault_ref(storage_ref: str, *, vault_dir: Path | None = None) -> bytes:
    target = _resolve_vault_file(storage_ref, vault_dir=vault_dir)
    if not target.exists():
        raise FileNotFoundError("Encrypted vault file no longer exists on disk.")
    return decrypt_bytes(target.read_bytes())


def delete_vault_ref(storage_ref: str | None, *, vault_dir: Path | None = None) -> None:
    if not storage_ref:
        return
    try:
        target = _resolve_vault_file(storage_ref, vault_dir=vault_dir)
        _default_delete_file(target)
    except Exception:
        pass


def store_visitor_photo(
    db: Session,
    *,
    visitor: VisitorProfile,
    image_bytes: bytes,
    captured_at: datetime | None = None,
    consent_granted: bool = True,
    visit_id: int | None = None,
    camera_id: int | None = None,
    quality_score: float = 0.85,
    liveness_score: float = 0.85,
    liveness_passed: bool = True,
    detector_model: str = "yunet_2023mar",
    vault_dir: Path | None = None,
) -> VisitorPhoto:
    """
    Encrypt and store a visitor photo record in visitor_photos bound to one VisitorProfile
    with an exact 7-day expiry, preserving previous non-expired photos for multi-visit history.
    """
    if not consent_granted or not visitor.consent_granted:
        raise PermissionError("Visitor biometric/photo consent not granted.")
    if not image_bytes or len(image_bytes) < 16:
        raise ValueError("Valid non-empty image bytes required.")

    ts = _utc_ts(captured_at)
    expires_at = ts + timedelta(days=PHOTO_RETENTION_DAYS)
    rel_ref = _write_encrypted_vault_file(
        account_id=visitor.account_id,
        prefix=visitor.visitor_code,
        image_bytes=image_bytes,
        vault_dir=vault_dir,
    )

    photo_row = VisitorPhoto(
        account_id=visitor.account_id,
        visitor_profile_id=visitor.id,
        visit_id=visit_id,
        camera_id=camera_id,
        photo_storage_ref=rel_ref,
        captured_at=ts,
        expires_at=expires_at,
        status="active",
        delete_attempts=0,
        quality_score=quality_score,
        liveness_score=liveness_score,
        liveness_passed=liveness_passed,
        detector_model=detector_model,
        is_demo=visitor.is_demo,
    )
    db.add(photo_row)

    # Keep summary columns on VisitorProfile pointing to the latest active photo
    visitor.photo_storage_ref = rel_ref
    visitor.photo_captured_at = ts
    visitor.photo_expires_at = expires_at
    visitor.photo_status = "active"
    visitor.photo_delete_attempts = 0
    visitor.photo_deleted_at = None
    visitor.photo_last_error = None
    db.flush()
    return photo_row


def sync_visitor_summary_photo(db: Session, visitor: VisitorProfile, *, now: datetime | None = None) -> None:
    """Sync VisitorProfile summary photo fields to its newest remaining active VisitorPhoto."""
    current_ts = _utc_ts(now)
    latest_active = (
        db.query(VisitorPhoto)
        .filter(
            VisitorPhoto.visitor_profile_id == visitor.id,
            VisitorPhoto.status == "active",
            VisitorPhoto.photo_storage_ref.isnot(None),
        )
        .order_by(VisitorPhoto.captured_at.desc(), VisitorPhoto.id.desc())
        .first()
    )
    if latest_active is not None:
        visitor.photo_storage_ref = latest_active.photo_storage_ref
        visitor.photo_captured_at = latest_active.captured_at
        visitor.photo_expires_at = latest_active.expires_at
        visitor.photo_status = "active"
        visitor.photo_deleted_at = None
        visitor.photo_last_error = None
    else:
        has_failed = (
            db.query(VisitorPhoto)
            .filter(VisitorPhoto.visitor_profile_id == visitor.id, VisitorPhoto.status == "delete_failed")
            .first()
        )
        if has_failed:
            visitor.photo_status = "delete_failed"
            visitor.photo_last_error = has_failed.last_error
        else:
            visitor.photo_storage_ref = None
            visitor.photo_captured_at = None
            visitor.photo_expires_at = None
            if visitor.photo_status in ("active", "delete_failed"):
                visitor.photo_status = "deleted"
                visitor.photo_deleted_at = current_ts
            visitor.photo_last_error = None


def get_decrypted_visitor_photo(
    visitor: VisitorProfile,
    *,
    photo_id: int | None = None,
    db: Session | None = None,
    now: datetime | None = None,
    vault_dir: Path | None = None,
) -> bytes:
    """Return decrypted visitor photo JPEG bytes ONLY if active and strictly within the 7-day window."""
    current_ts = _utc_ts(now)
    if photo_id is not None and db is not None:
        row = (
            db.query(VisitorPhoto)
            .filter(
                VisitorPhoto.id == photo_id,
                VisitorPhoto.visitor_profile_id == visitor.id,
            )
            .first()
        )
        if not row or row.status != "active" or not row.photo_storage_ref:
            raise FileNotFoundError("Visitor photo has been deleted or is unavailable.")
        if _utc_ts(row.expires_at) <= current_ts:
            raise PermissionError("Visitor photo expired under the 7-day retention policy.")
        target = _resolve_vault_file(row.photo_storage_ref, vault_dir=vault_dir)
        if not target.exists():
            raise FileNotFoundError("Encrypted visitor photo file no longer exists on disk.")
        return decrypt_bytes(target.read_bytes())

    if visitor.photo_status != "active" or not visitor.photo_storage_ref or not visitor.photo_expires_at:
        raise FileNotFoundError("Visitor photo has been deleted or is unavailable.")
    exp_ts = _utc_ts(visitor.photo_expires_at)
    if exp_ts <= current_ts:
        raise PermissionError("Visitor photo expired under the 7-day retention policy.")

    target = _resolve_vault_file(visitor.photo_storage_ref, vault_dir=vault_dir)
    if not target.exists():
        raise FileNotFoundError("Encrypted visitor photo file no longer exists on disk.")
    return decrypt_bytes(target.read_bytes())


def scrub_expired_temp_files(
    *,
    now: datetime | None = None,
    vault_dir: Path | None = None,
) -> int:
    """Remove any abandoned temporary .tmp files in the photo vault older than 1 hour."""
    base = get_visitor_photo_vault_dir(vault_dir)
    current_ts = _utc_ts(now)
    removed = 0
    for tmp_file in base.rglob("*.tmp"):
        try:
            mtime = datetime.fromtimestamp(tmp_file.stat().st_mtime, tz=timezone.utc)
            if (current_ts - mtime) >= timedelta(hours=1):
                tmp_file.unlink(missing_ok=True)
                removed += 1
        except Exception:
            pass
    return removed


def run_retention_cleanup(
    db: Session,
    *,
    account_id: int | None = None,
    now: datetime | None = None,
    actor_user_id: int | None = None,
    vault_dir: Path | None = None,
    delete_fn: Callable[[Path], None] | None = None,
) -> dict[str, Any]:
    """
    Execute retention cleanup across accounts:
    - Always permanently delete visitor photos >= 7 days old (files + DB references).
    - Mode B (privacy default): also delete visitor face embeddings >= 7 days old so returning visitors receive a new Visitor ID.
    - Mode A (explicitly authorized + consented): retain encrypted face embeddings for returning-visitor recognition.
    - Retries failed deletions safely and records audit events without retaining deleted image content.
    """
    current_ts = _utc_ts(now)
    cutoff_ts = current_ts - timedelta(days=PHOTO_RETENTION_DAYS)
    deleter = delete_fn or _default_delete_file

    acct_query = db.query(Account)
    if account_id is not None:
        acct_query = acct_query.filter(Account.id == account_id)
    accounts = acct_query.all()

    total_photos_deleted = 0
    total_embeddings_deleted = 0
    total_failed = 0
    per_account: list[dict[str, Any]] = []

    for acct in accounts:
        acct_photos_deleted = 0
        acct_embeddings_deleted = 0
        acct_failed = 0
        last_error_msg: str | None = None
        deleted_visitor_codes: list[str] = []

        # 1. Visitor photo cleanup (always enforced at 7 days per photo record, independent of Mode A / Mode B)
        visitors = (
            db.query(VisitorProfile)
            .filter(VisitorProfile.account_id == acct.id)
            .all()
        )
        visitor_by_id = {v.id: v for v in visitors}
        photo_rows = (
            db.query(VisitorPhoto)
            .filter(VisitorPhoto.account_id == acct.id)
            .all()
        )
        visitors_with_photo_rows = {p.visitor_profile_id for p in photo_rows}

        for p_row in photo_rows:
            if not p_row.photo_storage_ref and p_row.status != "delete_failed":
                continue
            vis = visitor_by_id.get(p_row.visitor_profile_id)
            exp_ts = _utc_ts(p_row.expires_at) if p_row.expires_at else (
                _utc_ts(p_row.captured_at) + timedelta(days=PHOTO_RETENTION_DAYS)
            )
            # Honor manual expiry backdating on VisitorProfile summary if it matches this photo ref
            if vis and vis.photo_storage_ref == p_row.photo_storage_ref and vis.photo_expires_at:
                exp_ts = min(exp_ts, _utc_ts(vis.photo_expires_at))
            is_expired = (exp_ts <= current_ts) or p_row.status == "delete_failed"
            if not is_expired:
                continue
            try:
                old_ref = p_row.photo_storage_ref
                if old_ref:
                    target = _resolve_vault_file(old_ref, vault_dir=vault_dir)
                    deleter(target)
                    if target.exists():
                        raise OSError("File still present on disk after deletion attempt.")

                if vis and old_ref:
                    db.query(FaceEmbedding).filter(
                        FaceEmbedding.account_id == acct.id,
                        FaceEmbedding.person_profile_id == vis.person_profile_id,
                        FaceEmbedding.encrypted_image_ref == old_ref,
                    ).update({"encrypted_image_ref": None})

                p_row.photo_storage_ref = None
                p_row.status = "deleted"
                p_row.deleted_at = current_ts
                p_row.last_error = None
                acct_photos_deleted += 1
                if vis and vis.visitor_code not in deleted_visitor_codes:
                    deleted_visitor_codes.append(vis.visitor_code)
            except Exception as exc:
                p_row.status = "delete_failed"
                p_row.delete_attempts = (p_row.delete_attempts or 0) + 1
                p_row.last_error = str(exc)[:255]
                if vis:
                    vis.photo_status = "delete_failed"
                    vis.photo_delete_attempts = (vis.photo_delete_attempts or 0) + 1
                    vis.photo_last_error = str(exc)[:255]
                acct_failed += 1
                last_error_msg = str(exc)[:255]

        db.flush()
        # Sync summary photo fields on VisitorProfiles that have VisitorPhoto records,
        # and also handle any legacy VisitorProfile without VisitorPhoto records.
        for vis in visitors:
            if vis.id in visitors_with_photo_rows:
                sync_visitor_summary_photo(db, vis, now=current_ts)
                continue
            if not vis.photo_storage_ref and vis.photo_status != "delete_failed":
                continue
            exp_ts = _utc_ts(vis.photo_expires_at) if vis.photo_expires_at else (
                _utc_ts(vis.photo_captured_at) + timedelta(days=PHOTO_RETENTION_DAYS)
                if vis.photo_captured_at
                else None
            )
            is_expired = (exp_ts is not None and exp_ts <= current_ts) or vis.photo_status == "delete_failed"
            if not is_expired:
                continue

            try:
                if vis.photo_storage_ref:
                    target = _resolve_vault_file(vis.photo_storage_ref, vault_dir=vault_dir)
                    deleter(target)
                    if target.exists():
                        raise OSError("File still present on disk after deletion attempt.")

                db.query(FaceEmbedding).filter(
                    FaceEmbedding.account_id == acct.id,
                    FaceEmbedding.person_profile_id == vis.person_profile_id,
                    FaceEmbedding.encrypted_image_ref.isnot(None),
                ).update({"encrypted_image_ref": None})

                vis.photo_storage_ref = None
                vis.photo_captured_at = None
                vis.photo_expires_at = None
                vis.photo_status = "deleted"
                vis.photo_deleted_at = current_ts
                vis.photo_last_error = None
                acct_photos_deleted += 1
                deleted_visitor_codes.append(vis.visitor_code)
            except Exception as exc:
                vis.photo_status = "delete_failed"
                vis.photo_delete_attempts = (vis.photo_delete_attempts or 0) + 1
                vis.photo_last_error = str(exc)[:255]
                acct_failed += 1
                last_error_msg = str(exc)[:255]

        # Purge expired pending-verification probe crops (> 7 days)
        expired_probes = (
            db.query(FaceMatchEvent)
            .filter(
                FaceMatchEvent.account_id == acct.id,
                FaceMatchEvent.created_at <= cutoff_ts,
                FaceMatchEvent.probe_photo_ref.isnot(None),
            )
            .all()
        )
        for ev in expired_probes:
            try:
                target = _resolve_vault_file(ev.probe_photo_ref, vault_dir=vault_dir)
                deleter(target)
            except Exception:
                pass
            ev.probe_photo_ref = None
            ev.probe_embedding_encrypted = None

        # 2. Face embedding retention enforcement (Mode B vs Mode A)
        effective_mode = (
            "mode_a"
            if (acct.embedding_retention_mode == "mode_a" and acct.biometric_policy_authorized)
            else "mode_b"
        )
        visitor_person_ids = [v.person_profile_id for v in visitors]
        if visitor_person_ids:
            vis_embeddings = (
                db.query(FaceEmbedding)
                .filter(
                    FaceEmbedding.account_id == acct.id,
                    FaceEmbedding.person_profile_id.in_(visitor_person_ids),
                )
                .all()
            )
            expired_person_ids: set[int] = set()
            for emb in vis_embeddings:
                emb_exp = _utc_ts(emb.retention_expires_at) if emb.retention_expires_at else None
                emb_created = _utc_ts(emb.created_at)
                if effective_mode == "mode_b":
                    should_delete = (emb_exp is not None and emb_exp <= current_ts) or (emb_created <= cutoff_ts)
                else:
                    # Mode A: retain consented visitor embeddings; purge only if explicit expiry elapsed
                    should_delete = emb_exp is not None and emb_exp <= current_ts
                if should_delete:
                    expired_person_ids.add(emb.person_profile_id)
                    db.delete(emb)
                    acct_embeddings_deleted += 1

            # In Mode B, deactivate person_profile when embeddings expire so stale biometric profile is not reused
            if effective_mode == "mode_b" and expired_person_ids:
                db.query(PersonProfile).filter(
                    PersonProfile.account_id == acct.id,
                    PersonProfile.id.in_(list(expired_person_ids)),
                ).update({"is_active": False}, synchronize_session=False)

        acct.total_expired_photos_deleted = (acct.total_expired_photos_deleted or 0) + acct_photos_deleted
        acct.total_expired_embeddings_deleted = (
            (acct.total_expired_embeddings_deleted or 0) + acct_embeddings_deleted
        )
        if acct_failed == 0:
            acct.last_retention_cleanup_at = current_ts
            acct.last_retention_cleanup_status = "healthy"
            acct.last_retention_cleanup_error = None
        else:
            acct.last_retention_cleanup_status = "partial_failure"
            acct.last_retention_cleanup_error = last_error_msg

        if acct_photos_deleted > 0 or acct_embeddings_deleted > 0 or acct_failed > 0 or account_id is not None:
            record_audit_log(
                db,
                account_id=acct.id,
                actor_user_id=actor_user_id,
                action="privacy.retention_cleanup",
                resource_type="visitor_retention",
                resource_id=f"acct-{acct.id}",
                details={
                    "mode": effective_mode,
                    "photo_retention_days": PHOTO_RETENTION_DAYS,
                    "deleted_photos": acct_photos_deleted,
                    "deleted_embeddings": acct_embeddings_deleted,
                    "failed_deletions": acct_failed,
                    "visitor_codes": deleted_visitor_codes[:50],
                },
            )

        total_photos_deleted += acct_photos_deleted
        total_embeddings_deleted += acct_embeddings_deleted
        total_failed += acct_failed
        per_account.append(
            {
                "account_id": acct.id,
                "mode": effective_mode,
                "deleted_photos": acct_photos_deleted,
                "deleted_embeddings": acct_embeddings_deleted,
                "failed_deletions": acct_failed,
            }
        )

    scrub_expired_temp_files(now=current_ts, vault_dir=vault_dir)
    db.commit()
    return {
        "checked_at": current_ts.isoformat(),
        "deleted_photos": total_photos_deleted,
        "deleted_embeddings": total_embeddings_deleted,
        "failed_deletions": total_failed,
        "accounts": per_account,
    }


def delete_visitor_biometric_data(
    db: Session,
    *,
    account_id: int,
    visitor_code: str,
    actor_user_id: int | None,
    reason: str = "Visitor data deletion request",
    vault_dir: Path | None = None,
) -> dict[str, Any]:
    """Immediately purge a single visitor's stored photo, face embeddings, and biometric consent."""
    vis = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == account_id, VisitorProfile.visitor_code == visitor_code.strip())
        .first()
    )
    if not vis:
        raise FileNotFoundError(f"Visitor {visitor_code} not found.")

    now = _utc_ts()
    deleted_photo = False
    photo_rows = db.query(VisitorPhoto).filter(VisitorPhoto.visitor_profile_id == vis.id).all()
    for p_row in photo_rows:
        if p_row.photo_storage_ref:
            target = _resolve_vault_file(p_row.photo_storage_ref, vault_dir=vault_dir)
            _default_delete_file(target)
            deleted_photo = True
        p_row.photo_storage_ref = None
        p_row.status = "deleted"
        p_row.deleted_at = now
    if vis.photo_storage_ref:
        target = _resolve_vault_file(vis.photo_storage_ref, vault_dir=vault_dir)
        _default_delete_file(target)
        deleted_photo = True

    deleted_embeddings = (
        db.query(FaceEmbedding)
        .filter(
            FaceEmbedding.account_id == account_id,
            FaceEmbedding.person_profile_id == vis.person_profile_id,
        )
        .delete()
    )
    vis.consent_granted = False
    vis.photo_storage_ref = None
    vis.photo_captured_at = None
    vis.photo_expires_at = None
    vis.photo_status = "deleted"
    vis.photo_deleted_at = now
    vis.photo_last_error = None

    db.query(PersonProfile).filter(PersonProfile.id == vis.person_profile_id).update({"is_active": False})
    db.query(ConsentRecord).filter(
        ConsentRecord.account_id == account_id,
        ConsentRecord.person_profile_id == vis.person_profile_id,
    ).update({"consent_status": "withdrawn", "withdrawn_at": now, "deleted_at": now})

    acct = db.query(Account).filter(Account.id == account_id).first()
    if acct:
        if deleted_photo:
            acct.total_expired_photos_deleted = (acct.total_expired_photos_deleted or 0) + 1
        acct.total_expired_embeddings_deleted = (acct.total_expired_embeddings_deleted or 0) + deleted_embeddings

    record_audit_log(
        db,
        account_id=account_id,
        actor_user_id=actor_user_id,
        action="privacy.visitor_delete",
        resource_type="visitor_profile",
        resource_id=vis.visitor_code,
        details={"deleted_photo": deleted_photo, "deleted_embeddings": deleted_embeddings, "reason": reason},
    )
    db.commit()
    return {
        "visitor_code": vis.visitor_code,
        "deleted_photo": deleted_photo,
        "deleted_embeddings": deleted_embeddings,
        "consent_status": "withdrawn",
    }


def delete_account_visitor_and_biometric_data(
    db: Session,
    *,
    account_id: int,
    actor_user_id: int | None,
    vault_dir: Path | None = None,
) -> dict[str, Any]:
    """Account-level deletion of all visitor photos and biometric embeddings while preserving non-biometric analytics."""
    now = _utc_ts()
    visitors = db.query(VisitorProfile).filter(VisitorProfile.account_id == account_id).all()
    deleted_photos = 0
    for vis in visitors:
        if vis.photo_storage_ref:
            target = _resolve_vault_file(vis.photo_storage_ref, vault_dir=vault_dir)
            _default_delete_file(target)
            deleted_photos += 1
        vis.photo_storage_ref = None
        vis.photo_captured_at = None
        vis.photo_expires_at = None
        vis.photo_status = "deleted"
        vis.photo_deleted_at = now
        vis.photo_last_error = None
        vis.consent_granted = False

    db.query(VisitorPhoto).filter(VisitorPhoto.account_id == account_id).update(
        {"photo_storage_ref": None, "status": "deleted", "deleted_at": now}
    )
    db.query(FaceMatchEvent).filter(FaceMatchEvent.account_id == account_id).update(
        {"probe_photo_ref": None, "probe_embedding_encrypted": None}
    )

    # Also remove any lingering encrypted files inside the account vault directory
    base = get_visitor_photo_vault_dir(vault_dir)
    acct_dir = base / f"acct_{account_id}"
    if acct_dir.exists():
        for leftover in acct_dir.glob("*"):
            if leftover.is_file():
                leftover.unlink(missing_ok=True)

    deleted_embeddings = (
        db.query(FaceEmbedding).filter(FaceEmbedding.account_id == account_id).delete()
    )
    db.query(PersonProfile).filter(
        PersonProfile.account_id == account_id,
        PersonProfile.category == "visitor",
    ).update({"is_active": False})
    db.query(ConsentRecord).filter(
        ConsentRecord.account_id == account_id,
    ).update({"consent_status": "withdrawn", "withdrawn_at": now, "deleted_at": now})

    acct = db.query(Account).filter(Account.id == account_id).first()
    if acct:
        acct.total_expired_photos_deleted = (acct.total_expired_photos_deleted or 0) + deleted_photos
        acct.total_expired_embeddings_deleted = (acct.total_expired_embeddings_deleted or 0) + deleted_embeddings
        acct.last_retention_cleanup_at = now
        acct.last_retention_cleanup_status = "healthy"
        acct.last_retention_cleanup_error = None

    record_audit_log(
        db,
        account_id=account_id,
        actor_user_id=actor_user_id,
        action="privacy.account_data_delete",
        resource_type="account",
        resource_id=str(account_id),
        details={"deleted_photos": deleted_photos, "deleted_embeddings": deleted_embeddings},
    )
    db.commit()
    return {
        "account_id": account_id,
        "deleted_photos": deleted_photos,
        "deleted_embeddings": deleted_embeddings,
        "deleted_at": now.isoformat(),
    }


class RetentionCleanupScheduler:
    """Async background loop running automated 7-day retention cleanup independently of UI requests."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self.running: bool = False
        self.last_run_at: datetime | None = None
        self.next_run_at: datetime | None = None
        self.last_error: str | None = None

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self.running = True
        self._task = asyncio.create_task(self._loop(), name="visitor-retention-cleanup")

    async def stop(self) -> None:
        self.running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while self.running:
            try:
                await asyncio.to_thread(self._run_once)
                self.last_error = None
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.last_error = str(exc)[:255]
            self.next_run_at = _utc_ts() + timedelta(seconds=CLEANUP_INTERVAL_SECONDS)
            await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)

    def _run_once(self) -> None:
        db = SessionLocal()
        try:
            run_retention_cleanup(db)
            self.last_run_at = _utc_ts()
        finally:
            db.close()


retention_cleanup_scheduler = RetentionCleanupScheduler()


def get_retention_policy_summary(db: Session, *, account: Account, now: datetime | None = None) -> dict[str, Any]:
    current_ts = _utc_ts(now)
    visitors = (
        db.query(VisitorProfile)
        .filter(VisitorProfile.account_id == account.id)
        .all()
    )
    active_photos = 0
    awaiting_deletion = 0
    failed_deletions = 0
    photo_rows = db.query(VisitorPhoto).filter(VisitorPhoto.account_id == account.id).all()
    vis_with_rows = {p.visitor_profile_id for p in photo_rows}
    vis_by_id = {v.id: v for v in visitors}
    for p_row in photo_rows:
        if p_row.status == "delete_failed":
            awaiting_deletion += 1
            failed_deletions += 1
        elif p_row.status == "active" and p_row.photo_storage_ref:
            vis = vis_by_id.get(p_row.visitor_profile_id)
            exp_ts = _utc_ts(p_row.expires_at)
            if vis and vis.photo_storage_ref == p_row.photo_storage_ref and vis.photo_expires_at:
                exp_ts = min(exp_ts, _utc_ts(vis.photo_expires_at))
            if exp_ts <= current_ts:
                awaiting_deletion += 1
            else:
                active_photos += 1
    for vis in visitors:
        if vis.id in vis_with_rows:
            continue
        if vis.photo_status == "delete_failed":
            awaiting_deletion += 1
            failed_deletions += 1
        elif vis.photo_status == "active" and vis.photo_storage_ref:
            exp_ts = _utc_ts(vis.photo_expires_at) if vis.photo_expires_at else None
            if exp_ts is not None and exp_ts <= current_ts:
                awaiting_deletion += 1
            else:
                active_photos += 1

    active_embeddings = (
        db.query(FaceEmbedding)
        .join(PersonProfile, PersonProfile.id == FaceEmbedding.person_profile_id)
        .filter(FaceEmbedding.account_id == account.id, PersonProfile.category == "visitor")
        .count()
    )

    scheduler_state = (
        "Active (Background every 6h)"
        if retention_cleanup_scheduler.running
        else "Standby (Server Managed)"
    )
    db_status = account.last_retention_cleanup_status or "idle"
    cleanup_status = (
        f"{db_status} • {scheduler_state}"
        if db_status != "partial_failure"
        else f"retrying failed deletions • {scheduler_state}"
    )

    effective_mode = (
        "mode_a"
        if (account.embedding_retention_mode == "mode_a" and account.biometric_policy_authorized)
        else "mode_b"
    )
    return {
        "photo_retention_days": PHOTO_RETENTION_DAYS,
        "embedding_retention_mode": effective_mode,
        "biometric_policy_authorized": bool(account.biometric_policy_authorized),
        "privacy_notice_version": account.privacy_notice_version or "v1.0",
        "privacy_notice_accepted_at": account.privacy_notice_accepted_at,
        "active_photos_count": active_photos,
        "photos_awaiting_deletion": awaiting_deletion,
        "failed_photo_deletions": failed_deletions,
        "expired_photos_deleted": int(account.total_expired_photos_deleted or 0),
        "expired_embeddings_deleted": int(account.total_expired_embeddings_deleted or 0),
        "active_visitor_embeddings": active_embeddings,
        "last_successful_cleanup_at": account.last_retention_cleanup_at,
        "cleanup_service_status": cleanup_status,
        "scheduler_running": retention_cleanup_scheduler.running,
        "next_scheduled_cleanup_at": retention_cleanup_scheduler.next_run_at,
        "backup_compliance_note": (
            "Encrypted vault (Fernet AES-128-CBC + HMAC) marked .nobackup so ordinary backups do not preserve expired visitor photos."
        ),
    }
