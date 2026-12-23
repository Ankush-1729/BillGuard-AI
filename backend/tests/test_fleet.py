def _demo_customer_headers(client):
    res = client.post("/api/v1/auth/demo-login")
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _super_admin_headers(client):
    res = client.post("/api/v1/admin/auth/demo-login")
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_150_bus_scale_quota_and_super_admin_scaling(client):
    headers = _demo_customer_headers(client)
    dash = client.get("/api/v1/fleet/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["fleet"]["registered_buses_total"] == 0
    assert dash.json()["fleet"]["max_buses"] == 150

    # Bulk register 150 buses on one transport company account
    bulk = client.post(
        "/api/v1/fleet/buses/bulk",
        headers=headers,
        json={
            "count": 150,
            "registration_prefix": "KA-51-BG-",
            "start_number": 2001,
            "bus_name_prefix": "State Transit Coach",
            "bus_type": "AC City Coach",
            "seating_capacity": 45,
        },
    )
    assert bulk.status_code == 201
    assert bulk.json()["total_buses_now"] == 150

    # Attempting 151st bus hits account quota honestly (403)
    over = client.post(
        "/api/v1/fleet/buses",
        headers=headers,
        json={
            "registration_number": "KA-51-OVER-151",
            "bus_name": "Overflow Bus",
        },
    )
    assert over.status_code == 403

    # Super Admin scales max_buses to 250 for this transport company
    admin_headers = _super_admin_headers(client)
    subs = client.get("/api/v1/admin/subscriptions", headers=admin_headers).json()["items"]
    apex_sub = next(s for s in subs if "Apex" in s["customer_name"])
    up = client.patch(
        f"/api/v1/admin/subscriptions/{apex_sub['id']}",
        headers=admin_headers,
        json={"max_buses": 250},
    )
    assert up.status_code == 200
    assert up.json()["max_buses"] == 250

    # Now 151st bus registers cleanly
    ok_151 = client.post(
        "/api/v1/fleet/buses",
        headers=headers,
        json={
            "registration_number": "KA-51-BG-9151",
            "bus_name": "Expanded Fleet Coach 151",
        },
    )
    assert ok_151.status_code == 201


def test_crew_assignments_gps_ai_separation_and_ticketing(client):
    headers = _demo_customer_headers(client)

    # Register a real route and two buses (no dummy pre-seeded data)
    route_res = client.post(
        "/api/v1/fleet/routes",
        headers=headers,
        json={
            "route_number": "R-101",
            "origin": "Majestic Terminal",
            "destination": "Airport Hub",
            "planned_duration_min": 60,
            "distance_km": 32.0,
            "stops": [
                {"stop_order": 1, "stop_name": "Majestic Terminal", "latitude": 12.9767, "longitude": 77.5713, "eta_offset_min": 0},
                {"stop_order": 2, "stop_name": "Airport Hub", "latitude": 13.1986, "longitude": 77.7066, "eta_offset_min": 60},
            ],
        },
    )
    assert route_res.status_code == 201
    route_id = route_res.json()["id"]

    bus1 = client.post(
        "/api/v1/fleet/buses",
        headers=headers,
        json={
            "registration_number": "KA-01-REAL-101",
            "bus_name": "Airport Coach 101",
            "assigned_route_id": route_id,
        },
    ).json()

    bus2 = client.post(
        "/api/v1/fleet/buses",
        headers=headers,
        json={
            "registration_number": "KA-01-REAL-102",
            "bus_name": "Reserve Coach 102",
        },
    ).json()

    dash = client.get("/api/v1/fleet/dashboard", headers=headers).json()
    buses = dash["buses"]
    unlinked_bus = next(b for b in buses if b["id"] == bus2["id"])
    assert unlinked_bus["gps_health"] == "No GPS Signal"

    # Send GPS ping for bus1 and verify coordinate & history update
    ping = client.post(
        "/api/v1/fleet/gps/ping",
        headers=headers,
        json={
            "bus_id": bus1["id"],
            "latitude": 13.0811,
            "longitude": 77.6122,
            "speed_kmph": 44.2,
            "movement_status": "running",
            "source_type": "gps_device",
        },
    )
    assert ping.status_code == 201
    hist = client.get(f"/api/v1/fleet/gps/history/{bus1['id']}", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["events"]) == 1

    # Register two drivers & reassign dynamically while retaining previous history
    drv1 = client.post(
        "/api/v1/fleet/drivers",
        headers=headers,
        json={
            "employee_id": "DRV-TEST-08",
            "full_name": "Suresh Kumar",
            "contact_number": "+91-98800-11111",
            "license_number": "KA02-20210011223",
        },
    ).json()
    drv2 = client.post(
        "/api/v1/fleet/drivers",
        headers=headers,
        json={
            "employee_id": "DRV-TEST-09",
            "full_name": "Karthik Rao",
            "contact_number": "+91-98800-12345",
            "license_number": "KA02-20220011223",
        },
    ).json()

    assert client.post(
        "/api/v1/fleet/assignments",
        headers=headers,
        json={"bus_id": bus1["id"], "driver_id": drv1["id"], "notes": "Morning airport shift"},
    ).status_code == 201
    assert client.post(
        "/api/v1/fleet/assignments",
        headers=headers,
        json={"bus_id": bus1["id"], "driver_id": drv2["id"], "notes": "Evening airport shift"},
    ).status_code == 201

    crew = client.get("/api/v1/fleet/drivers", headers=headers).json()
    bus1_history = [h for h in crew["assignment_history"] if h["bus_registration"] == bus1["registration_number"] and h["role"] == "Driver"]
    assert any(h["is_current"] for h in bus1_history)
    assert any(not h["is_current"] for h in bus1_history)

    # Passenger vs Driver/Conductor AI count separation
    staff_ev = client.post(
        "/api/v1/fleet/intelligence/events",
        headers=headers,
        json={"bus_id": bus1["id"], "person_role": "driver", "event_type": "shift_check", "count": 1},
    )
    assert staff_ev.status_code == 201
    assert staff_ev.json()["staff_excluded"] is True
    assert staff_ev.json()["current_occupancy"] == 0

    pax_ev = client.post(
        "/api/v1/fleet/intelligence/events",
        headers=headers,
        json={"bus_id": bus1["id"], "person_role": "passenger", "event_type": "board", "count": 4},
    )
    assert pax_ev.status_code == 201
    assert pax_ev.json()["staff_excluded"] is False
    assert pax_ev.json()["current_occupancy"] == 4

    # POS ticketing sale & refund
    tkt = client.post(
        "/api/v1/fleet/ticketing/transactions",
        headers=headers,
        json={
            "bus_id": bus1["id"],
            "gross_amount_inr": 600,
            "refund_amount_inr": 100,
            "ticket_count": 5,
            "status": "completed",
            "payment_method": "UPI",
        },
    )
    assert tkt.status_code == 201
    assert tkt.json()["net_amount_inr"] == 500.0


def test_driver_scoped_permissions_and_tenant_isolation(client):
    owner_headers = _demo_customer_headers(client)

    # Create two buses and one driver user account assigned to bus1 only
    bus1 = client.post(
        "/api/v1/fleet/buses",
        headers=owner_headers,
        json={"registration_number": "KA-01-RBAC-01", "bus_name": "Assigned Bus"},
    ).json()
    client.post(
        "/api/v1/fleet/buses",
        headers=owner_headers,
        json={"registration_number": "KA-01-RBAC-02", "bus_name": "Other Bus"},
    )

    drv_user = client.post(
        "/api/v1/fleet/team",
        headers=owner_headers,
        json={
            "full_name": "Scoped Driver",
            "email": "driver.scoped@apexhospitality.in",
            "password": "DriverPass@2026",
            "role": "driver",
            "employee_id": "DRV-RBAC-01",
            "contact_number": "+91-90000-00001",
            "license_number": "KA01-RBAC-2026",
        },
    )
    assert drv_user.status_code == 201

    drivers_list = client.get("/api/v1/fleet/drivers", headers=owner_headers).json()["drivers"]
    drv = next(d for d in drivers_list if d["employee_id"] == "DRV-RBAC-01")
    assert client.post(
        "/api/v1/fleet/assignments",
        headers=owner_headers,
        json={"bus_id": bus1["id"], "driver_id": drv["id"]},
    ).status_code == 201

    drv_login = client.post(
        "/api/v1/auth/login",
        json={"email": "driver.scoped@apexhospitality.in", "password": "DriverPass@2026"},
    )
    assert drv_login.status_code == 200
    drv_headers = {"Authorization": f"Bearer {drv_login.json()['access_token']}"}

    drv_dash = client.get("/api/v1/fleet/dashboard", headers=drv_headers)
    assert drv_dash.status_code == 200
    assert drv_dash.json()["role_scoped"] is True
    assert drv_dash.json()["kpis"]["total_ticket_revenue_inr"] is None
    assert len(drv_dash.json()["buses"]) == 1  # Strictly assigned bus only
    assert drv_dash.json()["buses"][0]["id"] == bus1["id"]

    # Driver cannot access financial ticketing ledger, team creation, or bus creation
    assert client.get("/api/v1/fleet/ticketing", headers=drv_headers).status_code == 403
    assert client.get("/api/v1/fleet/team", headers=drv_headers).status_code == 403
    assert client.post(
        "/api/v1/fleet/buses",
        headers=drv_headers,
        json={"registration_number": "KA-99-DENY", "bus_name": "Unauthorized"},
    ).status_code == 403
