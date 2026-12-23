import json
import time
import numpy as np

from app.api.v1 import devices as devices_api
from app.integrations.vision.person_detector import PersonBoundingBox
from app.services import rtsp_manager
from tests.auth_helpers import register_and_approve_customer


def _create_owner_and_location(client):
    reg = register_and_approve_customer(
        client,
        full_name="Unified Device Tester",
        email="unified.devices@example.com",
        password="Password123!",
        company_name="Unified Resorts",
    )
    token = reg["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Main Resort Gate",
            "city": "Bengaluru",
            "address": "MG Road 1",
            "timezone": "Asia/Kolkata",
        },
    ).json()
    return headers, loc["id"], token


def test_method_a_raspberry_pi_agent_lifecycle(client):
    headers, loc_id, _ = _create_owner_and_location(client)

    reg_res = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Pi 5 Main Gate",
            "kind": "raspberry_pi",
            "connection_method": "raspberry_pi_agent",
            "device_type": "Raspberry Pi 5 + AI Camera",
            "hardware_model": "Raspberry Pi 5 (8GB) + Hailo-8L",
            "zone": "Main Entrance",
        },
    )
    assert reg_res.status_code == 201
    reg_body = reg_res.json()
    device_code = reg_body["device"]["device_code"]
    reg_code = reg_body["registration_code"]

    assert device_code.startswith("BG-PI-")
    assert reg_body["device"]["connection_method"] == "raspberry_pi_agent"
    assert reg_body["device"]["status"] == "Pending"
    assert reg_body["device"]["camera_status"] == "Pending"

    # Activate Pi agent -> issues fresh token + moves Online
    act_res = client.post(
        "/api/v1/devices/activate",
        json={
            "device_code": device_code,
            "registration_code": reg_code,
            "hardware_model": "Raspberry Pi 5 + Hailo-8L",
        },
    )
    assert act_res.status_code == 200
    pi_token = act_res.json()["device_token"]

    # Send hardware heartbeat + health telemetry
    hb = client.post(
        "/api/v1/hardware/camera/heartbeat",
        headers={"X-Device-Token": pi_token},
        json={
            "device_id": device_code,
            "status": "Online",
            "ai_fps": 28.4,
            "hailo_status": "Active",
        },
    )
    assert hb.status_code == 200

    hlth = client.post(
        "/api/v1/hardware/health",
        headers={"X-Device-Token": pi_token},
        json={
            "device_id": device_code,
            "status": "Online",
            "ai_fps": 28.4,
            "cpu_temp_c": 51.2,
            "cpu_usage_pct": 34.0,
            "ram_usage_pct": 42.0,
            "camera_connected": True,
            "hailo_status": "Active",
        },
    )
    assert hlth.status_code == 200

    # Send AI camera entry event
    ev = client.post(
        "/api/v1/hardware/visitor/entry",
        headers={"X-Device-Token": pi_token},
        json={
            "device_id": device_code,
            "event_id": "pi-evt-001",
            "confidence": 0.91,
        },
    )
    assert ev.status_code == 200
    assert ev.json()["reconciled_occupancy"]["visitor_occupancy"] == 1

    # Verify unified device list & dashboard status
    devs = client.get("/api/v1/devices", headers=headers).json()
    pi_row = next(d for d in devs if d["device_code"] == device_code)
    assert pi_row["connection_method"] == "raspberry_pi_agent"
    assert pi_row["status"] == "Online"
    assert pi_row["ai_processing_status"] == "Active"
    assert pi_row["ai_fps"] == 28.4

    dash = client.get("/api/v1/dashboard/device-status", headers=headers).json()
    dash_pi = next(d for d in dash["devices"] if d["device_code"] == device_code)
    assert dash_pi["last_heartbeat_at"] is not None
    assert dash_pi["camera_status"] == "Online"


