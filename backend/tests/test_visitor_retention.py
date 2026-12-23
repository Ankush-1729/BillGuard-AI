import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.models import AuditLog, FaceEmbedding, VisitorProfile
from app.services import retention_service
from tests.auth_helpers import register_and_approve_customer


def _setup_account_with_camera(client, email="retention.owner@example.com"):
    reg = register_and_approve_customer(
        client,
        full_name="Retention Admin",
        email=email,
        password="Password123!",
        company_name="Privacy First Hotels",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Privacy Lobby",
            "city": "Bengaluru",
            "address": "Church Street",
            "timezone": "Asia/Kolkata",
        },
    ).json()
    cam = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Lobby Retention Cam",
            "kind": "camera",
            "zone": "Main Gate",
        },
    ).json()
    return headers, loc["id"], cam["device"]["device_code"], cam["device_token"]


def _sample_jpeg_b64() -> tuple[bytes, str]:
    # Valid JPEG-header payload >= 32 bytes
    raw = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"BILLGUARD_VISITOR_FACE_CROP_" * 4 + b"\xff\xd9"
    return raw, base64.b64encode(raw).decode("ascii")


def _vec(seed_idx: int) -> list[float]:
    v = [0.0] * 16
    v[seed_idx % 16] = 1.0
    v[(seed_idx + 2) % 16] = 0.25
    return v


