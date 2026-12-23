from communication.api_client import CloudApiClient
from config.settings import EdgeSettings


def send_heartbeat(
    settings: EdgeSettings,
    api_client: CloudApiClient,
    *,
    ai_fps: float = 28.0,
    hailo_status: str = "Active",
    camera_connected: bool = True,
    message: str = "Pi 5 edge pipeline healthy",
) -> dict:
    payload = {
        "device_id": settings.device_id,
        "camera_id": settings.camera_id,
        "location_id": settings.location_id,
        "status": "Online",
        "ai_fps": ai_fps,
        "hailo_status": hailo_status,
        "camera_connected": camera_connected,
        "message": message,
    }
    return api_client.post_json("/hardware/camera/heartbeat", payload, require_token=True)
