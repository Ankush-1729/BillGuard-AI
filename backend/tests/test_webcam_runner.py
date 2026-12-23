from pathlib import Path
import sys
import httpx
from tests.auth_helpers import register_and_approve_customer

HARDWARE_DIR = Path(__file__).resolve().parents[2] / "BuildGuardAI_Hardware"
if str(HARDWARE_DIR) not in sys.path:
    sys.path.insert(0, str(HARDWARE_DIR))

from ai_processing.webcam_live import (  # noqa: E402
    CentroidTrackAssigner,
    auto_provision_laptop_node,
)
from app.integrations.vision.person_detector import PersonBoundingBox  # noqa: E402
from app.integrations.vision.person_tracker import PersonTracker  # noqa: E402
from ai_processing.occupancy import emit_tracked_event  # noqa: E402
from ai_processing.person_tracking import TrackedPerson  # noqa: E402
from communication.api_client import CloudApiClient  # noqa: E402
from communication.event_queue import PersistentEventQueue  # noqa: E402
from config.settings import EdgeSettings  # noqa: E402


def test_centroid_tracker_and_virtual_line_entry_exit_counts():
    assigner = CentroidTrackAssigner(max_distance_px=180.0, max_disappeared=5)
    line_tracker = PersonTracker(line_y_ratio=0.5)
    frame_h = 480

    # Frame 1: person above line (y_ratio ~ 0.30)
    t1 = assigner.update([PersonBoundingBox(x1=100, y1=90, x2=200, y2=198, confidence=0.91)])
    assert len(t1) == 1
    tid = t1[0].track_id
    assert line_tracker.evaluate_zone_crossing(track_id=tid, center_y_ratio=t1[0].cy / frame_h) == "in_view"

    # Frame 2: person moves down across virtual line (y_ratio ~ 0.60) -> ENTRY
    t2 = assigner.update([PersonBoundingBox(x1=105, y1=230, x2=205, y2=340, confidence=0.93)])
    assert len(t2) == 1
    assert t2[0].track_id == tid
    assert line_tracker.evaluate_zone_crossing(track_id=tid, center_y_ratio=t2[0].cy / frame_h) == "entry"

    # Frame 3: stays stationary below line -> does NOT recount
    t3 = assigner.update([PersonBoundingBox(x1=106, y1=235, x2=206, y2=344, confidence=0.90)])
    assert line_tracker.evaluate_zone_crossing(track_id=t3[0].track_id, center_y_ratio=t3[0].cy / frame_h) == "in_view"

    # New person crosses upward (y_ratio ~ 0.68 -> 0.50 -> 0.34) -> EXIT
    t4 = assigner.update([
        PersonBoundingBox(x1=106, y1=235, x2=206, y2=344, confidence=0.90),
        PersonBoundingBox(x1=350, y1=270, x2=430, y2=380, confidence=0.88),
    ])
    tid2 = next(t.track_id for t in t4 if t.track_id != tid)
    assert line_tracker.evaluate_zone_crossing(track_id=tid2, center_y_ratio=325 / frame_h) == "in_view"
    assigner.update([
        PersonBoundingBox(x1=106, y1=235, x2=206, y2=344, confidence=0.90),
        PersonBoundingBox(x1=351, y1=190, x2=431, y2=300, confidence=0.89),
    ])
    t5 = assigner.update([
        PersonBoundingBox(x1=106, y1=235, x2=206, y2=344, confidence=0.90),
        PersonBoundingBox(x1=352, y1=110, x2=432, y2=220, confidence=0.89),
    ])
    trk2_now = next(t for t in t5 if t.track_id == tid2)
    assert line_tracker.evaluate_zone_crossing(track_id=tid2, center_y_ratio=trk2_now.cy / frame_h) == "exit"


def test_webcam_cloud_sync_updates_customer_dashboard_live_occupancy(client, tmp_path):
    reg = register_and_approve_customer(
        client,
        full_name="Webcam Tester",
        email="webcam.tester@example.com",
        password="Password123!",
        company_name="Laptop Vision Test Co",
    )
    auth_headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=auth_headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=auth_headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Laptop Entrance Door",
            "city": "Bengaluru",
            "address": "Test Lab",
            "timezone": "Asia/Kolkata",
        },
    ).json()

    reg_cam = client.post(
        "/api/v1/devices/register",
        headers=auth_headers,
        json={
            "location_id": loc["id"],
            "name": "Laptop Webcam",
            "kind": "camera",
            "device_type": "Windows Laptop Webcam (YOLO)",
            "zone": "Main Entrance",
        },
    ).json()

    class _TestClientTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            path = request.url.path
            res = client.request(
                method=request.method,
                url=path,
                headers=dict(request.headers),
                content=request.content,
            )
            return httpx.Response(status_code=res.status_code, headers=res.headers, content=res.content, request=request)

    settings = EdgeSettings(
        cloud_base_url="http://testserver/api/v1",
        device_id=reg_cam["device"]["device_code"],
        registration_code=reg_cam["registration_code"],
        location_id=loc["id"],
        camera_id="BG-CAM-001",
        hardware_model="Windows Laptop + YOLOv8n",
        credentials_file=tmp_path / "webcam_creds.json",
        queue_db_path=tmp_path / "webcam_q.db",
        heartbeat_interval_sec=15,
        health_interval_sec=60,
        consent_identity_enabled=True,
        verify_tls=False,
    )
    api = CloudApiClient(
        settings,
        queue=PersistentEventQueue(settings.queue_db_path),
        http_client=httpx.Client(transport=_TestClientTransport()),
    )

    from communication.device_registration import ensure_device_activated

    ensure_device_activated(settings, api)

    # Emit 1 entry & 1 entry, verify occupancy=2, then 1 exit -> occupancy=1
    emit_tracked_event(
        settings,
        api,
        TrackedPerson(track_id="TRK-1", direction="entry", person_category="visitor", pseudonymous_visitor_id="VIS-WB-1"),
        event_id="WB-E1",
    )
    emit_tracked_event(
        settings,
        api,
        TrackedPerson(track_id="TRK-2", direction="entry", person_category="visitor", pseudonymous_visitor_id="VIS-WB-2"),
        event_id="WB-E2",
    )
    occ1 = client.get("/api/v1/dashboard/live-occupancy", headers=auth_headers).json()
    assert occ1["has_live_hardware"] is True
    assert occ1["visitor_occupancy"] == 2

    emit_tracked_event(
        settings,
        api,
        TrackedPerson(track_id="TRK-1", direction="exit", person_category="visitor", pseudonymous_visitor_id="VIS-WB-1"),
        event_id="WB-X1",
    )
    occ2 = client.get("/api/v1/dashboard/live-occupancy", headers=auth_headers).json()
    assert occ2["visitor_occupancy"] == 1
    assert occ2["total_entries"] == 2
    assert occ2["total_exits"] == 1


