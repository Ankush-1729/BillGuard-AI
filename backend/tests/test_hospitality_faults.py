from datetime import datetime, timedelta, timezone
import numpy as np
from tests.auth_helpers import register_and_approve_customer


def _setup_hotel_tenant(client, email: str, company: str):
    reg = register_and_approve_customer(
        client,
        full_name="Hotel Owner",
        email=email,
        password="Password123!",
        company_name=company,
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": f"{company} Suites",
            "industry": "Hotel",
            "city": "Pune",
            "address": "Koregaon Park",
            "timezone": "Asia/Kolkata",
        },
    ).json()

    cam_rec = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Reception Cam",
            "kind": "camera",
            "device_type": "IP Camera",
            "zone": "Reception",
        },
    ).json()["device"]

    cam_cor = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Corridor Cam",
            "kind": "camera",
            "device_type": "IP Camera",
            "zone": "Corridor",
        },
    ).json()["device"]

    cam_sec = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Service Corridor Cam",
            "kind": "camera",
            "device_type": "IP Camera",
            "zone": "Service Corridor",
        },
    ).json()["device"]

    return headers, loc["id"], cam_rec, cam_cor, cam_sec


def test_all_four_hospitality_cases_clips_and_isolation(client, monkeypatch, tmp_path):
    from app.services import hospitality_service

    monkeypatch.setattr(hospitality_service, "STORAGE_BASE_DIR", tmp_path)

    headers_a, loc_id, cam_rec, cam_cor, cam_sec = _setup_hotel_tenant(
        client, "hotelA@example.com", "Alpha Hospitality"
    )
    headers_b, _, _, _, _ = _setup_hotel_tenant(
        client, "hotelB@example.com", "Beta Hospitality"
    )

    # Create Rooms 205 (Standard Rs.2000) & 305 (Premium Rs.5000) & 204 (Standard Rs.2000)
    r205 = client.post(
        "/api/v1/hospitality/rooms",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "room_number": "205",
            "room_tier": "Standard",
            "expected_nightly_rate": 2000,
            "corridor_camera_id": cam_cor["camera_id"],
            "reception_camera_id": cam_rec["camera_id"],
        },
    ).json()
    r305 = client.post(
        "/api/v1/hospitality/rooms",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "room_number": "305",
            "room_tier": "Premium",
            "expected_nightly_rate": 5000,
            "corridor_camera_id": cam_cor["camera_id"],
            "reception_camera_id": cam_rec["camera_id"],
        },
    ).json()
    r204 = client.post(
        "/api/v1/hospitality/rooms",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "room_number": "204",
            "room_tier": "Standard",
            "expected_nightly_rate": 2000,
            "corridor_camera_id": cam_cor["camera_id"],
            "reception_camera_id": cam_rec["camera_id"],
        },
    ).json()

    # Configure restricted zone rule for cam_sec
    rule = client.post(
        "/api/v1/hospitality/zone-rules",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_sec["camera_id"],
            "zone_name": "Service Corridor (Staff Only)",
            "zone_type": "restricted_staff_only",
            "alert_on_non_staff": True,
        },
    )
    assert rule.status_code == 201

    now = datetime.now(timezone.utc)

    # CASE 1: Room 205 booked for 2 days, CCTV observes 5-day span
    in_5d = now - timedelta(days=5)
    b1 = client.post(
        "/api/v1/hospitality/bookings",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "room_id": r205["id"],
            "guest_label": "Guest Case 1",
            "booked_tier": "Standard",
            "logged_nightly_rate": 2000,
            "logged_total_amount": 4000,
            "payment_mode": "Cash",
            "check_in_at": in_5d.isoformat(),
            "check_out_at": (in_5d + timedelta(days=2)).isoformat(),
            "logged_days": 2,
        },
    )
    assert b1.status_code == 201

    client.post(
        "/api/v1/hospitality/activity",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_rec["camera_id"],
            "room_id": r205["id"],
            "activity_type": "reception_checkin",
            "person_classification": "visitor",
            "occurred_at": in_5d.isoformat(),
        },
    )
    client.post(
        "/api/v1/hospitality/activity",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_cor["camera_id"],
            "room_id": r205["id"],
            "activity_type": "reception_checkout",
            "person_classification": "visitor",
            "occurred_at": now.isoformat(),
        },
    )

    # CASE 2: Room 305 (Premium Rs.5000) logged as Standard Rs.2000
    b2 = client.post(
        "/api/v1/hospitality/bookings",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "room_id": r305["id"],
            "guest_label": "Guest Case 2",
            "booked_tier": "Standard",
            "logged_nightly_rate": 2000,
            "logged_total_amount": 2000,
            "payment_mode": "Cash",
            "check_in_at": (now - timedelta(hours=3)).isoformat(),
            "check_out_at": (now + timedelta(days=1)).isoformat(),
            "logged_days": 1,
        },
    )
    assert b2.status_code == 201

    # CASE 3: Room 204 unregistered key handover + room entry (no booking)
    client.post(
        "/api/v1/hospitality/activity",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_rec["camera_id"],
            "room_id": r204["id"],
            "activity_type": "key_handover",
            "person_classification": "visitor",
            "occurred_at": (now - timedelta(minutes=20)).isoformat(),
        },
    )
    client.post(
        "/api/v1/hospitality/activity",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_cor["camera_id"],
            "room_id": r204["id"],
            "activity_type": "room_entry",
            "person_classification": "visitor",
            "occurred_at": (now - timedelta(minutes=18)).isoformat(),
        },
    )

    # CASE 4: Restricted area — staff must NOT trigger intrusion, visitor MUST trigger intrusion
    staff_act = client.post(
        "/api/v1/hospitality/activity",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_sec["camera_id"],
            "activity_type": "room_entry",
            "person_classification": "staff",
            "occurred_at": (now - timedelta(minutes=10)).isoformat(),
        },
    ).json()
    assert staff_act["activity_type"] == "room_entry"

    intruder_act = client.post(
        "/api/v1/hospitality/activity",
        headers=headers_a,
        json={
            "location_id": loc_id,
            "camera_id": cam_sec["camera_id"],
            "activity_type": "room_entry",
            "person_classification": "visitor",
            "track_id": "INTR-04",
            "occurred_at": (now - timedelta(minutes=5)).isoformat(),
        },
    ).json()
    assert intruder_act["activity_type"] == "restricted_intrusion"
    assert intruder_act["clip_id"] is not None

    # Verify all 4 alert types and exact amounts
    alerts = client.get("/api/v1/hospitality/alerts", headers=headers_a).json()
    by_type = {a["case_type"]: a for a in alerts}
    assert set(by_type.keys()) == {
        "stay_duration_mismatch",
        "price_tier_mismatch",
        "unregistered_guest",
        "restricted_intrusion",
    }

    assert by_type["stay_duration_mismatch"]["observed_days"] == 5
    assert by_type["stay_duration_mismatch"]["logged_days"] == 2
    assert by_type["stay_duration_mismatch"]["unaccounted_amount"] == 6000.0

    assert by_type["price_tier_mismatch"]["expected_amount"] == 5000.0
    assert by_type["price_tier_mismatch"]["logged_amount"] == 2000.0
    assert by_type["price_tier_mismatch"]["unaccounted_amount"] == 3000.0

    assert by_type["unregistered_guest"]["room_number"] == "204"
    assert len(by_type["unregistered_guest"]["clips"]) >= 2

    intrusion_alert = by_type["restricted_intrusion"]
    assert len(intrusion_alert["clips"]) == 1
    clip = intrusion_alert["clips"][0]

    # Verify clip thumbnail, frames metadata, and MP4 download
    thumb = client.get(clip["thumbnail_url"], headers=headers_a)
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"

    video = client.get(clip["video_url"], headers=headers_a)
    assert video.status_code == 200
    assert len(video.content) > 500

    # Verify multi-tenant isolation (Tenant B cannot view Tenant A's alerts or clips)
    assert client.get("/api/v1/hospitality/alerts", headers=headers_b).json() == []
    assert client.get(clip["video_url"], headers=headers_b).status_code == 404

    # Verify summary & resolution flow
    summary = client.get("/api/v1/hospitality/summary", headers=headers_a).json()
    assert summary["open_alerts"] == 4
    assert summary["total_unaccounted_amount"] == 11000.0

    resolved = client.patch(
        f"/api/v1/hospitality/alerts/{intrusion_alert['id']}",
        headers=headers_a,
        json={"status": "resolved", "resolution_note": "Security dispatched"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"


def test_hardware_zone_activity_and_simulate_cases(client, monkeypatch, tmp_path):
    from app.services import hospitality_service

    monkeypatch.setattr(hospitality_service, "STORAGE_BASE_DIR", tmp_path)

    reg = register_and_approve_customer(
        client,
        full_name="Sim Owner",
        email="simowner@example.com",
        password="Password123!",
        company_name="Sim Suites",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Sim Hotel",
            "industry": "Hotel",
            "city": "Mumbai",
            "address": "Bandra West",
            "timezone": "Asia/Kolkata",
        },
    ).json()

    dev_reg = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Restricted Corridor Pi",
            "kind": "camera",
            "device_type": "IP Camera",
            "zone": "Staff Only",
        },
    ).json()
    dev_code = dev_reg["device"]["device_code"]
    dev_token = dev_reg["device_token"]
    cam_id = dev_reg["device"]["camera_id"]

    client.post(
        "/api/v1/hospitality/zone-rules",
        headers=headers,
        json={
            "location_id": loc["id"],
            "camera_id": cam_id,
            "zone_name": "Back Office Vault",
            "zone_type": "restricted_staff_only",
            "alert_on_non_staff": True,
        },
    )

    hw_res = client.post(
        "/api/v1/hospitality/hardware/activity",
        headers={"X-Device-Token": dev_token},
        json={
            "device_code": dev_code,
            "location_id": loc["id"],
            "activity_type": "room_entry",
            "person_classification": "visitor",
            "track_id": "EDGE-99",
        },
    )
    assert hw_res.status_code == 200
    assert hw_res.json()["alerts_count"] == 1

    for ctype in (
        "stay_duration_mismatch",
        "price_tier_mismatch",
        "unregistered_guest",
        "restricted_intrusion",
    ):
        sim = client.post(
            "/api/v1/hospitality/simulate-case",
            headers=headers,
            json={"case_type": ctype, "location_id": loc["id"]},
        )
        assert sim.status_code == 200, f"{ctype}: {sim.status_code} {sim.text}"
        assert sim.json()["case_type"] == ctype
        assert len(sim.json()["clips"]) >= 1

