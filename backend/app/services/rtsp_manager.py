from __future__ import annotations

import ipaddress
import math
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import quote, urlparse, urlunparse

from app.database.session import SessionLocal
from app.integrations.vision.face_detector import FaceDetector
from app.integrations.vision.person_detector import PersonDetector
from app.integrations.vision.person_tracker import PersonTracker
from app.models.devices import Camera, CameraHealth, Device
from app.models.hardware import DeviceHealthLog
from app.security.encryption import decrypt_json, decrypt_secret
from app.services.hardware_service import (
    mark_device_connection_transition,
    reconcile_location_occupancy,
    record_visitor_entry_or_exit,
)
from app.services.live_stream import live_event_broker, live_frame_relay


def is_private_or_local_ip(ip_or_host: str | None) -> bool:
    """Return True when the address/hostname points to loopback, RFC1918 LAN, or .local."""
    if not ip_or_host:
        return False
    host = ip_or_host.strip().lower()
    if not host:
        return False
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        return True
    try:
        ip_obj = ipaddress.ip_address(host)
        return bool(ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local)
    except ValueError:
        return False


def parse_rtsp_host_and_private_flag(ip_address: str | None, rtsp_url: str | None) -> tuple[str | None, bool]:
    """Extract effective IP/host from RTSP URL or explicit IP and flag private LAN ranges."""
    host: str | None = ip_address.strip() if ip_address and ip_address.strip() else None
    if rtsp_url and rtsp_url.strip():
        try:
            parsed = urlparse(rtsp_url.strip())
            if parsed.hostname:
                host = parsed.hostname
        except Exception:
            pass
    return host, is_private_or_local_ip(host)


def mask_stream_endpoint(rtsp_url: str | None) -> str | None:
    """Mask any embedded credentials and replace protocol scheme so secrets never leak."""
    if not rtsp_url or not rtsp_url.strip():
        return None
    raw = rtsp_url.strip()
    try:
        parsed = urlparse(raw)
        host = parsed.hostname or ""
        port_part = f":{parsed.port}" if parsed.port else ""
        path = parsed.path or ""
        auth_prefix = "***@" if (parsed.username or parsed.password) else ""
        if host:
            return f"stream://{auth_prefix}{host}{port_part}{path}"
    except Exception:
        pass
    return "stream://configured"


def build_authenticated_rtsp_url(camera: Camera | None) -> str | None:
    """Decrypt camera RTSP URL and credentials into an authenticated URL strictly in memory."""
    if not camera or not camera.rtsp_endpoint_encrypted:
        return None
    base_url = decrypt_secret(camera.rtsp_endpoint_encrypted)
    if not base_url:
        return None
    creds = decrypt_json(camera.rtsp_credentials_encrypted) if camera.rtsp_credentials_encrypted else None
    if not creds:
        return base_url
    username = (creds.get("username") or "").strip()
    password = creds.get("password") or ""
    if not username:
        return base_url
    try:
        parsed = urlparse(base_url)
        if parsed.username:
            return base_url
        host = parsed.hostname or ""
        port_part = f":{parsed.port}" if parsed.port else ""
        user_enc = quote(username, safe="")
        pass_enc = quote(password, safe="")
        netloc = f"{user_enc}:{pass_enc}@{host}{port_part}" if password else f"{user_enc}@{host}{port_part}"
        return urlunparse((parsed.scheme or "rtsp", netloc, parsed.path, parsed.params, parsed.query, parsed.fragment))
    except Exception:
        return base_url


def _default_capture_factory(rtsp_url: str):
    import cv2  # noqa: WPS433

    cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(rtsp_url)
    return cap


def resolve_candidate_stream_urls(stream_url: str) -> list[str]:
    """Expand bare IP Webcam HTTP URLs (e.g. http://ip:8080) to standard MJPEG/RTSP endpoints."""
    raw = (stream_url or "").strip()
    if not raw:
        return []
    parsed = urlparse(raw)
    if parsed.scheme.lower() in ("http", "https") and parsed.path in ("", "/"):
        base = raw.rstrip("/")
        candidates = [f"{base}/video", f"{base}/videofeed"]
        if parsed.netloc:
            candidates.append(f"rtsp://{parsed.netloc}/h264_ulaw.sdp")
        candidates.append(raw)
        return candidates
    return [raw]


