from app.models import DeviceConnectionLog
from tests.auth_helpers import register_and_approve_customer


def _create_owner_and_location(client):
    reg = register_and_approve_customer(
        client,
        full_name="Hotel Hardware Owner",
        email="hotel.pi@example.com",
        password="Password123!",
        company_name="Hotel Royale",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "HOTEL-001 Lobby",
            "city": "Mumbai",
            "address": "Marine Drive",
            "timezone": "Asia/Kolkata",
        },
    ).json()
    return headers, loc["id"]


def test_raspberry_pi_registration_activation_and_revocation(client, db_session):
    headers, loc_id = _create_owner_and_location(client)

    reg_res = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Lobby Entrance Pi Node",
            "kind": "raspberry_pi",
            "device_type": "Raspberry Pi 5 Edge AI",
            "hardware_model": "Raspberry Pi 5 (8GB) + Hailo-8L",
            "installation_notes": "Mounted 2.6m above Lobby Gate 1",
            "zone": "Lobby Main Gate",
        },
    )
    assert reg_res.status_code == 201
    data = reg_res.json()
    dev_code = data["device"]["device_code"]
    reg_code = data["registration_code"]
    assert dev_code.startswith("BG-PI-")
    assert reg_code.startswith("BG-REG-")
    assert data["device"]["status"] == "Pending"

    # Wrong registration code fails
    bad_act = client.post(
        "/api/v1/devices/activate",
        json={"device_code": dev_code, "registration_code": "BG-REG-INVALID"},
    )
    assert bad_act.status_code == 401

    # Valid activation returns fresh revocable device_token and marks device Online
    act = client.post(
        "/api/v1/devices/activate",
        json={
            "device_code": dev_code,
            "registration_code": reg_code,
            "hardware_model": "Raspberry Pi 5 (8GB) + Hailo-8L",
        },
    )
    assert act.status_code == 200
    act_body = act.json()
    pi_token = act_body["device_token"]
    assert pi_token.startswith("bgdev_")
    assert act_body["device"]["status"] == "Online"
    assert act_body["device"]["activated_at"] is not None
    assert act_body["location_id"] == loc_id

    # Registration code is single-use
    replay = client.post(
        "/api/v1/devices/activate",
        json={"device_code": dev_code, "registration_code": reg_code},
    )
    assert replay.status_code == 400

    # Device detail lookup by device_code works and never exposes secrets
    detail = client.get(f"/api/v1/devices/{dev_code}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["device_code"] == dev_code
    assert "token" not in str(detail.json()).lower()

    # Revoke via /devices/{device_code}/revoke and verify connection log + heartbeat rejection
    rev = client.post(f"/api/v1/devices/{dev_code}/revoke", headers=headers)
    assert rev.status_code == 200

    hb_denied = client.post(
        "/api/v1/camera/heartbeat",
        headers={"X-Device-Token": pi_token},
        json={"device_code": dev_code, "status": "Online"},
    )
    assert hb_denied.status_code == 401

    conn_events = [
        c.event_type
        for c in db_session.query(DeviceConnectionLog)
        .filter(DeviceConnectionLog.device_id == act_body["device"]["id"])
        .all()
    ]
    assert conn_events == ["registered", "activated", "token_revoked"]
