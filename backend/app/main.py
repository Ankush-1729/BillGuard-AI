from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.database.session import Base, SessionLocal, engine
import app.models  # noqa: F401 - ensures all ORM models are registered on Base.metadata

settings = get_settings()


def _ensure_column_migrations() -> None:
    """Safely add new optional columns to existing dev tables without dropping data."""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    if "locations" in table_names:
        cols = {c["name"] for c in inspector.get_columns("locations")}
        if "pincode" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE locations ADD COLUMN pincode VARCHAR(16)"))
    if "accounts" in table_names:
        acc_cols = {c["name"] for c in inspector.get_columns("accounts")}
        with engine.begin() as conn:
            if "approval_status" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN approval_status VARCHAR(30) DEFAULT 'approved' NOT NULL")
                )
            if "notes" not in acc_cols:
                conn.execute(text("ALTER TABLE accounts ADD COLUMN notes VARCHAR(255)"))
            if "photo_retention_days" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN photo_retention_days INTEGER DEFAULT 7 NOT NULL")
                )
            if "embedding_retention_mode" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN embedding_retention_mode VARCHAR(16) DEFAULT 'mode_b' NOT NULL")
                )
            if "biometric_policy_authorized" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN biometric_policy_authorized BOOLEAN DEFAULT 0 NOT NULL")
                )
            if "privacy_notice_version" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN privacy_notice_version VARCHAR(32) DEFAULT 'v1.0' NOT NULL")
                )
            if "privacy_notice_accepted_at" not in acc_cols:
                conn.execute(text("ALTER TABLE accounts ADD COLUMN privacy_notice_accepted_at DATETIME"))
            if "privacy_notice_accepted_by_user_id" not in acc_cols:
                conn.execute(text("ALTER TABLE accounts ADD COLUMN privacy_notice_accepted_by_user_id INTEGER"))
            if "last_retention_cleanup_at" not in acc_cols:
                conn.execute(text("ALTER TABLE accounts ADD COLUMN last_retention_cleanup_at DATETIME"))
            if "last_retention_cleanup_status" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN last_retention_cleanup_status VARCHAR(40) DEFAULT 'idle' NOT NULL")
                )
            if "last_retention_cleanup_error" not in acc_cols:
                conn.execute(text("ALTER TABLE accounts ADD COLUMN last_retention_cleanup_error VARCHAR(255)"))
            if "total_expired_photos_deleted" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN total_expired_photos_deleted INTEGER DEFAULT 0 NOT NULL")
                )
            if "total_expired_embeddings_deleted" not in acc_cols:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN total_expired_embeddings_deleted INTEGER DEFAULT 0 NOT NULL")
                )
    if "visitor_profiles" in table_names:
        vis_cols = {c["name"] for c in inspector.get_columns("visitor_profiles")}
        with engine.begin() as conn:
            if "photo_storage_ref" not in vis_cols:
                conn.execute(text("ALTER TABLE visitor_profiles ADD COLUMN photo_storage_ref VARCHAR(255)"))
            if "photo_captured_at" not in vis_cols:
                conn.execute(text("ALTER TABLE visitor_profiles ADD COLUMN photo_captured_at DATETIME"))
            if "photo_expires_at" not in vis_cols:
                conn.execute(text("ALTER TABLE visitor_profiles ADD COLUMN photo_expires_at DATETIME"))
            if "photo_status" not in vis_cols:
                conn.execute(
                    text("ALTER TABLE visitor_profiles ADD COLUMN photo_status VARCHAR(32) DEFAULT 'none' NOT NULL")
                )
            if "photo_delete_attempts" not in vis_cols:
                conn.execute(
                    text("ALTER TABLE visitor_profiles ADD COLUMN photo_delete_attempts INTEGER DEFAULT 0 NOT NULL")
                )
            if "photo_deleted_at" not in vis_cols:
                conn.execute(text("ALTER TABLE visitor_profiles ADD COLUMN photo_deleted_at DATETIME"))
            if "photo_last_error" not in vis_cols:
                conn.execute(text("ALTER TABLE visitor_profiles ADD COLUMN photo_last_error VARCHAR(255)"))
            if "verification_status" not in vis_cols:
                conn.execute(
                    text("ALTER TABLE visitor_profiles ADD COLUMN verification_status VARCHAR(32) DEFAULT 'verified' NOT NULL")
                )
            if "merged_into_visitor_id" not in vis_cols:
                conn.execute(text("ALTER TABLE visitor_profiles ADD COLUMN merged_into_visitor_id INTEGER"))
    if "face_embeddings" in table_names:
        emb_cols = {c["name"] for c in inspector.get_columns("face_embeddings")}
        with engine.begin() as conn:
            if "is_active" not in emb_cols:
                conn.execute(text("ALTER TABLE face_embeddings ADD COLUMN is_active BOOLEAN DEFAULT 1 NOT NULL"))
    if "consent_records" in table_names:
        con_cols = {c["name"] for c in inspector.get_columns("consent_records")}
        with engine.begin() as conn:
            if "scope" not in con_cols:
                conn.execute(
                    text("ALTER TABLE consent_records ADD COLUMN scope VARCHAR(50) DEFAULT 'biometric_recognition' NOT NULL")
                )
            if "location_id" not in con_cols:
                conn.execute(text("ALTER TABLE consent_records ADD COLUMN location_id INTEGER"))
    if "subscriptions" in table_names:
        sub_cols = {c["name"] for c in inspector.get_columns("subscriptions")}
        if "max_buses" not in sub_cols:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE subscriptions ADD COLUMN max_buses INTEGER DEFAULT 150 NOT NULL")
                )
    if "devices" in table_names:
        dev_cols = {c["name"] for c in inspector.get_columns("devices")}
        with engine.begin() as conn:
            if "hardware_model" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN hardware_model VARCHAR(120)"))
            if "installation_notes" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN installation_notes VARCHAR(255)"))
            if "bus_id" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN bus_id INTEGER"))
            if "registration_code_hash" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN registration_code_hash VARCHAR(128)"))
            if "registration_expires_at" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN registration_expires_at DATETIME"))
            if "activated_at" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN activated_at DATETIME"))
            if "connection_method" not in dev_cols:
                conn.execute(
                    text("ALTER TABLE devices ADD COLUMN connection_method VARCHAR(40) DEFAULT 'ip_cctv_stream' NOT NULL")
                )
            if "ip_address" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN ip_address VARCHAR(64)"))
            if "network_access_mode" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN network_access_mode VARCHAR(40)"))
            if "camera_index" not in dev_cols:
                conn.execute(text("ALTER TABLE devices ADD COLUMN camera_index INTEGER"))
    if "cameras" in table_names:
        cam_cols = {c["name"] for c in inspector.get_columns("cameras")}
        with engine.begin() as conn:
            if "rtsp_credentials_encrypted" not in cam_cols:
                conn.execute(text("ALTER TABLE cameras ADD COLUMN rtsp_credentials_encrypted TEXT"))


