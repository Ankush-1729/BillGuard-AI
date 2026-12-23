from datetime import datetime, timezone
from tests.auth_helpers import register_and_approve_customer


def _register_owner_and_location(client):
    reg = register_and_approve_customer(
        client,
        full_name="Dev Owner",
        email="devowner@example.com",
        password="Password123!",
        company_name="Dev Retail",
    )
    token = reg["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Flagship Store",
            "city": "Bengaluru",
            "address": "100 Ft Rd",
            "timezone": "Asia/Kolkata",
        },
    ).json()
    return headers, loc["id"]


def test_camera_registration_heartbeat_events_and_token_revoke(client):
    headers, loc_id = _register_owner_and_location(client)

    reg_dev = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": "Entrance Cam",
            "kind": "camera",
            "device_type": "IP Camera",
            "zone": "Main Entrance",
            "rtsp_url": "rtsp://admin:secret@192.168.1.50:554/stream1",
        },
    )
    assert reg_dev.status_code == 201
    body = reg_dev.json()
    assert body["device"]["status"] == "Pending"
    assert "rtsp" not in str(body["device"])  # never expose credentials
    dev_id = body["device"]["id"]
    dev_code = body["device"]["device_code"]
    dev_token = body["device_token"]

    # Heartbeat turns device Online
    hb = client.post(
        "/api/v1/camera/heartbeat",
        headers={"X-Device-Token": dev_token},
        json={"device_code": dev_code, "status": "Online", "fps": 15.0, "latency_ms": 42},
    )
    assert hb.status_code == 200

    # Events ingest + deduplicate
    ev_payload = {
        "device_code": dev_code,
        "events": [
            {
                "external_event_id": "EVT-001",
                "entries_count": 12,
                "exits_count": 4,
                "occupancy_estimate": 8,
            },
            {
                "external_event_id": "EVT-001",
                "entries_count": 12,
                "exits_count": 4,
                "occupancy_estimate": 8,
            },
        ],
    }
    ev = client.post("/api/v1/camera/events", headers={"X-Device-Token": dev_token}, json=ev_payload)
    assert ev.status_code == 200
    assert ev.json()["inserted"] == 1
    assert ev.json()["duplicates_skipped"] == 1

    # Revoke token and verify rejected
    rev = client.post(f"/api/v1/devices/{dev_id}/tokens/revoke", headers=headers)
    assert rev.status_code == 200
    rejected = client.post(
        "/api/v1/camera/heartbeat",
        headers={"X-Device-Token": dev_token},
        json={"device_code": dev_code, "status": "Online"},
    )
    assert rejected.status_code == 401


