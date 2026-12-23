from datetime import datetime, timezone
import uuid
from communication.api_client import CloudApiClient
from config.settings import EdgeSettings
from ai_processing.person_tracking import TrackedPerson


def emit_tracked_event(
    settings: EdgeSettings,
    api_client: CloudApiClient,
    tracked: TrackedPerson,
    *,
    event_id: str | None = None,
    visit_session_id: str | None = None,
    face_image_b64: str | None = None,
) -> dict:
    """Send entry/exit/staff telemetry through the local persistent queue."""
    eid = event_id or f"{settings.device_id}-{uuid.uuid4().hex[:10].upper()}"
    ts = datetime.now(timezone.utc).isoformat()

    if tracked.person_category == "staff" and tracked.staff_id:
        payload = {
            "device_id": settings.device_id,
            "camera_id": settings.camera_id,
            "location_id": settings.location_id,
            "events": [
                {
                    "event_id": eid,
                    "staff_id": tracked.staff_id,
                    "event_type": "staff_entry" if tracked.direction == "entry" else "staff_exit",
                    "track_id": tracked.track_id,
                    "confidence": tracked.confidence,
                    "timestamp": ts,
                }
            ],
        }
        return api_client.send_or_queue_event(eid, "/hardware/staff/events", payload)

    endpoint = "/hardware/visitor/entry" if tracked.direction == "entry" else "/hardware/visitor/exit"
    consent = settings.consent_identity_enabled and tracked.person_category == "visitor"
    payload = {
        "device_id": settings.device_id,
        "camera_id": settings.camera_id,
        "location_id": settings.location_id,
        "event_id": eid,
        "track_id": tracked.track_id,
        "pseudonymous_visitor_id": tracked.pseudonymous_visitor_id if consent else None,
        "visit_session_id": visit_session_id or f"SES-{tracked.track_id}",
        "consent_granted": consent,
        "confidence": tracked.confidence,
        "face_image_b64": face_image_b64 if (consent and tracked.direction == "entry") else None,
        "timestamp": ts,
    }
    return api_client.send_or_queue_event(eid, endpoint, payload)
