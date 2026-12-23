from tests.auth_helpers import register_and_approve_customer


def _setup_owner_cam(client):
    reg = register_and_approve_customer(
        client,
        full_name="Vision Owner",
        email="vision@example.com",
        password="Password123!",
        company_name="Vision Stores",
    )
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    orgs = client.get("/api/v1/organizations", headers=headers).json()
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "organization_id": orgs[0]["id"],
            "name": "Main Store",
            "city": "Bengaluru",
            "address": "Indiranagar",
        },
    ).json()
    cam = client.post(
        "/api/v1/devices/register",
        headers=headers,
        json={
            "location_id": loc["id"],
            "name": "Front Door AI Cam",
            "kind": "camera",
            "zone": "Main Entrance",
        },
    ).json()
    return headers, loc["id"], cam["device"]["device_code"], cam["device_token"]


def _vec(seed_idx: int) -> list[float]:
    # Orthogonal-ish distinct unit-scale vectors for reliable cosine separation
    v = [0.0] * 16
    v[seed_idx % 16] = 1.0
    v[(seed_idx + 1) % 16] = 0.2
    return v


def test_unique_visitor_returning_staff_exclusion_and_privacy(client):
    headers, loc_id, cam_code, cam_token = _setup_owner_cam(client)

    # 1. Enroll staff member STF-0001 with vector 0
    staff_res = client.post(
        "/api/v1/staff/enroll",
        headers=headers,
        json={
            "display_name": "Karan Staff",
            "role_title": "Cashier",
            "authorized_location_ids": [loc_id],
            "consent_granted": True,
            "embedding_vectors": {"front": _vec(0)},
        },
    )
    assert staff_res.status_code == 201
    staff_code = staff_res.json()["staff_code"]
    assert staff_code.startswith("STF-")

    # 2. Process simultaneous detections:
    #    - Staff (vec 0) -> excluded from visitor count
    #    - Visitor A first entry (vec 4) -> VIS-0001 created (unique=1)
    #    - Visitor B anonymous (consent=False) -> anonymous count only
    #    - Low quality occluded face -> unmatched_low_confidence (does NOT force match)
    batch1 = client.post(
        "/api/v1/recognition/process-frame-events",
        headers={"X-Device-Token": cam_token},
        json={
            "device_code": cam_code,
            "detections": [
                {
                    "external_event_id": "E-STAFF-1",
                    "track_id": "TRK-S1",
                    "direction": "entry",
                    "embedding_vector": _vec(0),
                },
                {
                    "external_event_id": "E-VIS-A1",
                    "track_id": "TRK-V1",
                    "direction": "entry",
                    "embedding_vector": _vec(4),
                },
                {
                    "external_event_id": "E-ANON-1",
                    "track_id": "TRK-A1",
                    "direction": "entry",
                    "consent_biometric": False,
                },
                {
                    "external_event_id": "E-LOW-1",
                    "track_id": "TRK-L1",
                    "direction": "entry",
                    "quality_score": 0.25,
                    "embedding_vector": _vec(8),
                },
            ],
        },
    )
    assert batch1.status_code == 200
    results1 = batch1.json()["results"]
    assert results1[0]["classification"] == "staff"
    assert results1[0]["visitor_contribution"] == 0
    assert results1[1]["visitor_code"] == "VIS-0001"
    assert results1[1]["outcome"] == "new_visitor"
    assert results1[2]["processing_mode"] == "anonymous_counting"
    assert results1[3]["outcome"] == "unmatched_low_confidence"

    # 3. Visitor A returns later on a new track -> MUST reuse VIS-0001, NOT create VIS-0002
    #    Also verify same track staying in view is skipped by PersonTracker!
    batch2 = client.post(
        "/api/v1/recognition/process-frame-events",
        headers={"X-Device-Token": cam_token},
        json={
            "device_code": cam_code,
            "detections": [
                {
                    "external_event_id": "E-VIS-A2",
                    "track_id": "TRK-V2",
                    "direction": "entry",
                    "embedding_vector": _vec(4),
                },
                {
                    "external_event_id": "E-VIS-A-STILL-HERE",
                    "track_id": "TRK-V2",
                    "direction": "entry",
                    "embedding_vector": _vec(4),
                },
            ],
        },
    )
    assert batch2.status_code == 200
    r2 = batch2.json()["results"]
    assert r2[0]["visitor_code"] == "VIS-0001"
    assert r2[0]["outcome"] == "matched_visitor"
    assert r2[0]["is_returning"] is True
    assert r2[0]["visit_count"] == 2
    assert r2[1]["status"] == "tracked_in_view_skipped"

    # 4. Verify summary metrics including repeat_visit_frequency and visit_history
    summary = client.get(f"/api/v1/recognition/summary?location_id={loc_id}", headers=headers).json()
    assert summary["visitor_dashboard"]["unique_visitors"] == 1
    assert summary["visitor_dashboard"]["returning_visitors"] == 1
    assert summary["visitor_dashboard"]["total_visits"] == 2
    assert summary["visitor_dashboard"]["repeat_visit_frequency"] == 2.0
    assert len(summary["visitor_dashboard"]["visit_history"]) == 2
    assert summary["staff_dashboard"]["total_registered_staff"] == 1
    assert summary["staff_dashboard"]["staff_entry_events"] == 1
    assert summary["staff_dashboard"]["staff_visitor_contribution"] == 0
    assert summary["recognition_dashboard"]["low_confidence_matches"] == 1
    assert summary["recognition_dashboard"]["unmatched_detections"] == 2

    # Verify demo simulation endpoint preserves vector dimensions and works end-to-end
    sim_new = client.post(
        "/api/v1/recognition/simulate",
        headers=headers,
        json={"scenario": "new_visitor", "location_id": loc_id},
    )
    assert sim_new.status_code == 200
    assert sim_new.json()["classification"] == "visitor"

    # 5. Manager corrects misclassification & withdraws consent for VIS-0001
    det_id = summary["recent_detections"][0]["id"]
    reclass = client.post(
        f"/api/v1/recognition/events/{det_id}/reclassify",
        headers=headers,
        json={"new_classification": "staff", "staff_code": staff_code, "reason": "Confirmed staff"},
    )
    assert reclass.status_code == 200
    assert reclass.json()["classification"] == "staff"

    withdraw = client.post(
        "/api/v1/recognition/consent/withdraw",
        headers=headers,
        json={"subject_code": "VIS-0001", "reason": "Visitor opted out"},
    )
    assert withdraw.status_code == 200
    assert withdraw.json()["deleted_embeddings"] >= 1
