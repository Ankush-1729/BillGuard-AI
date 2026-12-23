import asyncio
from collections import deque
import json
from threading import Lock
import time


class LiveEventBroker:
    """In-memory per-account pub/sub broker for dashboard WebSockets and Server-Sent Events (SSE)."""

    def __init__(self) -> None:
        self._subscribers: dict[int, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue, frozenset[int] | None]]] = {}
        self._lock = Lock()

    def subscribe(
        self,
        account_id: int,
        allowed_location_ids: list[int] | set[int] | None = None,
    ) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue, frozenset[int] | None]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        loc_filter = frozenset(allowed_location_ids) if allowed_location_ids is not None else None
        entry = (loop, q, loc_filter)
        with self._lock:
            self._subscribers.setdefault(account_id, set()).add(entry)
        return entry

    def unsubscribe(
        self,
        account_id: int,
        entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue, frozenset[int] | None],
    ) -> None:
        with self._lock:
            subs = self._subscribers.get(account_id)
            if subs and entry in subs:
                subs.remove(entry)
            if subs is not None and len(subs) == 0:
                self._subscribers.pop(account_id, None)

    def publish(
        self,
        account_id: int,
        event_type: str,
        data: dict,
        location_id: int | None = None,
    ) -> None:
        payload_dict = {"type": event_type, "data": data}
        if location_id is not None:
            payload_dict["location_id"] = location_id
        payload = json.dumps(payload_dict, default=str)
        with self._lock:
            entries = list(self._subscribers.get(account_id, ()))
        for loop, q, loc_filter in entries:
            if loc_filter is not None and location_id is not None and location_id not in loc_filter:
                continue
            if loop.is_closed():
                continue

            def _put(queue: asyncio.Queue = q, msg: str = payload) -> None:
                if queue.full():
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    queue.put_nowait(msg)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_put)
            except RuntimeError:
                pass


class LiveFrameRelay:
    """
    Ephemeral in-memory relay holding ONLY the latest JPEG preview frame per camera
    and notifying subscribed WebSocket/MJPEG viewers in real time.
    Never persists video frames to disk or database.
    """

    def __init__(self) -> None:
        self._frames: dict[tuple[int, str], tuple[bytes, float, int, dict | None]] = {}
        self._ring_buffers: dict[tuple[int, str], deque[tuple[float, bytes]]] = {}
        self._viewers: dict[tuple[int, str], set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._lock = Lock()

    def subscribe_frames(self, account_id: int, device_code: str) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=2)
        entry = (loop, q)
        key = (account_id, device_code)
        with self._lock:
            self._viewers.setdefault(key, set()).add(entry)
            latest = self._frames.get(key)
        if latest and (time.monotonic() - latest[1]) <= 10.0:
            try:
                q.put_nowait(("FRAME", latest[2], latest[0]))
            except asyncio.QueueFull:
                pass
        return entry

    def unsubscribe_frames(
        self,
        account_id: int,
        device_code: str,
        entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue],
    ) -> None:
        key = (account_id, device_code)
        with self._lock:
            subs = self._viewers.get(key)
            if subs and entry in subs:
                subs.remove(entry)
            if subs is not None and len(subs) == 0:
                self._viewers.pop(key, None)

    def _notify_viewers(self, key: tuple[int, str], item: tuple) -> None:
        with self._lock:
            viewers = list(self._viewers.get(key, ()))
        for loop, q in viewers:
            if loop.is_closed():
                continue

            def _push(queue: asyncio.Queue = q, msg: tuple = item) -> None:
                while queue.full():
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                try:
                    queue.put_nowait(msg)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_push)
            except RuntimeError:
                pass

    def update_frame(
        self,
        account_id: int,
        device_code: str,
        jpeg_bytes: bytes,
        meta: dict | None = None,
    ) -> int:
        now = time.monotonic()
        key = (account_id, device_code)
        with self._lock:
            prev = self._frames.get(key)
            seq = (prev[2] + 1) if prev else 1
            self._frames[key] = (jpeg_bytes, now, seq, meta)
            ring = self._ring_buffers.setdefault(key, deque(maxlen=32))
            if not ring or (now - ring[-1][0]) >= 0.12:
                ring.append((now, jpeg_bytes))
        self._notify_viewers(key, ("FRAME", seq, jpeg_bytes))
        return seq

    def get_recent_clip_bgr(self, account_id: int, device_code: str, max_age_sec: float = 6.0) -> list:
        """Decode recent buffered JPEG frames into BGR arrays for MP4 evidence clipping."""
        now = time.monotonic()
        with self._lock:
            ring = list(self._ring_buffers.get((account_id, device_code), ()))
        if not ring:
            return []
        try:
            import cv2
            import numpy as np
        except Exception:
            return []
        frames = []
        for ts, jpg in ring:
            if (now - ts) > max_age_sec:
                continue
            arr = np.frombuffer(jpg, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is not None:
                frames.append(img)
        return frames

    def mark_offline(self, account_id: int, device_code: str) -> None:
        key = (account_id, device_code)
        with self._lock:
            self._frames.pop(key, None)
        self._notify_viewers(key, ("OFFLINE", 0, b""))

    def get_latest_frame(
        self, account_id: int, device_code: str, max_age_sec: float = 10.0
    ) -> tuple[bytes, float, int] | None:
        now = time.monotonic()
        with self._lock:
            entry = self._frames.get((account_id, device_code))
            if not entry:
                return None
            if (now - entry[1]) > max_age_sec:
                return None
            return (entry[0], entry[1], entry[2])


live_event_broker = LiveEventBroker()
live_frame_relay = LiveFrameRelay()
