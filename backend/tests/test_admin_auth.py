from app.models import AuditLog


def test_super_admin_login_and_me_and_audit(client, db_session):
    # Demo admin login triggers idempotent seed & returns super_admin token
    res = client.post("/api/v1/admin/auth/demo-login")
    assert res.status_code == 200
    body = res.json()
    assert body["admin"]["email"] == "admin@billguard.ai"
    assert body["admin"]["portal"] == "super_admin"
    assert body["admin"]["is_super_admin"] is True

    # Real password login for super admin also works
    login_res = client.post(
        "/api/v1/admin/auth/login",
        json={"email": "admin@billguard.ai", "password": "SuperAdmin@2026"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    refresh = login_res.json()["refresh_token"]

    me_res = client.get(
        "/api/v1/admin/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["is_super_admin"] is True

    # Refresh works with super_admin refresh token
    ref_res = client.post(
        "/api/v1/admin/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert ref_res.status_code == 200
    assert ref_res.json()["admin"]["portal"] == "super_admin"

    # Audit log recorded
    logs = db_session.query(AuditLog).filter(AuditLog.action == "admin.login").all()
    assert len(logs) >= 1


def test_customer_cannot_access_super_admin_portal(client, db_session):
    # Trigger demo seed + customer workspace
    cust_res = client.post("/api/v1/auth/demo-login")
    assert cust_res.status_code == 200
    cust_access = cust_res.json()["access_token"]
    cust_refresh = cust_res.json()["refresh_token"]

    # Customer JWT rejected on /admin/auth/me
    me_res = client.get(
        "/api/v1/admin/auth/me",
        headers={"Authorization": f"Bearer {cust_access}"},
    )
    assert me_res.status_code == 403

    # Customer refresh token rejected on /admin/auth/refresh
    ref_res = client.post(
        "/api/v1/admin/auth/refresh",
        json={"refresh_token": cust_refresh},
    )
    assert ref_res.status_code == 403

    # Customer credentials rejected on /admin/auth/login
    denied_res = client.post(
        "/api/v1/admin/auth/login",
        json={"email": "aarav@apexhospitality.in", "password": "DemoPass@2026"},
    )
    assert denied_res.status_code == 403
    denied_log = db_session.query(AuditLog).filter(AuditLog.action == "admin.login_denied").first()
    assert denied_log is not None


def test_tech_engineer_login_is_scoped_and_non_super_admin(client):
    res = client.post(
        "/api/v1/admin/auth/tech-login",
        json={"email": "tech@billguard.ai", "password": "TechPass@2026"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["admin"]["portal"] == "admin_tech"
    assert data["admin"]["is_super_admin"] is False
    assert isinstance(data["admin"]["assigned_project_ids"], list)
    assert len(data["admin"]["assigned_project_ids"]) == 1