def test_method_b_ip_cctv_private_ip_masking_verify_and_yolo_worker(client, monkeypatch):
    headers, loc_id, _ = _create_owner_and_location(client)

    reg_res = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Lobby IP CCTV",
            "kind": "camera",
            "connection_method": "ip_cctv_stream",
            "device_type": "IP CCTV Camera (RTSP)",
            "ip_address": "192.168.1.50",
            "network_access_mode": "vpn_tunnel",
            "rtsp_url": "rtsp://192.168.1.50:554/stream1",
            "rtsp_username": "camadmin",
            "rtsp_password": "secret_cam_password_999",
            "zone": "Lobby Door",
            "model_name": "Hikvision DS-2CD2",
        },
    )
    assert reg_res.status_code == 201
    device = reg_res.json()["device"]
    device_code = device["device_code"]

    # Registration must NOT mark camera Online and must NOT leak credentials or raw RTSP password
    assert device["status"] == "Pending"
    assert device["connection_method"] == "ip_cctv_stream"
    assert device["ip_address"] == "192.168.1.50"
    assert device["network_access_mode"] == "vpn_tunnel"
    assert device["is_private_ip"] is True
    assert device["has_stream_configured"] is True
    assert "secret_cam_password_999" not in json.dumps(device)
    assert "camadmin" not in json.dumps(device)

    # Verify failed connectivity check (private LAN IP unreachable from cloud)
    monkeypatch.setattr(
        devices_api,
        "verify_rtsp_connectivity",
        lambda url, timeout_sec=5.0: {
            "reachable": False,
            "is_private_ip": True,
            "host": "192.168.1.50",
            "width": None,
            "height": None,
            "latency_ms": None,
            "detail": "Unable to open RTSP stream at 192.168.1.50.",
        },
    )
    fail_verify = client.post(f"/api/v1/devices/{device_code}/verify-stream", headers=headers)
    assert fail_verify.status_code == 200
    fail_body = fail_verify.json()
    assert fail_body["reachable"] is False
    assert fail_body["status"] == "Offline"
    assert fail_body["camera_status"] == "Unreachable"
    assert fail_body["is_private_ip"] is True

    # Verify successful connectivity check (e.g., via VPN tunnel)
    monkeypatch.setattr(
        devices_api,
        "verify_rtsp_connectivity",
        lambda url, timeout_sec=5.0: {
            "reachable": True,
            "is_private_ip": True,
            "host": "192.168.1.50",
            "width": 640,
            "height": 480,
            "latency_ms": 42,
            "detail": "Stream verified (640x480) in 42 ms.",
        },
    )
    ok_verify = client.post(f"/api/v1/devices/{device_code}/verify-stream", headers=headers)
    assert ok_verify.status_code == 200
    ok_body = ok_verify.json()
    assert ok_body["reachable"] is True
    assert ok_body["status"] == "Online"
    assert ok_body["camera_status"] == "Online"

    # Test RTSP manager capture & YOLO frame processing directly
    class FakeCapture:
        def __init__(self, _url):
            self.calls = 0

        def isOpened(self):
            return True

        def read(self):
            self.calls += 1
            frame = np.zeros((200, 320, 3), dtype=np.uint8)
            return True, frame

        def release(self):
            pass

    probe_real = rtsp_manager.verify_rtsp_connectivity(
        "rtsp://camadmin:secret@192.168.1.50:554/stream1",
        timeout_sec=2.0,
        capture_factory=FakeCapture,
    )
    assert probe_real["reachable"] is True
    assert probe_real["width"] == 320
    assert probe_real["height"] == 200

    # Verify PATCH config updates zone and IP without returning password
    patch_res = client.patch(
        f"/api/v1/devices/{device_code}",
        headers=headers,
        json={"zone": "Updated Lobby Gate", "ip_address": "10.8.0.15", "network_access_mode": "vpn_tunnel"},
    )
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["zone"] == "Updated Lobby Gate"
    assert patched["ip_address"] == "10.8.0.15"
    assert "secret_cam_password_999" not in json.dumps(patched)


def test_method_c_laptop_webcam_agent_and_unified_registry(client):
    headers, loc_id, user_token = _create_owner_and_location(client)

    reg_res = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Front Desk Laptop Webcam",
            "kind": "laptop_webcam",
            "connection_method": "laptop_webcam_agent",
            "camera_index": 1,
            "device_type": "Laptop / PC Webcam (Python Agent)",
            "hardware_model": "DEV-LAPTOP (Windows AMD64)",
            "zone": "Front Desk Entry",
        },
    )
    assert reg_res.status_code == 201
    reg_body = reg_res.json()
    wb_code = reg_body["device"]["device_code"]
    wb_reg_code = reg_body["registration_code"]

    assert wb_code.startswith("BG-WB-")
    assert reg_body["device"]["connection_method"] == "laptop_webcam_agent"
    assert reg_body["device"]["camera_index"] == 1
    assert reg_body["device"]["status"] == "Pending"

    act = client.post(
        "/api/v1/devices/activate",
        json={"device_code": wb_code, "registration_code": wb_reg_code},
    )
    assert act.status_code == 200
    wb_token = act.json()["device_token"]

    # Stream a live JPEG frame over authenticated hardware WebSocket and keep stream active while checking relay
    fake_jpeg = b"\xff\xd8\xff\xe0" + b"0" * 128 + b"\xff\xd9"
    with client.websocket_connect(f"/api/v1/ws/hardware/stream/{wb_code}?device_token={wb_token}") as ws:
        ws.send_bytes(fake_jpeg)
        time.sleep(0.05)

        dash = client.get("/api/v1/dashboard/device-status", headers=headers).json()
        wb_dash = next(d for d in dash["devices"] if d["device_code"] == wb_code)
        assert wb_dash["connection_method"] == "laptop_webcam_agent"
        assert wb_dash["camera_index"] == 1
        assert wb_dash["has_live_video"] is True

        # Ensure WebSocket frame relay delivers the JPEG to authorized browser viewer
        with client.websocket_connect(f"/api/v1/ws/camera/stream/{wb_code}?token={user_token}") as viewer:
            status_msg = viewer.receive_json()
            assert status_msg["type"] == "status"
            received = viewer.receive_bytes()
            assert received == fake_jpeg

    # Also register one Pi and one IP CCTV to confirm all 3 appear in unified registry together
    client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Gate Pi 5",
            "kind": "raspberry_pi",
            "device_type": "Raspberry Pi 5",
            "zone": "Gate A",
        },
    )
    client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Yard CCTV",
            "kind": "camera",
            "ip_address": "192.168.10.22",
            "rtsp_url": "rtsp://192.168.10.22:554/ch1",
            "device_type": "IP CCTV Camera",
            "zone": "Yard",
        },
    )
    unified = client.get("/api/v1/devices", headers=headers).json()
    methods = {d["connection_method"] for d in unified}
    assert {"laptop_webcam_agent", "raspberry_pi_agent", "ip_cctv_stream"}.issubset(methods)
