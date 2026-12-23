"""
Modular Edge AI Camera Counter (YOLO + OpenCV).

Uses lazy imports for ultralytics/cv2 so the core FastAPI API server stays lightweight
and runs even when edge vision packages are installed only on camera worker nodes.
"""

from datetime import datetime, timezone
import uuid
import httpx


class VisionStreamCounter:
    def __init__(
        self,
        *,
        api_base_url: str,
        device_code: str,
        device_token: str,
        rtsp_url: str,
        model_path: str = "yolov8n.pt",
    ) -> None:
        self.api_base_url = api_base_url.rstrip("/")
        self.device_code = device_code
        self.device_token = device_token
        self.rtsp_url = rtsp_url
        self.model_path = model_path

    def send_heartbeat(self, *, status: str = "Online", fps: float = 15.0, message: str = "Stream healthy") -> dict:
        headers = {"X-Device-Token": self.device_token}
        payload = {
            "device_code": self.device_code,
            "status": status,
            "fps": fps,
            "message": message,
        }
        resp = httpx.post(f"{self.api_base_url}/camera/heartbeat", json=payload, headers=headers, timeout=10.0)
        resp.raise_for_status()
        return resp.json()

    def send_visitor_counts(self, *, entries: int, exits: int, occupancy_estimate: int | None = None) -> dict:
        headers = {"X-Device-Token": self.device_token}
        payload = {
            "device_code": self.device_code,
            "events": [
                {
                    "external_event_id": f"{self.device_code}-{uuid.uuid4().hex[:12]}",
                    "entries_count": entries,
                    "exits_count": exits,
                    "occupancy_estimate": occupancy_estimate,
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
        }
        resp = httpx.post(f"{self.api_base_url}/camera/events", json=payload, headers=headers, timeout=10.0)
        resp.raise_for_status()
        return resp.json()

    def run_frame_sample(self) -> int:
        """
        Inspect a single RTSP frame with OpenCV + YOLO and return detected person count.
        Requires `backend/requirements-ai.txt`.
        """
        import cv2  # type: ignore
        from ultralytics import YOLO  # type: ignore

        model = YOLO(self.model_path)
        cap = cv2.VideoCapture(self.rtsp_url)
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            raise RuntimeError("Unable to read frame from RTSP stream.")

        results = model(frame, classes=[0], verbose=False)  # class 0 = person in COCO
        person_count = sum(len(r.boxes) for r in results)
        return int(person_count)
