import base64

import cv2
import numpy as np

from app.integrations.vision.face_detector import FaceDetector
from app.models import VisitorProfile, VisitorVisit
from tests.auth_helpers import register_and_approve_customer


def _make_person_jpeg_b64(seed: int, brightness_shift: int = 0) -> tuple[bytes, str]:
    """Generate a synthetic 120x180 full-body BGR JPEG with distinct face/head & clothing regions."""
    img = np.zeros((180, 120, 3), dtype=np.uint8)
    if seed == 1:
        img[:, :] = (40, 50, 60)
        img[85:175, 20:100] = (180, 80, 40)  # Blue-ish jacket
        cv2.circle(img, (60, 44), 24, (140, 175, 215), -1)  # Head inside y=16..72, x=32..88
        cv2.circle(img, (51, 39), 4, (30, 30, 30), -1)
        cv2.circle(img, (69, 39), 4, (30, 30, 30), -1)
        cv2.rectangle(img, (52, 53), (68, 57), (70, 70, 140), -1)
    elif seed == 2:
        img[:, :] = (210, 220, 215)
        img[80:175, 15:105] = (30, 165, 55)  # Green shirt
        cv2.ellipse(img, (60, 44), (20, 24), 0, 0, 360, (105, 125, 165), -1)
        cv2.line(img, (45, 36), (75, 36), (20, 20, 20), 3)
    else:
        # Plain torso / wall crop with NO face
        img[:, :] = (90, 95, 100)
        img[20:160, 20:100] = (60, 70, 130)

    if brightness_shift != 0:
        img = np.clip(img.astype(np.int16) + brightness_shift, 0, 255).astype(np.uint8)

    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    assert ok
    raw = buf.tobytes()
    return raw, base64.b64encode(raw).decode("ascii")


def test_non_face_image_is_not_saved(client, tmp_path, monkeypatch):
    vault_dir = tmp_path / "nonface_vault"
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(vault_dir))

    reg = register_and_approve_customer(
        client,
        full_name="Face Only Owner",
        email="faceonly.owner@example.com",
        password="Password123!",
        company_name="FaceOnly Retail",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"organization_id": orgs[0]["id"], "name": "Gate", "city": "Bengaluru", "address": "MG Rd"},
    ).json()
    cam = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={"location_id": loc["id"], "name": "Cam 1", "kind": "laptop_webcam", "zone": "Door"},
    ).json()
    act = client.post(
        "/api/v1/devices/activate",
        json={"device_code": cam["device"]["device_code"], "registration_code": cam["registration_code"]},
    ).json()
    dev_code = act["device"]["device_code"]
    dev_headers = {"X-Device-Token": act["device_token"]}

    _, non_face_b64 = _make_person_jpeg_b64(seed=99)
    res = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "NF-E1",
            "track_id": "TRK-NF",
            "pseudonymous_visitor_id": "VIS-NF-1",
            "consent_granted": True,
            "face_image_b64": non_face_b64,
        },
    )
    assert res.status_code == 200
    assert res.json()["photo_status"] == "none"
    assert res.json()["visitor_code"] is None
    assert client.get("/api/v1/recognition/visitors/VIS-NF-1/photo", headers=headers).status_code == 404

    # Create a visitor via hardware telemetry (no image) and verify direct non-face upload returns 400
    client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "NF-E2",
            "track_id": "TRK-NF2",
            "pseudonymous_visitor_id": "VIS-NF-2",
            "consent_granted": True,
        },
    )
    up = client.post(
        "/api/v1/recognition/visitors/VIS-NF-2/photo",
        headers=headers,
        json={"image_b64": non_face_b64, "consent_granted": True},
    )
    assert up.status_code == 400