def test_visitor_photo_encryption_7day_expiry_cleanup_retry_and_analytics(client, db_session, tmp_path, monkeypatch):
    vault_dir = tmp_path / "visitor_vault"
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(vault_dir))
    headers, loc_id, cam_code, cam_token = _setup_account_with_camera(client)

    # Confirm default policy is Mode B (privacy-first) and photo retention is 7 days
    pol = client.get("/api/v1/privacy/retention-policy", headers=headers).json()
    assert pol["photo_retention_days"] == 7
    assert pol["embedding_retention_mode"] == "mode_b"
    assert pol["biometric_policy_authorized"] is False

    # 1. Detect visitor via camera recognition pipeline with image crop (does NOT duplicate visitor on same track)
    raw_jpg, img_b64 = _sample_jpeg_b64()
    det_res = client.post(
        "/api/v1/recognition/process-frame-events",
        headers={"X-Device-Token": cam_token},
        json={
            "device_code": cam_code,
            "detections": [
                {
                    "external_event_id": "RET-EVT-1",
                    "track_id": "TRK-R1",
                    "direction": "entry",
                    "center_y_ratio": 0.65,
                    "consent_biometric": True,
                    "face_image_b64": img_b64,
                    "embedding_vector": _vec(3),
                }
            ],
        },
    )
    assert det_res.status_code == 200
    body = det_res.json()["results"][0]
    visitor_code = body["visitor_code"]
    assert body["photo_status"] == "active"

    # Also test hardware entry counting keeps working alongside photo capture
    hw_res = client.post(
        "/api/v1/hardware/visitor/entry",
        headers={"X-Device-Token": cam_token},
        json={
            "device_id": cam_code,
            "location_id": loc_id,
            "event_id": "HW-RET-1",
            "track_id": "TRK-R1",
            "pseudonymous_visitor_id": visitor_code,
            "consent_granted": True,
        },
    )
    assert hw_res.status_code == 200

    # 2. Verify exact 7-day expiry timestamp and encrypted file on disk (not plaintext JPEG)
    vis = db_session.query(VisitorProfile).filter(VisitorProfile.visitor_code == visitor_code).first()
    assert vis is not None
    assert vis.photo_storage_ref is not None
    assert vis.photo_captured_at is not None
    assert vis.photo_expires_at is not None
    delta = vis.photo_expires_at - vis.photo_captured_at
    assert delta == timedelta(days=7)

    enc_file = vault_dir / vis.photo_storage_ref
    assert enc_file.exists()
    stored_bytes = enc_file.read_bytes()
    assert b"BILLGUARD_VISITOR_FACE_CROP_" not in stored_bytes
    assert not stored_bytes.startswith(b"\xff\xd8")

    # Verify authorized admin can retrieve decrypted photo before expiry, unauthenticated cannot
    unauth = client.get(f"/api/v1/recognition/visitors/{visitor_code}/photo")
    assert unauth.status_code == 401
    ok_photo = client.get(f"/api/v1/recognition/visitors/{visitor_code}/photo", headers=headers)
    assert ok_photo.status_code == 200
    assert ok_photo.content == raw_jpg

    # 3. Simulate photo & embedding older than 7 days
    old_capture = datetime.now(timezone.utc) - timedelta(days=8)
    vis.photo_captured_at = old_capture
    vis.photo_expires_at = old_capture + timedelta(days=7)
    db_session.query(FaceEmbedding).filter(FaceEmbedding.person_profile_id == vis.person_profile_id).update(
        {"created_at": old_capture, "retention_expires_at": old_capture + timedelta(days=7)}
    )
    db_session.commit()

    # Expired photo MUST be blocked via API even before cleanup executes
    blocked_photo = client.get(f"/api/v1/recognition/visitors/{visitor_code}/photo", headers=headers)
    assert blocked_photo.status_code == 410

    pol_pending = client.get("/api/v1/privacy/retention-policy", headers=headers).json()
    assert pol_pending["photos_awaiting_deletion"] == 1

    # 4. Simulate failed file deletion first, verify safe tracking & retry
    def _failing_delete(_p: Path):
        raise OSError("Simulated file lock")

    fail_cleanup = retention_service.run_retention_cleanup(
        db_session, account_id=vis.account_id, vault_dir=vault_dir, delete_fn=_failing_delete
    )
    assert fail_cleanup["failed_deletions"] == 1
    assert fail_cleanup["deleted_embeddings"] == 1
    db_session.refresh(vis)
    assert vis.photo_status == "delete_failed"
    assert vis.photo_delete_attempts == 1
    assert enc_file.exists()  # Still tracked for retry

    # Run real cleanup retry via API -> retries failed photo deletion safely
    cleanup_res = client.post("/api/v1/privacy/retention/cleanup", headers=headers)
    assert cleanup_res.status_code == 200
    c_body = cleanup_res.json()
    assert c_body["cleanup"]["deleted_photos"] == 1
    assert c_body["cleanup"]["failed_deletions"] == 0
    assert c_body["policy"]["photos_awaiting_deletion"] == 0
    assert c_body["policy"]["expired_photos_deleted"] == 1
    assert c_body["policy"]["expired_embeddings_deleted"] == 1

    # 5. Verify physical file & DB references are permanently deleted
    db_session.expire_all()
    vis_after = db_session.query(VisitorProfile).filter(VisitorProfile.visitor_code == visitor_code).first()
    assert vis_after.photo_status == "deleted"
    assert vis_after.photo_storage_ref is None
    assert vis_after.photo_captured_at is None
    assert vis_after.photo_expires_at is None
    assert not enc_file.exists()
    assert db_session.query(FaceEmbedding).filter(FaceEmbedding.person_profile_id == vis.person_profile_id).count() == 0

    after_get = client.get(f"/api/v1/recognition/visitors/{visitor_code}/photo", headers=headers)
    assert after_get.status_code == 404

    # Audit log recorded without leaking raw image content
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.account_id == vis.account_id, AuditLog.action == "privacy.retention_cleanup")
        .order_by(AuditLog.id.desc())
        .first()
    )
    assert audit is not None
    assert "BILLGUARD_VISITOR_FACE_CROP_" not in str(audit.details_json)

    # 6. Verify dashboard & visitor analytics still work cleanly after deletion
    occ = client.get("/api/v1/dashboard/live-occupancy", headers=headers).json()
    assert occ["visitor_occupancy"] == 1
    rec_sum = client.get("/api/v1/recognition/summary", headers=headers).json()
    assert rec_sum["visitor_dashboard"]["unique_visitors"] >= 1
    assert rec_sum["privacy_policy"]["default_visitor_retention_days"] == 7

    # 7. Mode B: Visitor returning after expiry MUST receive a brand new Visitor ID
    ret_b = client.post(
        "/api/v1/recognition/process-frame-events",
        headers={"X-Device-Token": cam_token},
        json={
            "device_code": cam_code,
            "detections": [
                {
                    "external_event_id": "RET-EVT-AFTER-EXPIRY",
                    "track_id": "TRK-R2",
                    "direction": "entry",
                    "center_y_ratio": 0.65,
                    "consent_biometric": True,
                    "embedding_vector": _vec(3),
                }
            ],
        },
    )
    assert ret_b.status_code == 200
    assert ret_b.json()["results"][0]["visitor_code"] != visitor_code
    assert ret_b.json()["results"][0]["outcome"] == "new_visitor"


