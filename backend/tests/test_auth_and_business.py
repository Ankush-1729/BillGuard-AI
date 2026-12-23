from tests.auth_helpers import register_and_approve_customer


def test_new_customer_blocked_until_super_admin_approves_account_and_subscription(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Pending Owner",
            "email": "pending.customer@example.com",
            "password": "StrongPassword123",
            "company_name": "Pending Retail Co",
            "industry": "Retail",
            "plan_name": "Growth Multi-Site",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["requires_approval"] is True
    assert reg_body["approval_status"] == "pending"
    assert reg_body["subscription_status"] == "pending"
    assert reg_body["access_token"] is None
    account_id = reg_body["user"]["account_id"]

    # Pending customer CANNOT log in or use dashboard before Super Admin approval
    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"email": "pending.customer@example.com", "password": "StrongPassword123"},
    )
    assert blocked_login.status_code == 403
    assert "pending Super Admin approval" in blocked_login.json()["detail"]

    # Super Admin approves customer & activates subscription
    adm = client.post(
        "/api/v1/admin/auth/login",
        json={"email": "admin@billguard.ai", "password": "SuperAdmin@2026", "portal": "super_admin"},
    )
    assert adm.status_code == 200
    adm_headers = {"Authorization": f"Bearer {adm.json()['access_token']}"}
    approvals = client.get("/api/v1/admin/approvals", headers=adm_headers).json()["items"]
    match = next(a for a in approvals if a["id"] == account_id)
    assert match["approval_status"] == "pending"
    assert match["subscription_status"] == "pending"
    assert match["plan_name"] == "Growth Multi-Site"

    approve_res = client.patch(
        f"/api/v1/admin/approvals/{account_id}",
        headers=adm_headers,
        json={"approval_status": "approved", "notes": "Subscription verified"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["approval_status"] == "approved"

    # Approved customer with active subscription CAN now log in and access dashboard APIs
    ok_login = client.post(
        "/api/v1/auth/login",
        json={"email": "pending.customer@example.com", "password": "StrongPassword123"},
    )
    assert ok_login.status_code == 200
    cust_headers = {"Authorization": f"Bearer {ok_login.json()['access_token']}"}
    assert client.get("/api/v1/locations", headers=cust_headers).status_code == 200
    billing = client.get("/api/v1/billing", headers=cust_headers).json()
    assert billing["subscription"]["plan_name"] == "Growth Multi-Site"
    assert billing["subscription"]["status"] == "active"

    # If Super Admin suspends the account, existing access token is blocked immediately
    client.patch(
        f"/api/v1/admin/approvals/{account_id}",
        headers=adm_headers,
        json={"approval_status": "suspended"},
    )
    assert client.get("/api/v1/locations", headers=cust_headers).status_code == 403


def test_register_login_refresh_and_password_reset(client):
    data = register_and_approve_customer(
        client,
        full_name="Riya Kapoor",
        email="riya@example.com",
        password="StrongPassword123",
        company_name="Kapoor Stores",
        industry="Retail",
    )
    assert data["user"]["role"] == "customer_account_owner"
    access = data["access_token"]
    refresh = data["refresh_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["email"] == "riya@example.com"

    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref.status_code == 200
    assert "access_token" in ref.json()

    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "riya@example.com"})
    assert forgot.status_code == 200
    reset_token = forgot.json()["dev_reset_token"]

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPassword456"},
    )
    assert reset.status_code == 200

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "riya@example.com", "password": "StrongPassword123"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "riya@example.com", "password": "NewStrongPassword456"},
    )
    assert good_login.status_code == 200


def test_tenant_isolation_and_location_manager_rbac(client):
    # Tenant A registers & gets approved
    reg_a = register_and_approve_customer(
        client,
        full_name="Owner A",
        email="ownera@example.com",
        password="PasswordA123",
        company_name="Alpha Group",
    )
    token_a = reg_a["access_token"]
    orgs_a = client.get("/api/v1/organizations", headers={"Authorization": f"Bearer {token_a}"}).json()
    org_a_id = orgs_a[0]["id"]

    loc1 = client.post(
        "/api/v1/locations",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "organization_id": org_a_id,
            "name": "Alpha Store 1",
            "city": "Bengaluru",
            "address": "MG Road",
            "pincode": "560001",
        },
    ).json()
    assert loc1["pincode"] == "560001"
    loc2 = client.post(
        "/api/v1/locations",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "organization_id": org_a_id,
            "name": "Route 42A Bus - KA01F1042",
            "industry": "Bus",
            "city": "Bengaluru",
            "address": "Majestic Corridor",
            "pincode": "560009",
        },
    ).json()
    assert loc2["industry"] == "Bus"

    # Tenant A adds a location_manager restricted to loc1 only (with 3-angle reference photos)
    added = client.post(
        "/api/v1/team",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "full_name": "Manager One",
            "email": "mgr1@example.com",
            "password": "ManagerPass123",
            "role": "location_manager",
            "allowed_location_ids": [loc1["id"]],
            "reference_photos": {
                "front": "data:image/png;base64,f",
                "left": "data:image/png;base64,l",
                "right": "data:image/png;base64,r",
            },
        },
    )
    assert added.status_code == 201
    assert added.json()["has_reference_photos"] is True

    # Manager logs in and can ONLY see loc1, and CANNOT create organizations
    mgr_login = client.post(
        "/api/v1/auth/login",
        json={"email": "mgr1@example.com", "password": "ManagerPass123"},
    ).json()
    mgr_token = mgr_login["access_token"]
    mgr_locs = client.get("/api/v1/locations", headers={"Authorization": f"Bearer {mgr_token}"}).json()
    assert [l["id"] for l in mgr_locs] == [loc1["id"]]
    assert loc2["id"] not in [l["id"] for l in mgr_locs]

    forbidden_org = client.post(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={"name": "Unauthorized Org"},
    )
    assert forbidden_org.status_code == 403

    # Tenant B registers & gets approved, must see 0 of Tenant A's locations
    reg_b = register_and_approve_customer(
        client,
        full_name="Owner B",
        email="ownerb@example.com",
        password="PasswordB123",
        company_name="Beta Group",
    )
    token_b = reg_b["access_token"]
    locs_b = client.get("/api/v1/locations", headers={"Authorization": f"Bearer {token_b}"}).json()
    assert locs_b == []


def test_demo_login_and_billing(client):
    res = client.post("/api/v1/auth/demo-login")
    assert res.status_code == 200
    token = res.json()["access_token"]
    locs = client.get("/api/v1/locations", headers={"Authorization": f"Bearer {token}"}).json()
    assert len(locs) == 3

    billing = client.get("/api/v1/billing", headers={"Authorization": f"Bearer {token}"}).json()
    assert billing["usage"]["registered_locations"] == 3
    assert billing["usage"]["connected_cameras"] == 0
