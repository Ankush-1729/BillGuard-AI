from pathlib import Path
import sys
import httpx
from tests.auth_helpers import register_and_approve_customer

HARDWARE_DIR = Path(__file__).resolve().parents[2] / "BuildGuardAI_Hardware"
if str(HARDWARE_DIR) not in sys.path:
    sys.path.insert(0, str(HARDWARE_DIR))

from ai_processing.occupancy import emit_tracked_event  # noqa: E402
from ai_processing.person_tracking import EntryExitTracker  # noqa: E402
from communication.api_client import CloudApiClient  # noqa: E402
from communication.device_registration import ensure_device_activated  # noqa: E402
from communication.event_queue import PersistentEventQueue  # noqa: E402
from communication.health_monitor import send_health_report  # noqa: E402
from communication.heartbeat import send_heartbeat  # noqa: E402
from config.settings import EdgeSettings  # noqa: E402


class _ToggleableTransport(httpx.BaseTransport):
    """Forwards calls to FastAPI TestClient transport when online, or simulates network drop."""

    def __init__(self, inner_client) -> None:
        self._inner = inner_client
        self.online = True

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if not self.online:
            raise httpx.ConnectError("Simulated internet outage on Raspberry Pi", request=request)
        path = request.url.path
        if path.startswith("/api/v1"):
            target = path + (f"?{request.url.query.decode()}" if request.url.query else "")
        else:
            target = str(request.url)
        res = self._inner.request(
            method=request.method,
            url=target,
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(status_code=res.status_code, headers=res.headers, content=res.content, request=request)


def test_complete_12_step_pi_workflow_including_offline_queue_recovery(client, tmp_path):
    # 1. Register & approve customer account
    reg = register_and_approve_customer(
        client,
        full_name="E2E Pi Owner",
        email="e2e.pi@example.com",
        password="Password123!",
        company_name="Grand Hotel Chain",
    )
    auth_headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=auth_headers).json()

    # 2. Create business location
    loc = client.post(
        "/api/v1/locations",
        headers=auth_headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "HOTEL-001 Main Lobby",
            "city": "Delhi",
            "address": "Connaught Place",
            "timezone": "Asia/Kolkata",
        },
    ).json()

    # 3. Register Raspberry Pi device from customer dashboard API
    reg_pi = client.post(
        "/api/v1/devices/register",
        headers=auth_headers,
        json={
            "location_id": loc["id"],
            "name": "Lobby Hailo Pi 5",
            "kind": "raspberry_pi",
            "device_type": "Raspberry Pi 5 (8GB) + Hailo-8L",
            "hardware_model": "Raspberry Pi 5 (8GB) + Hailo-8L",
            "zone": "Lobby Main Entrance",
        },
    ).json()
    dev_code = reg_pi["device"]["device_code"]
    reg_code = reg_pi["registration_code"]

    # Configure local BuildGuardAI_Hardware Edge client backed by temp SQLite queue
    transport = _ToggleableTransport(client)
    http_edge = httpx.Client(transport=transport)
    settings = EdgeSettings(
        cloud_base_url="http://testserver/api/v1",
        device_id=dev_code,
        registration_code=reg_code,
        location_id=loc["id"],
        camera_id="BG-CAM-001",
        hardware_model="Raspberry Pi 5 (8GB) + Hailo-8L",
        credentials_file=tmp_path / "device_credentials.json",
        queue_db_path=tmp_path / "offline_events.db",
        heartbeat_interval_sec=30,
        health_interval_sec=60,
        consent_identity_enabled=True,
        verify_tls=False,
    )
    queue = PersistentEventQueue(settings.queue_db_path)
    api_edge = CloudApiClient(settings, queue=queue, http_client=http_edge)

    # 4. Authenticate / activate device using one-time registration code
    token = ensure_device_activated(settings, api_edge)
    assert token.startswith("bgdev_")
    assert settings.credentials_file.exists()

    # 5. Send test heartbeat and Pi hardware health
    assert send_heartbeat(settings, api_edge, ai_fps=30.0)["status"] == "ok"
    assert send_health_report(settings, api_edge, ai_fps=30.0)["status"] == "recorded"

    # 6. Send simulated visitor entry event
    tracker = EntryExitTracker()
    v1_in = tracker.classify_crossing(
        track_id="TRK-101",
        direction="entry",
        person_category="visitor",
        pseudonymous_visitor_id="VIS-LOBBY-01",
    )
    r_in = emit_tracked_event(settings, api_edge, v1_in, event_id="EDGE-EVT-1")
    assert r_in["synced_now"] is True
    assert r_in["pending"] == 0

    # 7. Verify database & live occupancy record
    occ1 = client.get("/api/v1/dashboard/live-occupancy", headers=auth_headers).json()
    assert occ1["visitor_occupancy"] == 1
    assert occ1["total_people_inside"] == 1

    # 8. Send simulated visitor exit event
    v1_out = tracker.classify_crossing(
        track_id="TRK-101",
        direction="exit",
        person_category="visitor",
        pseudonymous_visitor_id="VIS-LOBBY-01",
    )
    r_out = emit_tracked_event(settings, api_edge, v1_out, event_id="EDGE-EVT-2")
    assert r_out["synced_now"] is True

    # 9. Verify occupancy updates
    occ2 = client.get("/api/v1/dashboard/live-occupancy", headers=auth_headers).json()
    assert occ2["visitor_occupancy"] == 0

    # 10. Disconnect internet and test persistent local event queuing
    transport.online = False
    v2_in = tracker.classify_crossing(
        track_id="TRK-102",
        direction="entry",
        person_category="visitor",
        pseudonymous_visitor_id="VIS-LOBBY-02",
    )
    stf_in = tracker.classify_crossing(
        track_id="TRK-STF-1",
        direction="entry",
        person_category="staff",
        staff_id="STF-0001",
    )
    q1 = emit_tracked_event(settings, api_edge, v2_in, event_id="OFFLINE-EVT-1")
    q2 = emit_tracked_event(settings, api_edge, stf_in, event_id="OFFLINE-EVT-2")
    assert q1["synced_now"] is False
    assert q2["pending"] == 2
    assert queue.pending_count() == 2

    # Verify cloud hasn't seen offline events yet
    occ_offline = client.get("/api/v1/dashboard/live-occupancy", headers=auth_headers).json()
    assert occ_offline["total_people_inside"] == 0

    # 11. Restore internet and verify automatic synchronization
    transport.online = True
    flush_res = api_edge.flush_queue(ignore_backoff=True)
    assert flush_res["delivered"] == 2
    assert flush_res["pending"] == 0

    # 12. Confirm customer dashboard updates accurately with synced visitor & staff occupancy
    occ_synced = client.get("/api/v1/dashboard/live-occupancy", headers=auth_headers).json()
    assert occ_synced["has_live_hardware"] is True
    assert occ_synced["visitor_occupancy"] == 1
    assert occ_synced["staff_occupancy"] == 1
    assert occ_synced["total_people_inside"] == 2

    dev_dash = client.get("/api/v1/dashboard/device-status", headers=auth_headers).json()
    assert dev_dash["online_devices"] == 1
    assert dev_dash["devices"][0]["health"]["ai_fps"] == 30.0