def test_mode_a_vs_mode_b_authorization_and_account_deletion(client, db_session, tmp_path, monkeypatch):
    vault_dir = tmp_path / "visitor_vault_mode_a"
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(vault_dir))
    headers, _loc_id, cam_code, cam_token = _setup_account_with_camera(client, email="modea@example.com")

    # Switching to Mode A without explicit admin authorization + privacy notice acceptance is rejected
    bad_mode_a = client.put(
        "/api/v1/privacy/retention-policy",
        headers=headers,
        json={
            "embedding_retention_mode": "mode_a",
            "biometric_policy_authorized": False,
            "accept_privacy_notice": False,
        },
    )
    assert bad_mode_a.status_code == 400

    # Enable Mode A with authorization & privacy notice accepted
    good_mode_a = client.put(
        "/api/v1/privacy/retention-policy",
        headers=headers,
        json={
            "embedding_retention_mode": "mode_a",
            "biometric_policy_authorized": True,
            "accept_privacy_notice": True,
            "privacy_notice_version": "v1.0",
        },
    )
    assert good_mode_a.status_code == 200
    assert good_mode_a.json()["embedding_retention_mode"] == "mode_a"

    _, img_b64 = _sample_jpeg_b64()
    det1 = client.post(
        "/api/v1/recognition/process-frame-events",
        headers={"X-Device-Token": cam_token},
        json={
            "device_code": cam_code,
            "detections": [
                {
                    "external_event_id": "MODEA-EVT-1",
                    "track_id": "TRK-MA1",
                    "direction": "entry",
                    "consent_biometric": True,
                    "face_image_b64": img_b64,
                    "embedding_vector": _vec(6),
                }
            ],
        },
    )
    assert det1.status_code == 200
    vis_code = det1.json()["results"][0]["visitor_code"]

    # Non-consenting photo upload must be refused
    vis = db_session.query(VisitorProfile).filter(VisitorProfile.visitor_code == vis_code).first()
    no_consent = client.post(
        f"/api/v1/recognition/visitors/{vis_code}/photo",
        headers={"X-Device-Token": cam_token},
        json={"image_b64": img_b64, "consent_granted": False},
    )
    assert no_consent.status_code == 403

    # Age photo > 7 days and run cleanup under Mode A -> photo deleted, embedding RETAINED
    old_ts = datetime.now(timezone.utc) - timedelta(days=8)
    vis.photo_captured_at = old_ts
    vis.photo_expires_at = old_ts + timedelta(days=7)
    db_session.commit()

    clean_a = client.post("/api/v1/privacy/retention/cleanup", headers=headers).json()
    assert clean_a["cleanup"]["deleted_photos"] == 1
    assert clean_a["cleanup"]["deleted_embeddings"] == 0

    # Returning visitor under Mode A IS recognized with same Visitor ID
    det2 = client.post(
        "/api/v1/recognition/process-frame-events",
        headers={"X-Device-Token": cam_token},
        json={
            "device_code": cam_code,
            "detections": [
                {
                    "external_event_id": "MODEA-EVT-2",
                    "track_id": "TRK-MA2",
                    "direction": "entry",
                    "consent_biometric": True,
                    "embedding_vector": _vec(6),
                }
            ],
        },
    )
    assert det2.status_code == 200
    assert det2.json()["results"][0]["visitor_code"] == vis_code
    assert det2.json()["results"][0]["outcome"] == "matched_visitor"
    assert det2.json()["results"][0]["is_returning"] is True

    # Account-level data deletion wipes remaining embeddings and any vault files
    acct_del = client.delete("/api/v1/privacy/account-data", headers=headers)
    assert acct_del.status_code == 200
    assert acct_del.json()["deleted_embeddings"] >= 1
    assert db_session.query(FaceEmbedding).filter(FaceEmbedding.account_id == vis.account_id).count() == 0
    assert list(vault_dir.rglob("*.enc")) == []
