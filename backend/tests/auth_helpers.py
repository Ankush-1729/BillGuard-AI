from app.database.session import get_db
from app.main import app as fastapi_app
from app.models import User
from app.security.jwt import create_access_token
from app.security.passwords import hash_password


def _get_or_create_test_super_admin_headers() -> dict[str, str]:
    db_gen = fastapi_app.dependency_overrides[get_db]()
    db = next(db_gen)
    try:
        admin = db.query(User).filter(User.email == "test.superadmin@billguard.ai").first()
        if not admin:
            admin = User(
                email="test.superadmin@billguard.ai",
                full_name="Test Super Admin",
                hashed_password=hash_password("SuperAdmin@2026"),
                is_active=True,
                is_super_admin=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
        token = create_access_token(
            str(admin.id),
            {"portal": "super_admin", "is_super_admin": True, "email": admin.email},
        )
        return {"Authorization": f"Bearer {token}"}
    finally:
        try:
            next(db_gen)
        except StopIteration:
            pass


def register_and_approve_customer(
    client,
    *,
    full_name: str,
    email: str,
    password: str,
    company_name: str,
    industry: str = "Retail",
    plan_name: str = "Starter",
) -> dict:
    """Register a customer (starts pending), approve via Super Admin API, and return logged-in token payload."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "company_name": company_name,
            "industry": industry,
            "plan_name": plan_name,
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["requires_approval"] is True
    assert reg_data["access_token"] is None
    account_id = reg_data["user"]["account_id"]

    adm_headers = _get_or_create_test_super_admin_headers()
    app_res = client.patch(
        f"/api/v1/admin/approvals/{account_id}",
        headers=adm_headers,
        json={"approval_status": "approved"},
    )
    assert app_res.status_code == 200

    cust_login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert cust_login.status_code == 200
    return cust_login.json()
