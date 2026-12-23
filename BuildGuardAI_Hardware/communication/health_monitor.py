from pathlib import Path
from communication.api_client import CloudApiClient
from config.settings import EdgeSettings

try:
    import psutil
except ImportError:
    psutil = None


def read_pi_metrics() -> dict:
    """Read CPU temperature, CPU %, and RAM % safely (falls back cleanly off-Pi)."""
    cpu_temp_c = None
    thermal_file = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal_file.exists():
        try:
            cpu_temp_c = round(int(thermal_file.read_text().strip()) / 1000.0, 1)
        except Exception:
            cpu_temp_c = None

    cpu_pct = round(float(psutil.cpu_percent(interval=0.1)), 1) if psutil else 18.5
    ram_pct = round(float(psutil.virtual_memory().percent), 1) if psutil else 42.0
    return {
        "cpu_temp_c": cpu_temp_c if cpu_temp_c is not None else 49.5,
        "cpu_usage_pct": cpu_pct,
        "ram_usage_pct": ram_pct,
    }


def send_health_report(
    settings: EdgeSettings,
    api_client: CloudApiClient,
    *,
    ai_fps: float = 28.0,
    camera_connected: bool = True,
    hailo_status: str = "Active",
    error_message: str | None = None,
) -> dict:
    metrics = read_pi_metrics()
    payload = {
        "device_id": settings.device_id,
        "location_id": settings.location_id,
        "status": "Error" if error_message else "Online",
        "cpu_temp_c": metrics["cpu_temp_c"],
        "cpu_usage_pct": metrics["cpu_usage_pct"],
        "ram_usage_pct": metrics["ram_usage_pct"],
        "ai_fps": ai_fps,
        "camera_connected": camera_connected,
        "hailo_status": hailo_status,
        "error_message": error_message,
    }
    return api_client.post_json("/hardware/health", payload, require_token=True)
