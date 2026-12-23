import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass
class EdgeSettings:
    cloud_base_url: str
    device_id: str
    registration_code: str
    location_id: int | None
    camera_id: str
    hardware_model: str
    credentials_file: Path
    queue_db_path: Path
    heartbeat_interval_sec: int
    health_interval_sec: int
    consent_identity_enabled: bool
    verify_tls: bool


def load_settings() -> EdgeSettings:
    base_url = os.getenv("BILLGUARD_CLOUD_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")
    loc_raw = os.getenv("LOCATION_ID", "").strip()
    return EdgeSettings(
        cloud_base_url=base_url,
        device_id=os.getenv("DEVICE_ID", "BG-PI-001").strip(),
        registration_code=os.getenv("REGISTRATION_CODE", "").strip(),
        location_id=int(loc_raw) if loc_raw.isdigit() else None,
        camera_id=os.getenv("CAMERA_ID", "BG-CAM-001").strip(),
        hardware_model=os.getenv("HARDWARE_MODEL", "Raspberry Pi 5 (8GB) + Hailo-8L").strip(),
        credentials_file=Path(os.getenv("CREDENTIALS_FILE", str(BASE_DIR / "config" / "device_credentials.json"))),
        queue_db_path=Path(os.getenv("QUEUE_DB_PATH", str(BASE_DIR / "logs" / "offline_events.db"))),
        heartbeat_interval_sec=int(os.getenv("HEARTBEAT_INTERVAL_SEC", "30")),
        health_interval_sec=int(os.getenv("HEALTH_INTERVAL_SEC", "60")),
        consent_identity_enabled=os.getenv("CONSENT_IDENTITY_ENABLED", "true").lower() == "true",
        verify_tls=os.getenv("VERIFY_TLS", "true").lower() == "true",
    )
