def _get_admin_headers(client):
    res = client.post("/api/v1/admin/auth/demo-login")
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _get_customer_headers(client):
    res = client.post("/api/v1/auth/demo-login")
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _get_tech_headers(client):
    res = client.post(
        "/api/v1/admin/auth/tech-login",
        json={"email": "tech@billguard.ai", "password": "TechPass@2026"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["admin"]["assigned_project_ids"]


def test_admin_endpoints_reject_customer_tokens(client):
    cust_headers = _get_customer_headers(client)
    for path in (
        "/api/v1/admin/dashboard/summary",
        "/api/v1/admin/customers",
        "/api/v1/admin/approvals",
        "/api/v1/admin/orders",
        "/api/v1/admin/revenue",
        "/api/v1/admin/expenses",
        "/api/v1/admin/teams",
        "/api/v1/admin/projects",
        "/api/v1/admin/subscriptions",
        "/api/v1/admin/support",
        "/api/v1/admin/settings",
        "/api/v1/admin/audit-logs",
    ):
        res = client.get(path, headers=cust_headers)
        assert res.status_code == 403, f"Expected 403 on {path} for customer JWT, got {res.status_code}"


def test_super_admin_dashboard_approvals_orders_finance_and_audit(client):
    headers = _get_admin_headers(client)

    dash = client.get("/api/v1/admin/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert dash.json()["has_demo_data"] is True
    assert kpis["total_customers"] >= 2
    assert kpis["pending_approvals"] == 1
    assert kpis["active_subscriptions"] >= 1
    assert kpis["total_orders"] >= 2
    assert kpis["monthly_recurring_revenue_inr"] == 14999.0
    assert kpis["collected_revenue_inr"] == 78999.0  # 14999 paid invoice + 64000 paid order
    assert kpis["total_expenses_inr"] == 22300.0  # 12500 + 9800
    assert kpis["net_profit_inr"] == 56699.0

    # Approve the pending customer account
    pending_id = dash.json()["pending_accounts"][0]["id"]
    app_res = client.patch(
        f"/api/v1/admin/approvals/{pending_id}",
        headers=headers,
        json={"approval_status": "approved", "notes": "KYC verified locally"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["approval_status"] == "approved"

    # Create and update an order
    ord_res = client.post(
        "/api/v1/admin/orders",
        headers=headers,
        json={
            "account_id": pending_id,
            "order_type": "hardware_kit",
            "description": "2x Bus Gateway Kits",
            "amount_inr": 30000,
            "payment_status": "pending",
            "order_status": "approved",
        },
    )
    assert ord_res.status_code == 201
    order_id = ord_res.json()["id"]

    upd_ord = client.patch(
        f"/api/v1/admin/orders/{order_id}",
        headers=headers,
        json={"payment_status": "paid", "order_status": "fulfilled"},
    )
    assert upd_ord.status_code == 200
    assert upd_ord.json()["order_status"] == "fulfilled"

    # Create an expense
    exp_res = client.post(
        "/api/v1/admin/expenses",
        headers=headers,
        json={
            "category": "Field Installation",
            "vendor": "NorthGrid Tech Services",
            "description": "Technician travel & mounting",
            "amount_inr": 4500,
            "incurred_date": "2026-12-17",
            "status": "paid",
        },
    )
    assert exp_res.status_code == 201

    # Record payment for pending invoice
    rev_before = client.get("/api/v1/admin/revenue", headers=headers).json()
    pending_inv = next(i for i in rev_before["invoices"] if i["status"] == "Pending")
    pay_res = client.post(
        "/api/v1/admin/revenue/payments",
        headers=headers,
        json={
            "account_id": pending_inv["account_id"],
            "invoice_id": pending_inv["id"],
            "amount_inr": pending_inv["amount_inr"],
            "provider": "NEFT Transfer",
            "status": "succeeded",
        },
    )
    assert pay_res.status_code == 201
    assert pay_res.json()["invoice_status"] == "Paid"

    # Verify audit trail captured all critical actions
    logs_res = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert logs_res.status_code == 200
    actions = {item["action"] for item in logs_res.json()["items"]}
    assert "admin.customer_approved" in actions
    assert "admin.order_created" in actions
    assert "admin.order_updated" in actions
    assert "admin.expense_created" in actions
    assert "admin.payment_recorded" in actions

    # Suspending a customer blocks customer login cleanly
    susp_res = client.patch(
        f"/api/v1/admin/approvals/{pending_id}",
        headers=headers,
        json={"approval_status": "suspended", "notes": "Overdue KYC check"},
    )
    assert susp_res.status_code == 200
    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"email": "fleet.ops@metrotransit.demo", "password": "DemoFleet@2026"},
    )
    assert blocked_login.status_code == 403


def test_technical_team_project_scoping_and_admin_modules(client):
    admin_headers = _get_admin_headers(client)
    tech_headers, assigned_ids = _get_tech_headers(client)
    assert len(assigned_ids) == 1

    # Super admin sees all projects (>=2), tech sees ONLY assigned project
    all_projects = client.get("/api/v1/admin/projects", headers=admin_headers).json()["items"]
    assert len(all_projects) >= 2
    tech_projects = client.get("/api/v1/admin/projects", headers=tech_headers).json()["items"]
    assert len(tech_projects) == 1
    assert tech_projects[0]["id"] == assigned_ids[0]

    unassigned = next(p for p in all_projects if p["id"] not in assigned_ids)
    # Tech cannot read or update unassigned project
    assert client.get(f"/api/v1/admin/projects/{unassigned['id']}", headers=tech_headers).status_code == 403
    assert client.patch(
        f"/api/v1/admin/projects/{unassigned['id']}",
        headers=tech_headers,
        json={"status": "completed"},
    ).status_code == 403

    # Tech can update status on assigned project, but cannot reassign team
    ok_patch = client.patch(
        f"/api/v1/admin/projects/{assigned_ids[0]}",
        headers=tech_headers,
        json={"status": "completed"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["status"] == "completed"

    forbidden_reassign = client.patch(
        f"/api/v1/admin/projects/{assigned_ids[0]}",
        headers=tech_headers,
        json={"assigned_team_id": 2},
    )
    assert forbidden_reassign.status_code == 403

    # Tech cannot access customer financial/admin-only modules
    assert client.get("/api/v1/admin/revenue", headers=tech_headers).status_code == 403
    assert client.get("/api/v1/admin/customers", headers=tech_headers).status_code == 403

    # Subscriptions, Support, Teams, and Settings endpoints for Super Admin
    subs = client.get("/api/v1/admin/subscriptions", headers=admin_headers).json()["items"]
    assert len(subs) >= 2
    sub_upd = client.patch(
        f"/api/v1/admin/subscriptions/{subs[0]['id']}",
        headers=admin_headers,
        json={"max_cameras": 20},
    )
    assert sub_upd.status_code == 200

    tickets = client.get("/api/v1/admin/support", headers=admin_headers).json()["items"]
    assert len(tickets) >= 2
    t_upd = client.patch(
        f"/api/v1/admin/support/{tickets[0]['id']}",
        headers=admin_headers,
        json={"status": "resolved"},
    )
    assert t_upd.status_code == 200

    settings_res = client.get("/api/v1/admin/settings", headers=admin_headers)
    assert settings_res.status_code == 200
    assert len(settings_res.json()["items"]) >= 3
    put_res = client.put(
        "/api/v1/admin/settings/onboarding_policy",
        headers=admin_headers,
        json={"value_json": {"require_manual_approval": True, "default_trial_days": 21}},
    )
    assert put_res.status_code == 200
    assert put_res.json()["value_json"]["default_trial_days"] == 21