def test_hardware_entry_saves_face_only_photo_and_rematches_returning_visitor(client, db_session, tmp_path, monkeypatch):
    from app.integrations.vision.face_detector import DetectedFace

    vault_dir = tmp_path / "rematch_vault"
    monkeypatch.setenv("BILLGUARD_VISITOR_PHOTO_DIR", str(vault_dir))
    # Simulate human face region located at (32, 16, 88, 72) inside 120x180 full-body crops
    monkeypatch.setattr(
        FaceDetector,
        "detect_faces_bgr",
        lambda self, img: [
            DetectedFace(
                bbox=(32, 16, 88, 72),
                raw_bbox=(36, 20, 48, 48),
                quality_score=0.92,
                liveness_score=0.95,
                liveness_passed=True,
                is_usable=True,
                detector_confidence=0.95,
            )
        ],
    )

    reg = register_and_approve_customer(
        client,
        full_name="Rematch Owner",
        email="rematch.owner@example.com",
        password="Password123!",
        company_name="Rematch Retail",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Entrance Gate",
            "city": "Bengaluru",
            "address": "MG Road",
            "timezone": "Asia/Kolkata",
        },
    ).json()

    cam = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Laptop Webcam",
            "kind": "laptop_webcam",
            "zone": "Main Door",
        },
    ).json()
    act = client.post(
        "/api/v1/devices/activate",
        json={"device_code": cam["device"]["device_code"], "registration_code": cam["registration_code"]},
    )
    assert act.status_code == 200
    dev_code = act.json()["device"]["device_code"]
    dev_headers = {"X-Device-Token": act.json()["device_token"]}

    _, jpg1_b64 = _make_person_jpeg_b64(seed=1, brightness_shift=0)
    _, jpg1_return_b64 = _make_person_jpeg_b64(seed=1, brightness_shift=14)
    _, jpg2_b64 = _make_person_jpeg_b64(seed=2, brightness_shift=0)

    # 1. Visitor 1 enters on session A -> crops 120x180 body down to ONLY 56x56 face and saves as VIS-0001
    e1 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "RM-E1",
            "track_id": "TRK-1",
            "pseudonymous_visitor_id": "VIS-S1-TRK-1",
            "visit_session_id": "SES-S1-1",
            "consent_granted": True,
            "confidence": 0.91,
            "face_image_b64": jpg1_b64,
        },
    )
    assert e1.status_code == 200
    b1 = e1.json()
    assert b1["match_outcome"] == "new_visitor"
    assert b1["is_returning"] is False
    assert b1["photo_status"] == "active"
    vis1_code = b1["visitor_code"]

    # Saved photo is cropped strictly to the 56x56 face region (NOT the 120x180 full body)
    photo_res = client.get(f"/api/v1/recognition/visitors/{vis1_code}/photo", headers=headers)
    assert photo_res.status_code == 200
    saved_img = cv2.imdecode(np.frombuffer(photo_res.content, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert saved_img is not None
    assert saved_img.shape[:2] == (56, 56)

    # Visitor 1 exits session A
    x1 = client.post(
        "/api/v1/hardware/visitor/exit",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "RM-X1",
            "track_id": "TRK-1",
            "pseudonymous_visitor_id": "VIS-S1-TRK-1",
            "visit_session_id": "SES-S1-1",
            "consent_granted": True,
        },
    )
    assert x1.status_code == 200
    assert x1.json()["visitor_code"] == vis1_code

    # 2. Same visitor returns on a completely new session/track ID with lighting variation -> MUST rematch vis1_code
    e2 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "RM-E2",
            "track_id": "TRK-9",
            "pseudonymous_visitor_id": "VIS-S2-TRK-9",
            "visit_session_id": "SES-S2-9",
            "consent_granted": True,
            "confidence": 0.89,
            "face_image_b64": jpg1_return_b64,
        },
    )
    assert e2.status_code == 200
    b2 = e2.json()
    assert b2["visitor_code"] == vis1_code
    assert b2["match_outcome"] == "matched_visitor"
    assert b2["is_returning"] is True
    assert b2["visit_count"] == 2

    # Exit on session B (using edge track ID) must resolve to vis1_code and close open visit
    x2 = client.post(
        "/api/v1/hardware/visitor/exit",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "RM-X2",
            "track_id": "TRK-9",
            "pseudonymous_visitor_id": "VIS-S2-TRK-9",
            "visit_session_id": "SES-S2-9",
            "consent_granted": True,
        },
    )
    assert x2.status_code == 200
    assert x2.json()["visitor_code"] == vis1_code

    vis1_row = db_session.query(VisitorProfile).filter(VisitorProfile.visitor_code == vis1_code).first()
    open_visits = (
        db_session.query(VisitorVisit)
        .filter(VisitorVisit.visitor_profile_id == vis1_row.id, VisitorVisit.exited_at.is_(None))
        .count()
    )
    assert open_visits == 0

    # 3. Different person enters -> creates a distinct visitor profile
    e3 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=dev_headers,
        json={
            "device_id": dev_code,
            "location_id": loc["id"],
            "event_id": "RM-E3",
            "track_id": "TRK-10",
            "pseudonymous_visitor_id": "VIS-S2-TRK-10",
            "visit_session_id": "SES-S2-10",
            "consent_granted": True,
            "confidence": 0.90,
            "face_image_b64": jpg2_b64,
        },
    )
    assert e3.status_code == 200
    b3 = e3.json()
    assert b3["visitor_code"] != vis1_code
    assert b3["match_outcome"] == "new_visitor"

    # 4. Manual rematch endpoint identifies visitor 1 from probe image
    rematch_res = client.post(
        "/api/v1/recognition/visitors/rematch",
        headers=headers,
        json={"image_b64": jpg1_return_b64},
    )
    assert rematch_res.status_code == 200
    rm_body = rematch_res.json()
    assert rm_body["matched"] is True
    assert rm_body["best_match"]["visitor_code"] == vis1_code
    assert rm_body["best_match"]["visit_count"] == 2
