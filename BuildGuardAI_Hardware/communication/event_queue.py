from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from threading import Lock


class PersistentEventQueue:
    """
    SQLite-backed offline event queue for Raspberry Pi 5 edge nodes.
    Ensures zero entry/exit or staff events are lost during internet disconnects.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path), check_same_thread=False)

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS queued_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    endpoint TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_retry_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def enqueue(self, event_id: str, endpoint: str, payload: dict) -> bool:
        """Persist an event locally for delivery/retry. Returns True if newly queued."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO queued_events (event_id, endpoint, payload_json, attempts, next_retry_at, created_at)
                    VALUES (?, ?, ?, 0, ?, ?)
                    """,
                    (event_id, endpoint, json.dumps(payload, default=str), now_iso, now_iso),
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def pending_count(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM queued_events").fetchone()
            return int(row[0]) if row else 0

    def due_events(self, limit: int = 25, ignore_backoff: bool = False) -> list[dict]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            if ignore_backoff:
                rows = conn.execute(
                    "SELECT id, event_id, endpoint, payload_json, attempts FROM queued_events ORDER BY id ASC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, event_id, endpoint, payload_json, attempts
                    FROM queued_events
                    WHERE next_retry_at <= ?
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (now_iso, limit),
                ).fetchall()
        return [
            {
                "id": r[0],
                "event_id": r[1],
                "endpoint": r[2],
                "payload": json.loads(r[3]),
                "attempts": r[4],
            }
            for r in rows
        ]

    def mark_delivered(self, queue_row_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM queued_events WHERE id = ?", (queue_row_id,))
            conn.commit()

    def mark_retry(self, queue_row_id: int, attempts: int) -> None:
        next_attempts = attempts + 1
        backoff_sec = min(300, 2 ** min(next_attempts, 8))
        next_at = (datetime.now(timezone.utc) + timedelta(seconds=backoff_sec)).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE queued_events SET attempts = ?, next_retry_at = ? WHERE id = ?",
                (next_attempts, next_at, queue_row_id),
            )
            conn.commit()
