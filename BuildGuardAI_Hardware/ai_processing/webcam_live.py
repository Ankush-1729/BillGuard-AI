"""
Windows Laptop Built-In Webcam Live YOLO Test & Cloud Telemetry Runner.

Reuses:
- PersonDetector & PersonTracker from backend/app/integrations/vision/
- CloudApiClient, PersistentEventQueue, heartbeat & health helpers from BuildGuardAI_Hardware/
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import platform
import sys
import threading
import time
import uuid
import httpx

HARDWARE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = HARDWARE_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

for p in (str(HARDWARE_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.integrations.vision.face_detector import FaceDetector  # noqa: E402
from app.integrations.vision.person_detector import PersonBoundingBox, PersonDetector  # noqa: E402
from app.integrations.vision.person_tracker import PersonTracker  # noqa: E402
from ai_processing.occupancy import emit_tracked_event  # noqa: E402
from ai_processing.person_tracking import TrackedPerson  # noqa: E402
from communication.api_client import CloudApiClient  # noqa: E402
from communication.device_registration import ensure_device_activated  # noqa: E402
from communication.health_monitor import send_health_report  # noqa: E402
from communication.heartbeat import send_heartbeat  # noqa: E402
from config.settings import EdgeSettings, load_settings  # noqa: E402


@dataclass
class ActiveTrack:
    track_id: str
    box: PersonBoundingBox
    cx: float
    cy: float
    disappeared: int = 0


class CentroidTrackAssigner:
    """Associates PersonBoundingBox detections across video frames into stable track IDs."""

    def __init__(self, max_distance_px: float = 180.0, max_disappeared: int = 15) -> None:
        self.max_distance_px = max_distance_px
        self.max_disappeared = max_disappeared
        self._next_id = 1
        self._tracks: OrderedDict[str, ActiveTrack] = OrderedDict()

    def update(self, boxes: list[PersonBoundingBox]) -> list[ActiveTrack]:
        if not boxes:
            to_drop = []
            for tid, trk in self._tracks.items():
                trk.disappeared += 1
                if trk.disappeared > self.max_disappeared:
                    to_drop.append(tid)
            for tid in to_drop:
                del self._tracks[tid]
            return []

        det_centers = [((b.x1 + b.x2) / 2.0, (b.y1 + b.y2) / 2.0, b) for b in boxes]

        if not self._tracks:
            for cx, cy, b in det_centers:
                tid = f"TRK-{self._next_id}"
                self._next_id += 1
                self._tracks[tid] = ActiveTrack(track_id=tid, box=b, cx=cx, cy=cy)
            return list(self._tracks.values())

        used_dets: set[int] = set()
        matched_tracks: set[str] = set()

        # Greedy nearest-centroid assignment across frames
        pairs: list[tuple[float, str, int]] = []
        for tid, trk in self._tracks.items():
            for idx, (cx, cy, _) in enumerate(det_centers):
                dist = math.hypot(trk.cx - cx, trk.cy - cy)
                if dist <= self.max_distance_px:
                    pairs.append((dist, tid, idx))
        pairs.sort(key=lambda item: item[0])

        for _, tid, idx in pairs:
            if tid in matched_tracks or idx in used_dets:
                continue
            cx, cy, b = det_centers[idx]
            trk = self._tracks[tid]
            trk.box = b
            trk.cx = cx
            trk.cy = cy
            trk.disappeared = 0
            matched_tracks.add(tid)
            used_dets.add(idx)

        to_drop = []
        for tid, trk in self._tracks.items():
            if tid not in matched_tracks:
                trk.disappeared += 1
                if trk.disappeared > self.max_disappeared:
                    to_drop.append(tid)
        for tid in to_drop:
            del self._tracks[tid]

        for idx, (cx, cy, b) in enumerate(det_centers):
            if idx not in used_dets:
                tid = f"TRK-{self._next_id}"
                self._next_id += 1
                self._tracks[tid] = ActiveTrack(track_id=tid, box=b, cx=cx, cy=cy)

        return [trk for trk in self._tracks.values() if trk.disappeared == 0]


class WebSocketFrameStreamer:
    """Persistent authenticated WebSocket video streamer sending latest annotated JPEG frames."""

    def __init__(self, ws_url: str, device_token: str, min_interval_sec: float = 0.08) -> None:
        self.ws_url = ws_url
        self.device_token = device_token
        self.min_interval_sec = min_interval_sec
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._latest_frame: bytes | None = None
        self._pending_control: str | None = None
        self._stop = False
        self.connected = False
        self._thread = threading.Thread(target=self._run, name="ws-frame-streamer", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def push_frame(self, jpeg_bytes: bytes) -> None:
        with self._lock:
            self._latest_frame = jpeg_bytes
        self._event.set()

    def notify_camera_disconnected(self, reason: str = "Webcam capture interrupted") -> None:
        with self._lock:
            self._pending_control = json.dumps({"type": "camera_disconnected", "reason": reason})
        self._event.set()

    def stop(self) -> None:
        self._stop = True
        self._event.set()
        self._thread.join(timeout=2.0)

    def _run(self) -> None:
        from websockets.sync.client import connect  # type: ignore

        backoff = 1.0
        last_sent_at = 0.0
        while not self._stop:
            try:
                with connect(
                    self.ws_url,
                    additional_headers={"X-Device-Token": self.device_token},
                    open_timeout=5.0,
                    close_timeout=2.0,
                ) as ws:
                    self.connected = True
                    backoff = 1.0
                    print(f"[Video WS] Connected to {self.ws_url}", flush=True)
                    while not self._stop:
                        self._event.wait(timeout=5.0)
                        self._event.clear()
                        if self._stop:
                            break
                        ctrl = None
                        frame_bytes = None
                        with self._lock:
                            if self._pending_control is not None:
                                ctrl = self._pending_control
                                self._pending_control = None
                            if self._latest_frame is not None:
                                frame_bytes = self._latest_frame
                                self._latest_frame = None
                        if ctrl is not None:
                            ws.send(ctrl)
                        if frame_bytes is not None:
                            now = time.monotonic()
                            wait = self.min_interval_sec - (now - last_sent_at)
                            if wait > 0:
                                time.sleep(wait)
                            ws.send(frame_bytes)
                            last_sent_at = time.monotonic()
                        else:
                            ws.send(json.dumps({"type": "ping"}))
            except Exception as exc:
                self.connected = False
                if not self._stop:
                    print(f"[Video WS] Disconnected ({exc}); retrying in {backoff:.0f}s...", flush=True)
                    time.sleep(backoff)
                    backoff = min(10.0, backoff * 2.0)
        self.connected = False


def detect_available_webcams(max_index: int = 4) -> list[dict[str, object]]:
    """Probe local OS webcam indices and return responsive devices without locking them."""
    import cv2  # type: ignore

    detected: list[dict[str, object]] = []
    use_dshow = platform.system().lower() == "windows"
    for idx in range(max_index + 1):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if use_dshow else cv2.VideoCapture(idx)
        if not cap.isOpened():
            cap.release()
            cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            ok, frame = cap.read()
            if ok and frame is not None:
                h, w = frame.shape[:2]
                detected.append(
                    {
                        "camera_index": idx,
                        "width": int(w),
                        "height": int(h),
                        "backend": "DirectShow" if use_dshow else "Default",
                    }
                )
        cap.release()
    return detected


def open_windows_webcam(camera_index: int):
    """Open Windows built-in webcam using DirectShow first, with clean fallback & error handling."""
    import cv2  # type: ignore

    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(camera_index)

    if not cap.isOpened():
        cap.release()
        raise RuntimeError(
            f"Unable to open laptop webcam (camera index {camera_index}). "
            "Check that: (1) Windows Settings -> Privacy & security -> Camera allows desktop apps, "
            "(2) Zoom/Teams/Browser is not locking the camera, and (3) try --camera-index 1 if multiple cameras exist."
        )

    ok, frame = cap.read()
    if not ok or frame is None:
        cap.release()
        raise RuntimeError(
            f"Webcam index {camera_index} opened, but failed to deliver a video frame. "
            "Another application may be using the camera or the driver is busy."
        )
    return cap, frame


def auto_provision_laptop_node(
    cloud_url: str,
    email: str,
    password: str,
    settings: EdgeSettings,
    api_client: CloudApiClient,
    *,
    camera_index: int = 0,
    device_name: str | None = None,
    location_id: int | None = None,
) -> EdgeSettings:
    """Register + activate a laptop webcam node in the existing customer account when needed."""
    if api_client._device_token:
        return settings

    login_res = httpx.post(
        f"{cloud_url}/auth/login",
        json={"email": email, "password": password},
        timeout=10.0,
    )
    if login_res.status_code != 200:
        if email == "aarav@apexhospitality.in":
            login_res = httpx.post(f"{cloud_url}/auth/demo-login", timeout=10.0)
        if login_res.status_code != 200:
            raise RuntimeError(
                f"Account login failed for '{email}' (HTTP {login_res.status_code}). "
                "Pass your workspace password via --password <password> (or BILLGUARD_PASSWORD env), "
                "or register a camera in Device Management and pass --device-id + --registration-code."
            )
    login_res.raise_for_status()

    access_token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    locs = httpx.get(f"{cloud_url}/locations", headers=headers, timeout=10.0)
    locs.raise_for_status()
    loc_list = locs.json()
    if location_id is not None:
        loc_id = location_id
    elif not loc_list:
        orgs = httpx.get(f"{cloud_url}/organizations", headers=headers, timeout=10.0).json()
        created_loc = httpx.post(
            f"{cloud_url}/locations",
            headers=headers,
            json={
                "organization_id": orgs[0]["id"],
                "name": "Laptop Webcam Test Zone",
                "industry": "Retail",
                "city": "Bengaluru",
                "address": "Local Dev Workstation",
                "timezone": "Asia/Kolkata",
            },
            timeout=10.0,
        )
        created_loc.raise_for_status()
        loc_id = created_loc.json()["id"]
    else:
        loc_id = loc_list[0]["id"]

    host_label = platform.node() or "Workstation"
    resolved_name = (device_name or f"{host_label} Webcam (Index {camera_index})").strip()
    reg_res = httpx.post(
        f"{cloud_url}/devices/register",
        headers=headers,
        json={
            "location_id": loc_id,
            "name": resolved_name,
            "kind": "laptop_webcam",
            "connection_method": "laptop_webcam_agent",
            "camera_index": camera_index,
            "device_type": "Laptop / PC Webcam (Python Agent)",
            "hardware_model": f"{host_label} ({platform.system()} {platform.machine()})",
            "zone": "Main Entrance",
            "model_name": "YOLOv8n COCO Person Detector",
        },
        timeout=10.0,
    )
    reg_res.raise_for_status()
    reg_body = reg_res.json()

    settings.device_id = reg_body["device"]["device_code"]
    settings.registration_code = reg_body["registration_code"]
    settings.location_id = loc_id
    settings.camera_id = reg_body["device"].get("camera_code") or "BG-CAM-001"
    api_client.settings = settings
    ensure_device_activated(
        settings,
        api_client,
        extra_meta={"account_email": email, "camera_index": camera_index, "host": host_label},
    )
    print(
        f"[Laptop Webcam] Provisioned & activated cloud device: {settings.device_id} "
        f"(cam_index={camera_index}, Location {loc_id}, Account {email})",
        flush=True,
    )
    return settings


def run_webcam_yolo(args: argparse.Namespace) -> None:
    import cv2  # type: ignore

    # Load YOLO person detector first so model weights are ready before opening frames
    print(f"[Laptop Webcam] Initializing detector '{args.model}' (mode={args.detector}, confidence >= {args.conf})...", flush=True)
    detector = PersonDetector(model_path=args.model, min_confidence=args.conf, prefer_backend=args.detector)
    face_detector = FaceDetector(min_quality=0.45)
    assigner = CentroidTrackAssigner()
    line_tracker = PersonTracker(line_y_ratio=args.line_y, allow_reverse_crossing=True)
    session_tag = uuid.uuid4().hex[:4].upper()

    # Optional Cloud setup
    api_client: CloudApiClient | None = None
    settings = load_settings()
    settings.cloud_base_url = args.cloud_url.rstrip("/")
    settings.credentials_file = HARDWARE_DIR / "config" / "webcam_credentials.json"
    settings.queue_db_path = HARDWARE_DIR / "logs" / "webcam_offline_events.db"

    if not args.offline_only:
        api_client = CloudApiClient(settings)
        if args.device_id or args.registration_code or args.device_token:
            # Explicit CLI credentials override any previously cached webcam credentials
            api_client._device_token = None
            if args.device_id:
                settings.device_id = args.device_id
            if args.device_token:
                api_client.save_credentials(args.device_token, meta={"account_email": args.email})
            elif args.registration_code:
                settings.registration_code = args.registration_code
                ensure_device_activated(settings, api_client, extra_meta={"account_email": args.email})
        elif args.auto_provision:
            # Re-provision if switching accounts or no saved token
            if settings.credentials_file.exists():
                try:
                    saved_meta = json.loads(settings.credentials_file.read_text(encoding="utf-8"))
                    if args.email and saved_meta.get("account_email") != args.email:
                        api_client._device_token = None
                except Exception:
                    pass
            settings = auto_provision_laptop_node(
                settings.cloud_base_url,
                args.email,
                args.password,
                settings,
                api_client,
                camera_index=args.camera_index,
                device_name=args.device_name or None,
                location_id=args.location_id or None,
            )

        if api_client._device_token:
            try:
                send_heartbeat(
                    settings,
                    api_client,
                    ai_fps=15.0,
                    hailo_status="Windows CPU (Webcam Test)",
                    message="Windows laptop webcam test connected",
                )
                send_health_report(
                    settings,
                    api_client,
                    ai_fps=15.0,
                    camera_connected=True,
                    hailo_status="Windows CPU (Webcam Test)",
                )
                print(f"[Cloud] Heartbeat & health synced for {settings.device_id}", flush=True)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 404) and args.auto_provision:
                    print(f"[Cloud] Saved device token rejected ({exc.response.status_code}); re-provisioning...", flush=True)
                    api_client._device_token = None
                    if settings.credentials_file.exists():
                        settings.credentials_file.unlink(missing_ok=True)
                    settings = auto_provision_laptop_node(
                        settings.cloud_base_url,
                        args.email,
                        args.password,
                        settings,
                        api_client,
                        camera_index=args.camera_index,
                        device_name=args.device_name or None,
                        location_id=args.location_id or None,
                    )
                    send_heartbeat(
                        settings,
                        api_client,
                        ai_fps=15.0,
                        hailo_status="Windows CPU (Webcam Test)",
                        message="Windows laptop webcam test connected",
                    )
                    send_health_report(
                        settings,
                        api_client,
                        ai_fps=15.0,
                        camera_connected=True,
                        hailo_status="Windows CPU (Webcam Test)",
                    )
                    print(f"[Cloud] Re-provisioned & synced for {settings.device_id}", flush=True)
                else:
                    print(f"[Cloud Warning] Initial heartbeat skipped ({exc}); events will queue offline.", flush=True)
            except Exception as exc:
                print(f"[Cloud Warning] Initial heartbeat skipped ({exc}); events will queue offline.", flush=True)
        else:
            print("[Cloud Warning] No device token configured. Pass --auto-provision or --device-token to sync to FastAPI.")
            api_client = None

    ws_streamer: WebSocketFrameStreamer | None = None
    if api_client is not None and api_client._device_token:
        ws_url = f"{api_client.ws_base_url}/ws/hardware/stream/{settings.device_id}"
        ws_streamer = WebSocketFrameStreamer(ws_url, api_client._device_token)
        ws_streamer.start()

    print(f"[Laptop Webcam] Opening camera index {args.camera_index}...", flush=True)
    cap, first_frame = open_windows_webcam(args.camera_index)
    frame_h, frame_w = first_frame.shape[:2]
    # Run initial detection once to initialize and reveal active detector backend honestly
    _ = detector.detect(first_frame)
    print(f"[Laptop Webcam] Active person detector backend: {detector.active_backend}", flush=True)
    if detector.last_load_error:
        print(f"[Detector Notice] Primary YOLO unavailable on this OS ({detector.last_load_error})", flush=True)
    print(f"[Laptop Webcam] Live feed started ({frame_w}x{frame_h}). Press 'q' to quit.", flush=True)

    entries = 0
    exits = 0
    cloud_occ: int | None = None
    last_visitor_banner = ""
    track_visitor_codes: dict[str, str] = {}
    best_face_by_track: dict[str, tuple[float, bytes]] = {}
    frame_count = 0
    last_hb = time.monotonic()
    last_frame_push = 0.0
    prev_t = time.monotonic()
    fps = 0.0
    frame = first_frame
    cloud_was_offline = False

    try:
        while True:
            if frame_count > 0:
                ok, frame = cap.read()
                if not ok or frame is None:
                    print("[Laptop Webcam] Frame capture interrupted; attempting camera reconnect...", flush=True)
                    if ws_streamer is not None:
                        ws_streamer.notify_camera_disconnected("Webcam frame capture interrupted")
                    if api_client is not None:
                        try:
                            send_heartbeat(
                                settings,
                                api_client,
                                ai_fps=0.0,
                                camera_connected=False,
                                hailo_status="Windows CPU (Webcam Disconnected)",
                                message="Webcam capture interrupted; reconnecting",
                            )
                        except Exception:
                            pass
                    if args.max_frames:
                        break
                    cap.release()
                    reconnected = False
                    while not reconnected:
                        time.sleep(2.0)
                        try:
                            cap, frame = open_windows_webcam(args.camera_index)
                            reconnected = True
                            print("[Laptop Webcam] Camera reconnected!", flush=True)
                            if api_client is not None:
                                try:
                                    send_heartbeat(
                                        settings,
                                        api_client,
                                        ai_fps=round(fps, 1),
                                        camera_connected=True,
                                        hailo_status="Windows CPU (Webcam Test)",
                                        message="Webcam reconnected",
                                    )
                                except Exception:
                                    pass
                        except RuntimeError:
                            if not args.no_window:
                                key = cv2.waitKey(100) & 0xFF
                                if key in (ord("q"), 27):
                                    raise KeyboardInterrupt()
                    continue
            frame_count += 1
            frame_h, frame_w = frame.shape[:2]

            # 1. Real YOLO person detection (class 0 = person)
            boxes = detector.detect(frame)

            # 2. Multi-frame centroid tracking
            active_tracks = assigner.update(boxes)

            # 3. Evaluate face capture + virtual line crossing for each tracked person
            line_y_px = int(frame_h * args.line_y)
            current_face_boxes: dict[str, tuple[int, int, int, int]] = {}
            active_ids = {trk.track_id for trk in active_tracks}
            for stale_tid in [tid for tid in best_face_by_track if tid not in active_ids]:
                del best_face_by_track[stale_tid]

            for trk in active_tracks:
                x1, y1 = max(0, int(trk.box.x1)), max(0, int(trk.box.y1))
                x2, y2 = min(frame_w, int(trk.box.x2)), min(frame_h, int(trk.box.y2))
                if (x2 - x1) >= 28 and (y2 - y1) >= 28:
                    person_crop = frame[y1:y2, x1:x2]
                    face_bytes, face_det = face_detector.extract_face_crop_from_bgr(person_crop, jpeg_quality=88)
                    if face_bytes is not None:
                        fx1, fy1, fx2, fy2 = face_det.bbox
                        current_face_boxes[trk.track_id] = (x1 + fx1, y1 + fy1, x1 + fx2, y1 + fy2)
                        prev_best = best_face_by_track.get(trk.track_id)
                        if prev_best is None or face_det.quality_score > prev_best[0]:
                            best_face_by_track[trk.track_id] = (face_det.quality_score, face_bytes)

                center_y_ratio = trk.cy / max(1.0, float(frame_h))
                crossing = line_tracker.evaluate_zone_crossing(
                    track_id=trk.track_id,
                    center_y_ratio=center_y_ratio,
                )
                if crossing in ("entry", "exit"):
                    if crossing == "entry":
                        entries += 1
                    else:
                        exits += 1
                    print(f"[Line Crossing] {trk.track_id} -> {crossing.upper()} (entries={entries}, exits={exits})", flush=True)

                    if api_client is not None:
                        ev_id = f"WEBCAM-{settings.device_id}-{session_tag}-{trk.track_id}-{crossing}-{uuid.uuid4().hex[:6]}"
                        crop_b64: str | None = None
                        if crossing == "entry":
                            # Send ONLY the detected human face crop (never full-body/background)
                            cached_face = best_face_by_track.get(trk.track_id)
                            if cached_face is not None:
                                import base64 as _b64

                                crop_b64 = _b64.b64encode(cached_face[1]).decode("ascii")
                        tracked = TrackedPerson(
                            track_id=trk.track_id,
                            direction=crossing,
                            person_category="visitor",
                            pseudonymous_visitor_id=track_visitor_codes.get(
                                trk.track_id, f"VIS-{session_tag}-{trk.track_id}"
                            ),
                            confidence=trk.box.confidence,
                        )
                        sync_res = emit_tracked_event(
                            settings,
                            api_client,
                            tracked,
                            event_id=ev_id,
                            face_image_b64=crop_b64,
                        )
                        v_code = sync_res.get("visitor_code")
                        m_out = sync_res.get("match_outcome")
                        if v_code:
                            track_visitor_codes[trk.track_id] = str(v_code)
                            if crossing == "entry":
                                if sync_res.get("is_returning"):
                                    last_visitor_banner = (
                                        f"Rematched: {v_code} (Visit #{sync_res.get('visit_count', '?')}, "
                                        f"score={sync_res.get('match_confidence', 0):.2f})"
                                    )
                                else:
                                    last_visitor_banner = f"Saved New: {v_code} (photo={sync_res.get('photo_status', 'active')})"
                        elif m_out == "pending_verification":
                            last_visitor_banner = (
                                f"Pending Verification (candidate={sync_res.get('candidate_visitor_code') or 'Unknown'}, "
                                f"score={sync_res.get('match_confidence', 0):.2f})"
                            )
                        elif m_out in ("rejected_spoof", "rejected_invalid_face"):
                            last_visitor_banner = f"Rejected Face: {m_out}"
                        print(f"[Cloud Sync] Event {ev_id} -> {sync_res}", flush=True)
                        reconciled = sync_res.get("reconciled_occupancy")
                        if isinstance(reconciled, dict) and reconciled.get("total_occupancy") is not None:
                            cloud_occ = int(reconciled["total_occupancy"])
                            cloud_was_offline = False
                        elif not sync_res.get("synced_now"):
                            cloud_was_offline = True

            now_t = time.monotonic()
            dt = max(0.001, now_t - prev_t)
            fps = 0.85 * fps + 0.15 * (1.0 / dt) if fps > 0 else (1.0 / dt)
            prev_t = now_t

            # Periodic heartbeat & queue flush every 15s (or immediate recovery flush)
            if api_client is not None and (now_t - last_hb) >= 15.0:
                last_hb = now_t
                try:
                    flushed = api_client.flush_queue(ignore_backoff=cloud_was_offline)
                    last_resp = flushed.get("last_response")
                    if isinstance(last_resp, dict) and isinstance(last_resp.get("reconciled_occupancy"), dict):
                        cloud_occ = int(last_resp["reconciled_occupancy"]["total_occupancy"])
                    if flushed.get("pending", 0) == 0:
                        cloud_was_offline = False
                    send_heartbeat(
                        settings,
                        api_client,
                        ai_fps=round(fps, 1),
                        hailo_status="Windows CPU (Webcam Test)",
                    )
                except Exception:
                    cloud_was_offline = True

            # 4. Draw virtual line, bounding boxes, track labels, and live HUD
            if not args.no_window or ws_streamer is not None:
                cv2.line(frame, (0, line_y_px), (frame_w, line_y_px), (0, 215, 255), 2)
                cv2.putText(
                    frame,
                    "VIRTUAL ENTRY/EXIT LINE (Cross Down=Entry | Cross Up=Exit)",
                    (12, max(24, line_y_px - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.52,
                    (0, 215, 255),
                    2,
                )

                for trk in active_tracks:
                    b = trk.box
                    cv2.rectangle(frame, (b.x1, b.y1), (b.x2, b.y2), (46, 139, 87), 2)
                    fbox = current_face_boxes.get(trk.track_id)
                    if fbox is not None:
                        cv2.rectangle(frame, (fbox[0], fbox[1]), (fbox[2], fbox[3]), (255, 215, 0), 2)
                    cv2.circle(frame, (int(trk.cx), int(trk.cy)), 4, (255, 191, 0), -1)
                    vis_tag = track_visitor_codes.get(trk.track_id)
                    label = f"{vis_tag or trk.track_id} ({b.confidence:.2f})"
                    cv2.putText(
                        frame,
                        label,
                        (b.x1, max(20, b.y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (46, 220, 120),
                        2,
                    )

                live_occ = cloud_occ if cloud_occ is not None else max(0, entries - exits)
                cv2.rectangle(frame, (8, 8), (frame_w - 8, 92), (11, 59, 96), -1)
                cv2.putText(
                    frame,
                    f"BillGuard AI Webcam ({detector.active_backend}) | FPS: {fps:.1f} | People: {len(active_tracks)}",
                    (18, 34),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.58,
                    (255, 255, 255),
                    2,
                )
                cloud_text = f"Cloud: {settings.device_id}" if api_client else "Cloud: Offline/Local Only"
                if cloud_occ is not None:
                    cloud_text += f" (Server Occ: {cloud_occ})"
                if api_client and api_client.queue.pending_count() > 0:
                    cloud_text += f" [Queued: {api_client.queue.pending_count()}]"
                if last_visitor_banner:
                    cloud_text = f"{last_visitor_banner} | {cloud_text}"
                cv2.putText(
                    frame,
                    f"Entries: {entries} | Exits: {exits} | Live Occupancy: {live_occ} | {cloud_text}",
                    (18, 68),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.54,
                    (180, 240, 210),
                    2,
                )

            if ws_streamer is not None and (now_t - last_frame_push) >= 0.08:
                last_frame_push = now_t
                ok_jpg, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72])
                if ok_jpg:
                    ws_streamer.push_frame(buf.tobytes())

            if not args.no_window:
                cv2.imshow("BillGuard AI — Laptop Webcam YOLO Live Feed", frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("r"):
                    entries = 0
                    exits = 0

            if args.max_frames and frame_count >= args.max_frames:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if ws_streamer is not None:
            ws_streamer.stop()
        cap.release()
        if not args.no_window:
            cv2.destroyAllWindows()
        print(
            f"[Laptop Webcam] Session finished: frames={frame_count}, avg_fps={fps:.1f}, "
            f"entries={entries}, exits={exits}, server_occupancy={cloud_occ}",
            flush=True,
        )


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="BillGuard AI Windows Laptop Webcam YOLO Live Counter")
    p.add_argument("--camera-index", type=int, default=0, help="Webcam device index (default 0)")
    p.add_argument("--list-cameras", action="store_true", help="Detect available local webcam indices and exit")
    p.add_argument("--device-name", type=str, default="", help="Custom device name when auto-provisioning")
    p.add_argument("--location-id", type=int, default=0, help="Target location ID when auto-provisioning")
    p.add_argument("--detector", type=str, default="auto", choices=["auto", "yolo", "hog"], help="Person detector backend")
    p.add_argument("--model", type=str, default="yolov8n.pt", help="YOLO weights path (default yolov8n.pt)")
    p.add_argument("--conf", type=float, default=0.45, help="YOLO confidence threshold")
    p.add_argument("--line-y", type=float, default=0.5, help="Virtual entry/exit line Y ratio (0.1 - 0.9)")
    p.add_argument("--cloud-url", type=str, default=os.getenv("BILLGUARD_CLOUD_URL", "http://127.0.0.1:8000/api/v1"), help="FastAPI base URL")
    p.add_argument("--auto-provision", action="store_true", help="Auto-login & register/activate webcam node")
    p.add_argument("--email", type=str, default=os.getenv("BILLGUARD_EMAIL", "ankushanand1729@gmail.com"), help="Customer login email")
    p.add_argument("--password", type=str, default=os.getenv("BILLGUARD_PASSWORD", ""), help="Customer login password")
    p.add_argument("--device-id", type=str, default="", help="Existing device code (e.g. BG-CAM-001)")
    p.add_argument("--registration-code", type=str, default="", help="One-time registration code (BG-REG-...)")
    p.add_argument("--device-token", type=str, default="", help="Existing raw X-Device-Token")
    p.add_argument("--offline-only", action="store_true", help="Run webcam YOLO locally without cloud calls")
    p.add_argument("--no-window", action="store_true", help="Run headless without OpenCV GUI window")
    p.add_argument("--max-frames", type=int, default=0, help="Stop automatically after N frames (0 = continuous)")
    return p


if __name__ == "__main__":
    parser = build_arg_parser()
    parsed = parser.parse_args()
    try:
        if parsed.list_cameras:
            cams = detect_available_webcams()
            print(json.dumps({"detected_cameras": cams}, indent=2))
            sys.exit(0)
        run_webcam_yolo(parsed)
    except RuntimeError as err:
        print(f"[Webcam Error] {err}")
        sys.exit(1)