def _resume_online_ip_streams() -> None:
    """Resume already-verified Online IP CCTV / HTTP streams after backend restart."""
    from app.models import Camera, Device
    from app.services.rtsp_manager import build_authenticated_rtsp_url, rtsp_worker_manager

    db = SessionLocal()
    try:
        rows = (
            db.query(Device, Camera)
            .join(Camera, Camera.device_id == Device.id)
            .filter(
                Device.connection_method == "ip_cctv_stream",
                Device.status == "Online",
                Device.is_demo.is_(False),
                Camera.rtsp_endpoint_encrypted.isnot(None),
            )
            .all()
        )
        for device, camera in rows:
            auth_url = build_authenticated_rtsp_url(camera)
            if auth_url:
                rtsp_worker_manager.start_stream(
                    device_id=device.id,
                    device_code=device.device_code,
                    account_id=device.account_id,
                    location_id=device.location_id,
                    camera_id=camera.id,
                    rtsp_url=auth_url,
                )
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.services.retention_service import retention_cleanup_scheduler

    Base.metadata.create_all(bind=engine)
    _ensure_column_migrations()
    if not os.getenv("PYTEST_CURRENT_TEST"):
        _resume_online_ip_streams()
        retention_cleanup_scheduler.start()
    yield
    if not os.getenv("PYTEST_CURRENT_TEST"):
        await retention_cleanup_scheduler.stop()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Multi-tenant Visitor Intelligence, Camera Telemetry, and Dual-POS Analytics API.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "api_prefix": settings.API_V1_PREFIX,
        "environment": settings.APP_ENV,
    }