def test_dynamic_multi_pos_webhooks_dedup_refunds_and_analytics(client):
    headers, loc_id = _register_owner_and_location(client)

    # Register a camera and send 20 visitors
    cam = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={"location_id": loc_id, "name": "Lobby Cam", "kind": "camera"},
    ).json()
    client.post(
        "/api/v1/camera/events",
        headers={"X-Device-Token": cam["device_token"]},
        json={
            "device_code": cam["device"]["device_code"],
            "events": [
                {
                    "external_event_id": "EV-1",
                    "entries_count": 20,
                    "exits_count": 5,
                    "occupancy_estimate": 15,
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
        },
    )

    # Connect 3 dynamic POS terminals (proving not limited to 2)
    pos_ids = []
    for idx in (1, 2, 3):
        p = client.post(
            "/api/v1/pos/connect",
            headers=headers,
            json={
                "location_id": loc_id,
                "terminal_label": f"POS Terminal {idx}",
                "provider_name": f"Demo POS Provider {idx}",
                "credentials": {"api_key": f"secret-key-{idx}"},
                "webhook_secret": "webhook-secret-1234",
            },
        )
        assert p.status_code == 201
        assert p.json()["status"] == "Pending"
        assert "secret-key" not in p.text
        pos_ids.append(p.json()["id"])

    # Ingest POS 1 completed + duplicate, POS 2 partial refund, POS 3 voided
    client.post(
        f"/api/v1/pos/webhook/{pos_ids[0]}",
        headers={"X-Webhook-Secret": "webhook-secret-1234"},
        json={"external_tx_id": "TX-1", "gross_amount": 1000, "status": "completed"},
    )
    # Duplicate TX-1 should not double count
    client.post(
        f"/api/v1/pos/webhook/{pos_ids[0]}",
        headers={"X-Webhook-Secret": "webhook-secret-1234"},
        json={"external_tx_id": "TX-1", "gross_amount": 1000, "status": "completed"},
    )
    # POS 2: gross 600, refunded 200 -> net 400
    client.post(
        f"/api/v1/pos/webhook/{pos_ids[1]}",
        headers={"X-Webhook-Secret": "webhook-secret-1234"},
        json={
            "external_tx_id": "TX-2",
            "gross_amount": 600,
            "refunded_amount": 200,
            "status": "refunded",
        },
    )
    # POS 3: voided -> net 0 and excluded from active txns
    client.post(
        f"/api/v1/pos/webhook/{pos_ids[2]}",
        headers={"X-Webhook-Secret": "webhook-secret-1234"},
        json={"external_tx_id": "TX-3", "gross_amount": 500, "status": "voided"},
    )

    summary = client.get(f"/api/v1/dashboard/summary?location_id={loc_id}&range=today", headers=headers).json()
    assert summary["total_visitors"] == 20
    assert summary["total_sales"] == 1400.0
    assert summary["transaction_count"] == 2
    assert summary["avg_transaction_value"] == 700.0
    assert summary["sales_per_visitor"] == 70.0
    assert len(summary["pos_breakdown"]) == 3
    assert "not necessarily confirmed unique customers" in summary["methodology_note"]

    csv_resp = client.get(f"/api/v1/reports/export?location_id={loc_id}&range=today", headers=headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Period,Visitors,Entries,Exits" in csv_resp.text


def test_demo_workspace_exact_baseline_analytics(client):
    res = client.post("/api/v1/auth/demo-login")
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    summary = client.get("/api/v1/dashboard/summary?range=today", headers=headers).json()
    assert summary["is_demo_data"] is True
    assert summary["total_visitors"] == 500
    assert summary["total_sales"] == 87500.0
    assert summary["transaction_count"] == 175
    assert summary["avg_transaction_value"] == 500.0

    pos_map = {t["terminal_label"]: t["sales"] for t in summary["pos_breakdown"]}
    assert pos_map["POS Terminal 1"] == 52000.0
    assert pos_map["POS Terminal 2"] == 35500.0


def test_pos_token_sync_transitions_online_and_authenticates_webhook(client):
    headers, loc_id = _register_owner_and_location(client)

    conn = client.post(
        "/api/v1/pos/connect",
        headers=headers,
        json={
            "location_id": loc_id,
            "terminal_label": "Counter POS",
            "provider_name": "Generic Webhook",
            "credentials": {"api_key": "pos-token-34452ef092d9493a9c88caeec19937ee"},
        },
    )
    assert conn.status_code == 201
    assert conn.json()["status"] == "Pending"
    pos_id = conn.json()["id"]

    sync_res = client.post(f"/api/v1/pos/sync/{pos_id}", headers=headers)
    assert sync_res.status_code == 200
    assert sync_res.json()["status"] == "Online"

    # Webhook authenticates using the configured API key token via X-API-Key
    wh = client.post(
        f"/api/v1/pos/webhook/{pos_id}",
        headers={"X-API-Key": "pos-token-34452ef092d9493a9c88caeec19937ee"},
        json={"external_tx_id": "TX-APIKEY-1", "gross_amount": 450, "status": "completed"},
    )
    assert wh.status_code == 200
    assert wh.json()["result"] == "inserted"
    assert wh.json()["net_amount"] == 450.0