def test_reverse_crossing_and_websocket_video_and_dashboard_streams(client):
    # Reverse crossing check for laptop webcam tracking
    tracker = PersonTracker(line_y_ratio=0.5, allow_reverse_crossing=True, hysteresis=0.04)
    assert tracker.evaluate_zone_crossing(track_id="T1", center_y_ratio=0.35) == "in_view"
    assert tracker.evaluate_zone_crossing(track_id="T1", center_y_ratio=0.58) == "entry"
    assert tracker.evaluate_zone_crossing(track_id="T1", center_y_ratio=0.60) == "in_view"
    assert tracker.evaluate_zone_crossing(track_id="T1", center_y_ratio=0.40) == "exit"

    reg = register_and_approve_customer(
        client,
        full_name="WS Tester",
        email="ws.tester@example.com",
        password="Password123!",
        company_name="WS Vision Co",
    )
    access_token = reg["access_token"]
    auth_headers = {"Authorization": f"Bearer {access_token}"}
    orgs = client.get("/api/v1/organizations", headers=auth_headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=auth_headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "WS Entry",
            "city": "Bengaluru",
            "address": "MG Rd",
            "timezone": "Asia/Kolkata",
        },
    ).json()
    cam = client.post(
        "/api/v1/devices/register",
        headers=auth_headers,
        json={
            "location_id": loc["id"],
            "name": "WS Webcam",
            "kind": "camera",
            "device_type": "Windows Laptop Webcam (YOLO)",
            "zone": "Door 1",
        },
    ).json()
    dev_code = cam["device"]["device_code"]
    dev_token = cam["device_token"]

    # Unauthenticated WebSocket rejected
    import pytest
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/v1/ws/camera/stream/{dev_code}"):
            pass

    # WebRTC signaling ready
    with client.websocket_connect(f"/api/v1/ws/webrtc/{dev_code}?token={access_token}") as ws_rtc:
        hello = ws_rtc.receive_json()
        assert hello["type"] == "webrtc_ready"
        assert hello["device_code"] == dev_code
        ws_rtc.send_json({"type": "offer", "sdp": "v=0..."})
        fb = ws_rtc.receive_json()
        assert fb["type"] == "fallback_ws_stream"

    # Edge camera WebSocket ingest -> Dashboard WebSocket video viewer receives JPEG frame
    fake_jpeg = b"\xff\xd8\xff\xe0" + b"0" * 64 + b"\xff\xd9"
    with client.websocket_connect(
        f"/api/v1/ws/hardware/stream/{dev_code}",
        headers={"X-Device-Token": dev_token},
    ) as ws_edge:
        ws_edge.send_bytes(fake_jpeg)
        with client.websocket_connect(f"/api/v1/ws/camera/stream/{dev_code}?token={access_token}") as ws_view:
            status_msg = ws_view.receive_json()
            assert status_msg["type"] == "status"
            frame_bytes = ws_view.receive_bytes()
            assert frame_bytes == fake_jpeg

    # Dashboard WebSocket receives real-time occupancy_update & camera_event
    with client.websocket_connect(f"/api/v1/ws/dashboard?token={access_token}&location_id={loc['id']}") as ws_dash:
        conn_msg = ws_dash.receive_json()
        assert conn_msg["type"] == "connected"
        ev_res = client.post(
            "/api/v1/hardware/visitor/entry",
            headers={"X-Device-Token": dev_token},
            json={
                "device_id": dev_code,
                "location_id": loc["id"],
                "event_id": "WS-ENTRY-1",
                "track_id": "TRK-WS-1",
            },
        )
        assert ev_res.status_code == 200
        m1 = ws_dash.receive_json()
        m2 = ws_dash.receive_json()
        assert {m1["type"], m2["type"]} == {"occupancy_update", "camera_event"}
