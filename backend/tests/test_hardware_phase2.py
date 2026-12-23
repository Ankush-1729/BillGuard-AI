from tests.auth_helpers import register_and_approve_customer


def _setup_pi_workspace(client):
    reg = register_and_approve_customer(
        client,
        full_name="Pi Telemetry Owner",
        email="pi.telemetry@example.com",
        password="Password123!",
        company_name="Smart Mall Ops",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc1 = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "North Atrium",
            "city": "Pune",
            "address": "FC Road",
            "timezone": "Asia/Kolkata",
        },
    ).json()
    loc2 = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "South Wing",
            "city": "Pune",
            "address": "MG Road",
            "timezone": "Asia/Kolkata",
        },
    ).json()

    reg_pi = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc1["id"],
            "name": "Atrium Pi 5 Node",
            "kind": "raspberry_pi",
            "device_type": "Raspberry Pi 5 (8GB) + Hailo-8L",
            "hardware_model": "Raspberry Pi 5 (8GB) + Hailo-8L",
            "zone": "Main Entrance",
        },
    ).json()
    act = client.post(
        "/api/v1/devices/activate",
        json={
            "device_code": reg_pi["device"]["device_code"],
            "registration_code": reg_pi["registration_code"],
        },
    )
    assert act.status_code == 200
    pi_token = act.json()["device_token"]
    dev_code = act.json()["device"]["device_code"]
    return headers, loc1["id"], loc2["id"], dev_code, pi_token


def test_hardware_telemetry_dedup_occupancy_reconciliation_and_health(client):
    headers, loc1_id, loc2_id, dev_code, pi_token = _setup_pi_workspace(client)
    pi_headers = {"X-Device-Token": pi_token}

    # Cross-location spoofing blocked (403)
    cross = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=pi_headers,
        json={
            "device_id": dev_code,
            "location_id": loc2_id,
            "event_id": "EVT-CROSS-1",
        },
    )
    assert cross.status_code == 403

    # Health & heartbeat reports
    hb = client.post(
        "/api/v1/hardware/camera/heartbeat",
        headers=pi_headers,
        json={"device_id": dev_code, "status": "Online", "ai_fps": 28.4, "hailo_status": "Active"},
    )
    assert hb.status_code == 200

    hlth = client.post(
        "/api/v1/hardware/health",
        headers=pi_headers,
        json={
            "device_id": dev_code,
            "status": "Online",
            "cpu_temp_c": 56.2,
            "cpu_usage_pct": 41.5,
            "ram_usage_pct": 48.0,
            "ai_fps": 29.1,
            "camera_connected": True,
            "hailo_status": "Active",
        },
    )
    assert hlth.status_code == 200

    # Visitor entry + deduplication check
    v1 = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=pi_headers,
        json={
            "device_id": dev_code,
            "event_id": "PI-EVT-001",
            "pseudonymous_visitor_id": "VIS-PI-001",
            "consent_granted": True,
            "confidence": 0.91,
        },
    )
    assert v1.status_code == 200
    assert v1.json()["inserted"] is True
    assert v1.json()["reconciled_occupancy"]["visitor_occupancy"] == 1

    # Duplicate event_id skipped without double-counting occupancy
    v1_dup = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=pi_headers,
        json={
            "device_id": dev_code,
            "event_id": "PI-EVT-001",
            "pseudonymous_visitor_id": "VIS-PI-001",
            "consent_granted": True,
        },
    )
    assert v1_dup.status_code == 200
    assert v1_dup.json()["duplicate"] is True
    assert v1_dup.json()["reconciled_occupancy"]["visitor_occupancy"] == 1

    # Anonymous non-consenting visitor entry counts occupancy without profiling
    v2_anon = client.post(
        "/api/v1/hardware/visitor/entry",
        headers=pi_headers,
        json={"device_id": dev_code, "event_id": "PI-EVT-002", "consent_granted": False},
    )
    assert v2_anon.status_code == 200
    assert v2_anon.json()["reconciled_occupancy"]["visitor_occupancy"] == 2

    # Staff entry updates staff_occupancy separately from visitor_occupancy
    stf = client.post(
        "/api/v1/hardware/staff/events",
        headers=pi_headers,
        json={
            "device_id": dev_code,
            "events": [
                {"event_id": "PI-STF-001", "staff_id": "STF-0001", "event_type": "staff_entry", "confidence": 0.94}
            ],
        },
    )
    assert stf.status_code == 200
    occ_after_staff = stf.json()["reconciled_occupancy"]
    assert occ_after_staff["visitor_occupancy"] == 2
    assert occ_after_staff["staff_occupancy"] == 1
    assert occ_after_staff["total_occupancy"] == 3

    # Visitor exit decrements visitor_occupancy cleanly
    v1_exit = client.post(
        "/api/v1/hardware/visitor/exit",
        headers=pi_headers,
        json={"device_id": dev_code, "event_id": "PI-EVT-003", "pseudonymous_visitor_id": "VIS-PI-001"},
    )
    assert v1_exit.status_code == 200
    assert v1_exit.json()["reconciled_occupancy"]["visitor_occupancy"] == 1
    assert v1_exit.json()["reconciled_occupancy"]["total_occupancy"] == 2

    # Dashboard live endpoints reflect live data honestly
    live = client.get("/api/v1/dashboard/live-occupancy", headers=headers).json()
    assert live["has_live_hardware"] is True
    assert live["data_mode"] == "live"
    assert live["visitor_occupancy"] == 1
    assert live["staff_occupancy"] == 1
    assert live["total_people_inside"] == 2

    vis_sum = client.get("/api/v1/dashboard/visitor-summary", headers=headers).json()
    assert vis_sum["is_demo_only"] is False
    assert vis_sum["unique_visitors"] == 1
    assert vis_sum["anonymous_non_consenting_events"] == 1

    dev_status = client.get("/api/v1/dashboard/device-status", headers=headers).json()
    assert dev_status["online_devices"] == 1
    assert dev_status["devices"][0]["health"]["cpu_temp_c"] == 56.2
    assert dev_status["devices"][0]["health"]["ai_fps"] == 29.1

    hlth_hist = client.get(f"/api/v1/hardware/health/{dev_code}", headers=headers)
    assert hlth_hist.status_code == 200
    assert hlth_hist.json()["latest"]["hailo_status"] == "Active"
