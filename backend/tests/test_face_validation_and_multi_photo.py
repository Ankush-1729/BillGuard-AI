import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np

from app.integrations.vision.face_detector import FaceDetector
from app.integrations.vision.face_recognizer import (
    SFACE_MODEL_NAME,
    SFACE_UNCERTAIN_FLOOR,
    SFACE_VISITOR_MATCH_THRESHOLD,
    FaceRecognizer,
    normalize_vector,
)
from app.integrations.vision.pipeline import VisionPipeline
from app.models import (
    AuditLog,
    Camera,
    ConsentRecord,
    Device,
    FaceEmbedding,
    FaceMatchEvent,
    PersonProfile,
    VisitorPhoto,
    VisitorProfile,
    VisitorVisit,
)
from app.security.encryption import encrypt_json
from app.services import retention_service

from tests.auth_helpers import register_and_approve_customer

ASSETS_DIR = Path(__file__).resolve().parents[1] / ".venv" / "Lib" / "site-packages" / "ultralytics" / "assets"
ZIDANE_PATH = ASSETS_DIR / "zidane.jpg"
BUS_PATH = ASSETS_DIR / "bus.jpg"


def _load_real_faces() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load real human face crops from bundled ultralytics assets without mocks."""
    zidane = cv2.imread(str(ZIDANE_PATH))
    assert zidane is not None, f"Missing sample asset at {ZIDANE_PATH}"
    det = FaceDetector()
    faces = [f for f in det.detect_faces_bgr(zidane) if f.is_usable]
    assert len(faces) >= 2
    x1, y1, x2, y2 = faces[0].bbox
    p1_crop = zidane[max(0, y1 - 20) : min(zidane.shape[0], y2 + 20), max(0, x1 - 20) : min(zidane.shape[1], x2 + 20)]
    bx1, by1, bx2, by2 = faces[1].bbox
    p2_crop = zidane[max(0, by1 - 20) : min(zidane.shape[0], by2 + 20), max(0, bx1 - 20) : min(zidane.shape[1], bx2 + 20)]
    return zidane, p1_crop, p2_crop


def _encode_b64(img: np.ndarray, quality: int = 90) -> str:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    assert ok
    return base64.b64encode(buf.tobytes()).decode("ascii")


def _setup_workspace(client, email: str):
    reg = register_and_approve_customer(
        client,
        full_name="Face Ops Admin",
        email=email,
        password="Password123!",
        company_name="FaceGuard Retail",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Main Entrance",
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
            "name": "Entry AI Camera",
            "kind": "camera",
            "zone": "Main Entrance",
        },
    ).json()
    act = client.post(
        "/api/v1/devices/activate",
        json={"device_code": cam["device"]["device_code"], "registration_code": cam["registration_code"]},
    )
    assert act.status_code == 200
    dev_code = act.json()["device"]["device_code"]
    dev_headers = {"X-Device-Token": act.json()["device_token"]}
    return headers, loc["id"], dev_code, dev_headers


def test_1_same_person_enters_ten_times_creates_one_visitor_and_ten_photos(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_10x"))
    headers, loc_id, dev_code, dev_headers = _setup_workspace(client, "ten.times@example.com")
    _, p1_crop, _ = _load_real_faces()

    visitor_codes = []
    for idx in range(10):
        # Slight realistic variation per visit (mild brightness/contrast jitter)
        alpha = 0.94 + (idx % 5) * 0.03
        beta = (idx % 3 - 1) * 6
        variant = np.clip(p1_crop.astype(np.float32) * alpha + beta, 0, 255).astype(np.uint8)
        res = client.post(
            "/api/v1/hardware/visitor/entry",
            headers=dev_headers,
            json={
                "device_id": dev_code,
                "location_id": loc_id,
                "event_id": f"TEN-E-{idx}",
                "track_id": f"TRK-{idx}",
                "pseudonymous_visitor_id": f"VIS-SESSION-{idx}",
                "visit_session_id": f"SES-{idx}",
                "consent_granted": True,
                "face_image_b64": _encode_b64(variant),
            },
        )
        assert res.status_code == 200
        body = res.json()
        visitor_codes.append(body["visitor_code"])
        if idx == 0:
            assert body["match_outcome"] == "new_visitor"
        else:
            assert body["match_outcome"] == "matched_visitor"
            assert body["is_returning"] is True
            assert body["visit_count"] == idx + 1

    # Exactly ONE permanent Visitor ID across all 10 entries
    assert len(set(visitor_codes)) == 1
    vis_code = visitor_codes[0]
    assert db_session.query(VisitorProfile).count() == 1
    assert db_session.query(VisitorVisit).count() == 10
    assert db_session.query(VisitorPhoto).count() == 10

    photos_res = client.get(f"/api/v1/recognition/visitors/{vis_code}/photos", headers=headers)
    assert photos_res.status_code == 200
    assert photos_res.json()["total_photo_records"] == 10
    assert photos_res.json()["visit_count"] == 10
    first_pid = photos_res.json()["photos"][0]["id"]
    assert client.get(f"/api/v1/recognition/visitors/{vis_code}/photos/{first_pid}", headers=headers).status_code == 200


def test_2_different_person_enters_creates_distinct_visitor_id(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_diff"))
    _, loc_id, dev_code, dev_headers = _setup_workspace(client, "diff.person@example.com")
    _, p1_crop, p2_crop = _load_real_faces()

    r1 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "DIFF-1",
            "track_id": "TRK-1",
            "consent_granted": True,
            "face_image_b64": _encode_b64(p1_crop),
        },
    ).json()
    r2 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "DIFF-2",
            "track_id": "TRK-2",
            "consent_granted": True,
            "face_image_b64": _encode_b64(p2_crop),
        },
    ).json()
    assert r1["visitor_code"] != r2["visitor_code"]
    assert r2["match_outcome"] == "new_visitor"
    assert db_session.query(VisitorProfile).count() == 2


def test_3_same_person_under_different_lighting_matches_and_logs_confidence(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_lit"))
    _, loc_id, dev_code, dev_headers = _setup_workspace(client, "lighting@example.com")
    _, p1_crop, _ = _load_real_faces()

    base = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "LIT-BASE",
            "track_id": "TRK-L0",
            "consent_granted": True,
            "face_image_b64": _encode_b64(p1_crop),
        },
    ).json()
    vis_code = base["visitor_code"]

    lighting_variants = [
        ("dark", np.clip(p1_crop.astype(np.float32) * 0.55 - 35, 0, 255).astype(np.uint8)),
        ("bright", np.clip(p1_crop.astype(np.float32) * 1.35 + 35, 0, 255).astype(np.uint8)),
        ("dim", np.clip(p1_crop.astype(np.float32) * 0.85 + 10, 0, 255).astype(np.uint8)),
    ]
    for idx, (label, var_img) in enumerate(lighting_variants, start=1):
        res = client.post(
            "/api/v1/hardware/visitor/entry",
            headers=dev_headers,
            json={
                "device_id": dev_code,
                "location_id": loc_id,
                "event_id": f"LIT-{label}",
                "track_id": f"TRK-L{idx}",
                "consent_granted": True,
                "face_image_b64": _encode_b64(var_img),
            },
        ).json()
        assert res["visitor_code"] == vis_code, f"Failed lighting match on {label}: {res}"
        assert res["match_outcome"] == "matched_visitor"
        assert res["match_confidence"] >= SFACE_VISITOR_MATCH_THRESHOLD

    assert db_session.query(VisitorProfile).count() == 1
    assert db_session.query(VisitorPhoto).count() == 4


def test_4_object_or_poster_or_screen_spoof_creates_no_visitor_identity(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_spoof"))
    _, loc_id, dev_code, dev_headers = _setup_workspace(client, "spoof.guard@example.com")

    # (a) Non-face object (crop bus wheel/body with no human face)
    bus = cv2.imread(str(BUS_PATH))
    assert bus is not None
    object_crop = bus[500:800, 300:700]
    r_obj = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "OBJ-1",
            "track_id": "TRK-OBJ",
            "consent_granted": True,
            "face_image_b64": _encode_b64(object_crop),
        },
    ).json()
    assert r_obj["visitor_code"] is None
    assert r_obj["match_outcome"] == "rejected_invalid_face"
    assert r_obj["photo_status"] == "none"

    # (b) Screen / photograph spoof: face placed inside a high-contrast rectangular bezel with periodic screen grid lines
    _, p1_crop, _ = _load_real_faces()
    screen_canvas = np.full((p1_crop.shape[0] + 120, p1_crop.shape[1] + 120, 3), 245, dtype=np.uint8)
    screen_canvas[60 : 60 + p1_crop.shape[0], 60 : 60 + p1_crop.shape[1]] = p1_crop
    # Add periodic pixel-grid moire + sharp tablet bezel lines around the face
    screen_canvas[::3, :, :] = np.clip(screen_canvas[::3, :, :].astype(np.int16) - 45, 0, 255).astype(np.uint8)
    cv2.rectangle(screen_canvas, (35, 35), (screen_canvas.shape[1] - 35, screen_canvas.shape[0] - 35), (15, 15, 15), 6)

    r_spoof = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "SPOOF-1",
            "track_id": "TRK-SPOOF",
            "consent_granted": True,
            "face_image_b64": _encode_b64(screen_canvas),
        },
    ).json()
    assert r_spoof["visitor_code"] is None
    assert r_spoof["match_outcome"] in ("rejected_spoof", "rejected_invalid_face")
    assert db_session.query(VisitorProfile).count() == 0
    assert db_session.query(VisitorPhoto).count() == 0
    assert db_session.query(FaceMatchEvent).filter(FaceMatchEvent.verification_status == "rejected").count() == 2


def test_5_no_clear_face_blurry_tiny_or_occluded_rejected(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_blur"))
    _, loc_id, dev_code, dev_headers = _setup_workspace(client, "quality.guard@example.com")
    _, p1_crop, _ = _load_real_faces()

    # Blurry face
    blurry = cv2.GaussianBlur(p1_crop, (35, 35), 10.0)
    # Extremely small face (22x22 px)
    tiny = cv2.resize(p1_crop, (22, 22), interpolation=cv2.INTER_AREA)
    # Heavily occluded face (cover eyes & nose with dark mask/bar)
    occluded = p1_crop.copy()
    oh, ow = occluded.shape[:2]
    cv2.rectangle(occluded, (int(ow * 0.1), int(oh * 0.25)), (int(ow * 0.9), int(oh * 0.65)), (10, 10, 10), -1)

    for idx, bad_img in enumerate((blurry, tiny, occluded)):
        res = client.post(
            "/api/v1/hardware/visitor/entry",
            headers=dev_headers,
            json={
                "device_id": dev_code,
                "location_id": loc_id,
                "event_id": f"BAD-{idx}",
                "track_id": f"TRK-BAD-{idx}",
                "consent_granted": True,
                "face_image_b64": _encode_b64(bad_img),
            },
        ).json()
        assert res["visitor_code"] is None
        assert res["photo_status"] == "none"

    assert db_session.query(VisitorProfile).count() == 0
    assert db_session.query(FaceEmbedding).count() == 0


def test_6_two_people_in_one_frame_processed_separately(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_multi"))
    _, loc_id, dev_code, _ = _setup_workspace(client, "multi.face@example.com")
    zidane, _, _ = _load_real_faces()

    device = db_session.query(Device).filter(Device.device_code == dev_code).first()
    camera = db_session.query(Camera).filter(Camera.device_id == device.id).first()

    outcomes = VisionPipeline().process_frame_bgr(
        db_session,
        device=device,
        camera=camera,
        frame=zidane,
        direction="entry",
        consent_biometric=True,
    )
    assert len(outcomes) == 2
    codes = {o["visitor_code"] for o in outcomes}
    assert len(codes) == 2
    assert db_session.query(VisitorProfile).count() == 2
    assert db_session.query(VisitorPhoto).count() == 2
    assert db_session.query(VisitorVisit).count() == 2


def test_7_similar_looking_people_held_pending_and_admin_merge_split_workflow(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(tmp_path / "vault_ambig"))
    headers, loc_id, dev_code, dev_headers = _setup_workspace(client, "ambig.admin@example.com")
    _, p1_crop, p2_crop = _load_real_faces()

    # Enroll Visitor A
    r1 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "AMB-1",
            "track_id": "TRK-A",
            "consent_granted": True,
            "face_image_b64": _encode_b64(p1_crop),
        },
    ).json()
    vis_a = r1["visitor_code"]

    # Create a controlled uncertain probe embedding in [SFACE_UNCERTAIN_FLOOR, SFACE_VISITOR_MATCH_THRESHOLD)
    # by blending Person 1's SFace embedding with an orthogonal vector so cosine similarity ~ 0.36
    rec = FaceRecognizer()
    v1, _ = rec.embedding_with_meta_from_bytes(base64.b64decode(_encode_b64(p1_crop)))
    v2, _ = rec.embedding_with_meta_from_bytes(base64.b64decode(_encode_b64(p2_crop)))
    # Construct unit vector with similarity ~ 0.36 to v1 (uncertain band: 0.30 <= 0.36 < 0.42)
    v_ambig = normalize_vector([0.36 * a + 0.93 * b for a, b in zip(v1, v2)])

    device = db_session.query(Device).filter(Device.device_code == dev_code).first()
    camera = db_session.query(Camera).filter(Camera.device_id == device.id).first()
    from app.integrations.vision.event_manager import EntryExitEventManager

    pend_outcome = EntryExitEventManager().process_detection(
        db_session,
        device=device,
        camera=camera,
        external_event_id="AMB-UNCERTAIN",
        track_id="TRK-AMB",
        direction="entry",
        consent_biometric=True,
        face_image_b64=_encode_b64(p2_crop),
        embedding_vector=v_ambig,
        probe_model_name=SFACE_MODEL_NAME,
        quality_score=0.9,
    )
    db_session.commit()

    # Must NOT force-merge into VIS-0001 and must NOT create a duplicate VisitorProfile
    assert pend_outcome["outcome"] == "pending_verification"
    assert pend_outcome["candidate_visitor_code"] == vis_a
    assert SFACE_UNCERTAIN_FLOOR <= pend_outcome["confidence"] < SFACE_VISITOR_MATCH_THRESHOLD
    assert db_session.query(VisitorProfile).count() == 1

    # Admin lists pending verification events and inspects probe photo
    pend_list = client.get("/api/v1/recognition/match-events?verification_status=pending_verification", headers=headers).json()
    assert len(pend_list) == 1
    ev_id = pend_list[0]["id"]
    assert pend_list[0]["has_probe_photo"] is True
    assert client.get(f"/api/v1/recognition/match-events/{ev_id}/probe-photo", headers=headers).status_code == 200

    # Admin resolves by creating a distinct Visitor ID (not merging two people)
    res_new = client.post(
        f"/api/v1/recognition/match-events/{ev_id}/resolve",
        headers=headers,
        json={"action": "create_new", "notes": "Confirmed distinct twin/similar visitor"},
    )
    assert res_new.status_code == 200
    vis_b = res_new.json()["visitor_code"]
    assert vis_b != vis_a
    assert db_session.query(VisitorProfile).count() == 2

    # Admin Merge & Split workflow with AuditLog preservation
    # First add a second visit to vis_b, then merge vis_b into vis_a, then split one visit back out
    merge_res = client.post(
        "/api/v1/recognition/visitors/merge",
        headers=headers,
        json={"source_visitor_code": vis_b, "target_visitor_code": vis_a, "reason": "Test admin merge"},
    )
    assert merge_res.status_code == 200
    assert merge_res.json()["target_visit_count"] == 2

    visits_a = db_session.query(VisitorVisit).join(VisitorProfile).filter(VisitorProfile.visitor_code == vis_a).all()
    assert len(visits_a) == 2

    split_res = client.post(
        f"/api/v1/recognition/visitors/{vis_a}/split",
        headers=headers,
        json={"visit_ids": [visits_a[-1].id], "reason": "Test admin split correction"},
    )
    assert split_res.status_code == 200
    assert split_res.json()["source_visit_count"] == 1
    assert split_res.json()["new_visit_count"] == 1

    merge_audit = db_session.query(AuditLog).filter(AuditLog.action == "recognition.identity_merge").first()
    split_audit = db_session.query(AuditLog).filter(AuditLog.action == "recognition.identity_split").first()
    assert merge_audit is not None
    assert split_audit is not None


def test_8_person_returns_after_several_days_reuses_id_when_embedding_retained(client, db_session, tmp_path, monkeypatch):
    vault_dir = tmp_path / "vault_days"
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(vault_dir))
    headers, loc_id, dev_code, dev_headers = _setup_workspace(client, "returning.days@example.com")
    _, p1_crop, _ = _load_real_faces()

    # Enable Mode A (authorized persistent biometric embeddings beyond 7 days, while photos still purge at 7 days)
    pol_upd = client.put(
        "/api/v1/privacy/retention-policy",
        headers=headers,
        json={
            "embedding_retention_mode": "mode_a",
            "biometric_policy_authorized": True,
            "accept_privacy_notice": True,
            "privacy_notice_version": "v2.0",
        },
    )
    assert pol_upd.status_code == 200

    e1 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "DAYS-1",
            "track_id": "TRK-D1",
            "consent_granted": True,
            "face_image_b64": _encode_b64(p1_crop),
        },
    ).json()
    vis_code = e1["visitor_code"]

    # Backdate initial photo to 10 days ago and run cleanup -> photo deleted, embedding retained
    old_ts = datetime.now(timezone.utc) - timedelta(days=10)
    db_session.query(VisitorPhoto).update({"captured_at": old_ts, "expires_at": old_ts + timedelta(days=7)})
    db_session.query(VisitorProfile).update({"photo_captured_at": old_ts, "photo_expires_at": old_ts + timedelta(days=7)})
    db_session.commit()

    cleanup = retention_service.run_retention_cleanup(db_session, vault_dir=vault_dir)
    assert cleanup["deleted_photos"] == 1
    assert cleanup["deleted_embeddings"] == 0

    # Visitor returns 10 days later -> reuses VIS-0001!
    e2 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc_id,
            "event_id": "DAYS-2",
            "track_id": "TRK-D2",
            "consent_granted": True,
            "face_image_b64": _encode_b64(p1_crop),
        },
    ).json()
    assert e2["visitor_code"] == vis_code
    assert e2["match_outcome"] == "matched_visitor"
    assert e2["is_returning"] is True
    assert e2["visit_count"] == 2


def test_9_photos_older_than_seven_days_deleted_regardless_of_count_on_visitor(client, db_session, tmp_path, monkeypatch):
    vault_dir = tmp_path / "vault_multi_exp"
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(vault_dir))
    headers, loc_id, dev_code, dev_headers = _setup_workspace(client, "multi.expiry@example.com")
    _, p1_crop, _ = _load_real_faces()

    # Same visitor enters 4 times -> 4 photos stored under one VIS-0001
    vis_code = None
    for i in range(4):
        res = client.post(
            "/api/v1/hardware/visitor/entry",
            headers=dev_headers,
            json={
                "device_id": dev_code,
                "location_id": loc_id,
                "event_id": f"MEXP-{i}",
                "track_id": f"TRK-M{i}",
                "consent_granted": True,
                "face_image_b64": _encode_b64(p1_crop),
            },
        ).json()
        vis_code = res["visitor_code"]

    photos = db_session.query(VisitorPhoto).order_by(VisitorPhoto.id.asc()).all()
    assert len(photos) == 4
    expired_refs = [photos[0].photo_storage_ref, photos[1].photo_storage_ref]
    fresh_refs = [photos[2].photo_storage_ref, photos[3].photo_storage_ref]

    # Age the first 2 photos past 7 days, keep the newer 2 fresh
    old_ts = datetime.now(timezone.utc) - timedelta(days=9)
    for p in photos[:2]:
        p.captured_at = old_ts
        p.expires_at = old_ts + timedelta(days=7)
    db_session.commit()

    clean_res = client.post("/api/v1/privacy/retention/cleanup", headers=headers)
    assert clean_res.status_code == 200
    assert clean_res.json()["cleanup"]["deleted_photos"] == 2

    for ref in expired_refs:
        assert not (vault_dir / ref).exists()
    for ref in fresh_refs:
        assert (vault_dir / ref).exists()

    vis_photos_api = client.get(f"/api/v1/recognition/visitors/{vis_code}/photos", headers=headers).json()
    statuses = [p["status"] for p in vis_photos_api["photos"]]
    assert statuses.count("deleted") == 2
    assert statuses.count("active") == 2

    # Now age the remaining 2 photos past 7 days -> all 4 photos deleted
    for p in db_session.query(VisitorPhoto).filter(VisitorPhoto.status == "active").all():
        p.captured_at = old_ts
        p.expires_at = old_ts + timedelta(days=7)
    db_session.commit()

    clean_res2 = client.post("/api/v1/privacy/retention/cleanup", headers=headers)
    assert clean_res2.status_code == 200
    assert clean_res2.json()["cleanup"]["deleted_photos"] == 2
    for ref in fresh_refs:
        assert not (vault_dir / ref).exists()

    db_session.expire_all()
    vp = db_session.query(VisitorProfile).filter(VisitorProfile.visitor_code == vis_code).first()
    assert vp.photo_status == "deleted"
    assert vp.photo_storage_ref is None