def verify_rtsp_connectivity(
    rtsp_url: str,
    timeout_sec: float = 5.0,
    capture_factory: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Probe an RTSP/HTTP stream from the backend processing host and grab one test frame."""
    parsed = urlparse((rtsp_url or "").strip())
    host = parsed.hostname
    private_flag = is_private_or_local_ip(host)

    if parsed.scheme.lower() not in ("rtsp", "rtsps", "http", "https") or not host:
        return {
            "reachable": False,
            "is_private_ip": private_flag,
            "host": host,
            "width": None,
            "height": None,
            "latency_ms": None,
            "resolved_url": None,
            "detail": "Invalid stream URL. Expected format: rtsp://[user:pass@]host[:port]/path or http://host:port/video",
        }

    candidates = resolve_candidate_stream_urls(rtsp_url)
    result_box: dict[str, Any] = {
        "reachable": False,
        "is_private_ip": private_flag,
        "host": host,
        "width": None,
        "height": None,
        "latency_ms": None,
        "resolved_url": None,
        "detail": f"Timed out after {timeout_sec:.0f}s opening stream from AI processing server.",
    }

    def _probe() -> None:
        factory = capture_factory or _default_capture_factory
        last_err = f"Unable to open stream at {host}."
        for candidate in candidates:
            started = time.perf_counter()
            cap = None
            try:
                cap = factory(candidate)
                if cap is None or not cap.isOpened():
                    hint = (
                        " Target IP is on a private network; connect via VPN tunnel or local edge gateway if backend is cloud-hosted."
                        if private_flag
                        else ""
                    )
                    last_err = f"Unable to open stream at {host}.{hint}"
                    continue
                ok, frame = cap.read()
                if not ok or frame is None:
                    last_err = f"Connected to {host} but failed to decode an initial video frame."
                    continue
                latency_ms = max(1, int((time.perf_counter() - started) * 1000))
                height, width = int(frame.shape[0]), int(frame.shape[1])
                result_box.update(
                    {
                        "reachable": True,
                        "width": width,
                        "height": height,
                        "latency_ms": latency_ms,
                        "resolved_url": candidate,
                        "detail": f"Stream verified ({width}x{height}) in {latency_ms} ms.",
                    }
                )
                return
            except Exception as exc:
                last_err = f"Stream probe failed: {exc}"
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
        result_box["detail"] = last_err

    thread = threading.Thread(target=_probe, daemon=True)
    thread.start()
    thread.join(timeout=timeout_sec)
    return result_box


class _CentroidAssigner:
    def __init__(self, max_distance_px: float = 95.0, max_missed: int = 12) -> None:
        self._next_id = 1
        self._tracks: dict[int, tuple[float, float, int]] = {}
        self.max_distance_px = max_distance_px
        self.max_missed = max_missed

    def assign(self, centroids: list[tuple[float, float]]) -> list[int]:
        if not centroids:
            stale = []
            for tid, (cx, cy, missed) in list(self._tracks.items()):
                if missed + 1 > self.max_missed:
                    stale.append(tid)
                else:
                    self._tracks[tid] = (cx, cy, missed + 1)
            for tid in stale:
                self._tracks.pop(tid, None)
            return []

        assigned: list[int] = [-1] * len(centroids)
        used_tids: set[int] = set()
        for idx, (cx, cy) in enumerate(centroids):
            best_tid = None
            best_dist = self.max_distance_px
            for tid, (tx, ty, _) in self._tracks.items():
                if tid in used_tids:
                    continue
                dist = math.hypot(cx - tx, cy - ty)
                if dist <= best_dist:
                    best_dist = dist
                    best_tid = tid
            if best_tid is None:
                best_tid = self._next_id
                self._next_id += 1
            used_tids.add(best_tid)
            assigned[idx] = best_tid
            self._tracks[best_tid] = (cx, cy, 0)

        for tid in list(self._tracks.keys()):
            if tid not in used_tids:
                tx, ty, missed = self._tracks[tid]
                if missed + 1 > self.max_missed:
                    self._tracks.pop(tid, None)
                else:
                    self._tracks[tid] = (tx, ty, missed + 1)
        return assigned


class RtspStreamWorkerManager:
    """Manages per-camera background RTSP -> YOLO -> WebSocket/Event workers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._workers: dict[str, dict[str, Any]] = {}

    def get_worker_state(self, device_code: str) -> dict[str, Any]:
        with self._lock:
            entry = self._workers.get(device_code)
            if not entry:
                return {
                    "running": False,
                    "ai_status": "Stopped",
                    "fps": None,
                    "last_error": None,
                }
            thread: threading.Thread | None = entry.get("thread")
            is_alive = bool(thread and thread.is_alive() and not entry["stop_event"].is_set())
            return {
                "running": is_alive,
                "ai_status": entry.get("ai_status", "Stopped"),
                "fps": entry.get("fps"),
                "last_error": entry.get("last_error"),
            }

    def start_stream(
        self,
        *,
        device_id: int,
        device_code: str,
        account_id: int,
        location_id: int,
        camera_id: int,
        rtsp_url: str,
        capture_factory: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            existing = self._workers.get(device_code)
            if existing and existing.get("thread") and existing["thread"].is_alive() and not existing["stop_event"].is_set():
                return self.get_worker_state(device_code)
            stop_event = threading.Event()
            state: dict[str, Any] = {
                "stop_event": stop_event,
                "ai_status": "Connecting",
                "fps": 0.0,
                "last_error": None,
                "thread": None,
            }
            thread = threading.Thread(
                target=self._run_worker,
                kwargs={
                    "state": state,
                    "device_id": device_id,
                    "device_code": device_code,
                    "account_id": account_id,
                    "location_id": location_id,
                    "camera_id": camera_id,
                    "rtsp_url": rtsp_url,
                    "capture_factory": capture_factory,
                },
                daemon=True,
                name=f"rtsp-yolo-{device_code}",
            )
            state["thread"] = thread
            self._workers[device_code] = state
            thread.start()
        return {
            "running": True,
            "ai_status": "Connecting",
            "fps": 0.0,
            "last_error": None,
        }

    def stop_stream(self, device_code: str) -> dict[str, Any]:
        thread: threading.Thread | None = None
        with self._lock:
            entry = self._workers.get(device_code)
            if entry:
                entry["stop_event"].set()
                entry["ai_status"] = "Stopped"
                entry["fps"] = 0.0
                thread = entry.get("thread")
        if thread and thread.is_alive():
            thread.join(timeout=2.5)
        self._mark_camera_status(device_code, status="Offline", ai_status="Stopped", message="Stream stopped by operator")
        return {
            "running": False,
            "ai_status": "Stopped",
            "fps": 0.0,
            "last_error": None,
        }

    def _mark_camera_status(
        self,
        device_code: str,
        *,
        status: str,
        ai_status: str,
        fps: float | None = None,
        message: str | None = None,
    ) -> None:
        db = SessionLocal()
        try:
            device = db.query(Device).filter(Device.device_code == device_code).first()
            if not device:
                return
            camera = db.query(Camera).filter(Camera.device_id == device.id).first()
            now = datetime.now(timezone.utc)
            prev_status = device.status
            device.status = status
            mark_device_connection_transition(
                db,
                device=device,
                previous_status=prev_status,
                new_status=status,
            )
            if status == "Online" and device.activated_at is None:
                device.activated_at = now
            if camera:
                if status == "Online":
                    camera.last_heartbeat_at = now
                db.add(
                    CameraHealth(
                        camera_id=camera.id,
                        status=status,
                        fps=fps,
                        latency_ms=25 if status == "Online" else None,
                        cpu_usage_pct=None,
                        message=(message or ai_status)[:255],
                        recorded_at=now,
                    )
                )
            db.add(
                DeviceHealthLog(
                    account_id=device.account_id,
                    location_id=device.location_id,
                    device_id=device.id,
                    status=status,
                    ai_fps=fps,
                    camera_connected=(status == "Online"),
                    hailo_status=ai_status,
                    error_message=None if status == "Online" else (message or ai_status)[:255],
                    recorded_at=now,
                )
            )
            db.commit()
            if status != "Online":
                live_frame_relay.mark_offline(device.account_id, device.device_code)
            live_event_broker.publish(
                device.account_id,
                "device_status",
                {
                    "device_code": device.device_code,
                    "status": status,
                    "camera_status": status,
                    "ai_processing_status": ai_status,
                    "fps": fps,
                    "last_heartbeat_at": now.isoformat() if status == "Online" else None,
                },
                location_id=device.location_id,
            )
        except Exception:
            db.rollback()
        finally:
            db.close()

    def _run_worker(
        self,
        *,
        state: dict[str, Any],
        device_id: int,
        device_code: str,
        account_id: int,
        location_id: int,
        camera_id: int,
        rtsp_url: str,
        capture_factory: Callable[[str], Any] | None = None,
    ) -> None:
        stop_event: threading.Event = state["stop_event"]
        detector = PersonDetector(model_path="yolov8n.pt", min_confidence=0.45)
        face_detector = FaceDetector(min_quality=0.45)
        tracker = PersonTracker(line_y_ratio=0.5, allow_reverse_crossing=True, hysteresis=0.04)
        assigner = _CentroidAssigner()

        try:
            import cv2  # noqa: WPS433
        except Exception as exc:
            state["ai_status"] = "Error"
            state["last_error"] = f"OpenCV unavailable: {exc}"
            self._mark_camera_status(device_code, status="Error", ai_status="Error", message=state["last_error"])
            return

        last_heartbeat = 0.0
        frame_count = 0
        fps_window_start = time.monotonic()

        while not stop_event.is_set():
            cap = None
            try:
                factory = capture_factory or _default_capture_factory
                cap = factory(rtsp_url)
                if cap is None or not cap.isOpened():
                    state["ai_status"] = "Error"
                    state["last_error"] = "RTSP stream unreachable"
                    self._mark_camera_status(
                        device_code,
                        status="Offline",
                        ai_status="Error",
                        message="RTSP stream disconnected/unreachable; retrying",
                    )
                    if stop_event.wait(3.0):
                        break
                    continue

                state["ai_status"] = "Active"
                state["last_error"] = None
                self._mark_camera_status(device_code, status="Online", ai_status="Active", fps=state.get("fps"), message="RTSP stream connected")

                while not stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        state["ai_status"] = "Reconnecting"
                        self._mark_camera_status(
                            device_code,
                            status="Offline",
                            ai_status="Reconnecting",
                            message="RTSP frame read failed; reconnecting",
                        )
                        break

                    frame_count += 1
                    elapsed = time.monotonic() - fps_window_start
                    if elapsed >= 2.0:
                        state["fps"] = round(frame_count / elapsed, 1)
                        frame_count = 0
                        fps_window_start = time.monotonic()

                    height, width = frame.shape[:2]
                    detections = detector.detect(frame)
                    centroids = [((d.x1 + d.x2) / 2.0, (d.y1 + d.y2) / 2.0) for d in detections]
                    track_ids = assigner.assign(centroids)

                    events_to_persist: list[tuple[str, int, float, str | None]] = []
                    for det, tid in zip(detections, track_ids):
                        cy_ratio = ((det.y1 + det.y2) / 2.0) / max(float(height), 1.0)
                        direction = tracker.evaluate_zone_crossing(track_id=tid, center_y_ratio=cy_ratio)
                        if direction in ("entry", "exit"):
                            crop_b64: str | None = None
                            if direction == "entry":
                                x1, y1 = max(0, int(det.x1)), max(0, int(det.y1))
                                x2, y2 = min(width, int(det.x2)), min(height, int(det.y2))
                                if (x2 - x1) >= 24 and (y2 - y1) >= 24:
                                    crop = frame[y1:y2, x1:x2]
                                    face_bytes, _ = face_detector.extract_face_crop_from_bgr(crop, jpeg_quality=88)
                                    if face_bytes is not None:
                                        import base64 as _b64

                                        crop_b64 = _b64.b64encode(face_bytes).decode("ascii")
                            events_to_persist.append((direction, tid, det.confidence, crop_b64))
                        cv2.rectangle(frame, (int(det.x1), int(det.y1)), (int(det.x2), int(det.y2)), (16, 185, 129), 2)
                        cv2.putText(
                            frame,
                            f"ID {tid} ({det.confidence:.2f})",
                            (int(det.x1), max(18, int(det.y1) - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (16, 185, 129),
                            1,
                        )

                    line_y = int(height * tracker.line_y_ratio)
                    cv2.line(frame, (0, line_y), (width, line_y), (56, 189, 248), 2)
                    cv2.putText(
                        frame,
                        f"{device_code} | RTSP YOLO | {state.get('fps') or 0:.1f} FPS",
                        (12, 26),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (248, 250, 252),
                        2,
                    )

                    if events_to_persist:
                        self._persist_events(
                            device_id=device_id,
                            device_code=device_code,
                            account_id=account_id,
                            location_id=location_id,
                            camera_id=camera_id,
                            events=events_to_persist,
                        )

                    ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                    if ok_enc:
                        live_frame_relay.update_frame(account_id, device_code, bytes(buf))

                    now_mono = time.monotonic()
                    if now_mono - last_heartbeat >= 10.0:
                        last_heartbeat = now_mono
                        self._mark_camera_status(
                            device_code,
                            status="Online",
                            ai_status="Active",
                            fps=state.get("fps"),
                            message="RTSP YOLO worker streaming",
                        )

                    time.sleep(0.03)
            except Exception as exc:
                state["ai_status"] = "Error"
                state["last_error"] = str(exc)
                self._mark_camera_status(device_code, status="Error", ai_status="Error", message=str(exc))
                if stop_event.wait(3.0):
                    break
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass

        state["ai_status"] = "Stopped"
        live_frame_relay.mark_offline(account_id, device_code)

    def _persist_events(
        self,
        *,
        device_id: int,
        device_code: str,
        account_id: int,
        location_id: int,
        camera_id: int,
        events: list[tuple[str, int, float, str | None]],
    ) -> None:
        db = SessionLocal()
        try:
            device = db.query(Device).filter(Device.id == device_id).first()
            camera = db.query(Camera).filter(Camera.id == camera_id).first()
            if not device or not camera:
                return
            for direction, track_id, confidence, face_b64 in events:
                ext_id = f"rtsp-{device_code}-{track_id}-{uuid.uuid4().hex[:8]}"
                record_visitor_entry_or_exit(
                    db,
                    device=device,
                    camera=camera,
                    direction=direction,
                    external_event_id=ext_id,
                    track_id=str(track_id),
                    pseudonymous_visitor_id=f"VIS-RTSP-{device_code}-{track_id}",
                    confidence=confidence,
                    face_image_b64=face_b64,
                )
                if direction == "entry":
                    from app.models.hospitality import CameraZoneRule
                    from app.services.hospitality_service import record_room_or_zone_activity

                    zone_rule = (
                        db.query(CameraZoneRule)
                        .filter(
                            CameraZoneRule.account_id == account_id,
                            CameraZoneRule.camera_id == camera.id,
                            CameraZoneRule.is_active.is_(True),
                        )
                        .first()
                    )
                    if zone_rule and zone_rule.zone_type in ("restricted_staff_only", "corridor_room", "reception"):
                        act_map = {
                            "restricted_staff_only": "restricted_intrusion",
                            "corridor_room": "room_entry",
                            "reception": "reception_checkin",
                        }
                        clip_frames = live_frame_relay.get_recent_clip_bgr(account_id, device_code)
                        record_room_or_zone_activity(
                            db,
                            account_id=account_id,
                            location_id=location_id,
                            camera=camera,
                            room=None,
                            activity_type=act_map[zone_rule.zone_type],
                            person_classification="visitor",
                            confidence_score=confidence,
                            track_id=str(track_id),
                            clip_frames_bgr=clip_frames or None,
                            is_demo=False,
                        )
            snapshot = reconcile_location_occupancy(db, account_id=account_id, location_id=location_id, is_demo=False)
            db.commit()
            live_event_broker.publish(
                account_id,
                "occupancy_update",
                {
                    "device_code": device_code,
                    "location_id": location_id,
                    "occupancy": snapshot.current_occupancy,
                    "total_entries": snapshot.total_entries,
                    "total_exits": snapshot.total_exits,
                },
                location_id=location_id,
            )
        except Exception:
            db.rollback()
        finally:
            db.close()


rtsp_worker_manager = RtspStreamWorkerManager()
