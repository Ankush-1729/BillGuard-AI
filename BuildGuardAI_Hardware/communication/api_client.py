import json
from pathlib import Path
from typing import Any
import httpx

from config.settings import EdgeSettings
from communication.event_queue import PersistentEventQueue


class CloudApiClient:
    """HTTPS client for Raspberry Pi 5 -> BillGuard AI Cloud API with offline queue fallback."""

    def __init__(
        self,
        settings: EdgeSettings,
        queue: PersistentEventQueue | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self.queue = queue or PersistentEventQueue(settings.queue_db_path)
        self._client = http_client or httpx.Client(timeout=10.0, verify=settings.verify_tls)
        self._device_token: str | None = self._load_saved_token()

    def _load_saved_token(self) -> str | None:
        cred_path: Path = self.settings.credentials_file
        if not cred_path.exists():
            return None
        try:
            data = json.loads(cred_path.read_text(encoding="utf-8"))
            if data.get("device_id"):
                self.settings.device_id = data["device_id"]
            if data.get("location_id") is not None:
                self.settings.location_id = int(data["location_id"])
            return data.get("device_token")
        except Exception:
            return None

    def save_credentials(self, device_token: str, meta: dict[str, Any] | None = None) -> None:
        self._device_token = device_token
        cred_path: Path = self.settings.credentials_file
        cred_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "device_id": self.settings.device_id,
            "device_token": device_token,
            **(meta or {}),
        }
        cred_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @property
    def ws_base_url(self) -> str:
        base = self.settings.cloud_base_url.rstrip("/")
        if base.startswith("https://"):
            return "wss://" + base[len("https://") :]
        if base.startswith("http://"):
            return "ws://" + base[len("http://") :]
        return base

    def post_json(self, endpoint: str, payload: dict[str, Any], require_token: bool = True) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if require_token:
            if not self._device_token:
                raise RuntimeError("Device is not activated yet. Run device registration/activation first.")
            headers["X-Device-Token"] = self._device_token

        url = f"{self.settings.cloud_base_url}{endpoint}"
        resp = self._client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def send_or_queue_event(self, event_id: str, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        """
        Persist event locally first (zero data loss guarantee), then attempt immediate delivery.
        If offline or server unreachable, keeps the event queued for automatic exponential-backoff sync.
        """
        self.queue.enqueue(event_id, endpoint, payload)
        flushed = self.flush_queue(ignore_backoff=False)
        last_resp = flushed.get("last_response")
        return {
            "queued": True,
            "synced_now": flushed["delivered"] > 0,
            "pending": self.queue.pending_count(),
            "visitor_code": last_resp.get("visitor_code") if isinstance(last_resp, dict) else None,
            "match_outcome": last_resp.get("match_outcome") if isinstance(last_resp, dict) else None,
            "is_returning": bool(last_resp.get("is_returning")) if isinstance(last_resp, dict) else False,
            "visit_count": last_resp.get("visit_count") if isinstance(last_resp, dict) else None,
            "match_confidence": last_resp.get("match_confidence") if isinstance(last_resp, dict) else None,
            "photo_status": last_resp.get("photo_status") if isinstance(last_resp, dict) else None,
            "reconciled_occupancy": (
                last_resp.get("reconciled_occupancy")
                if isinstance(last_resp, dict)
                else None
            ),
        }

    def flush_queue(self, ignore_backoff: bool = False) -> dict[str, Any]:
        delivered = 0
        failed = 0
        last_response: dict[str, Any] | None = None
        for row in self.queue.due_events(limit=50, ignore_backoff=ignore_backoff):
            try:
                last_response = self.post_json(row["endpoint"], row["payload"], require_token=True)
                self.queue.mark_delivered(row["id"])
                delivered += 1
            except Exception:
                self.queue.mark_retry(row["id"], row["attempts"])
                failed += 1
                break  # Stop draining further when connectivity is down
        return {
            "delivered": delivered,
            "failed": failed,
            "pending": self.queue.pending_count(),
            "last_response": last_response,
        }
