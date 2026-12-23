from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import secrets
from typing import Iterable
from zoneinfo import ZoneInfo

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.models import (
    BookingRecord,
    Camera,
    CameraZoneRule,
    Device,
    EvidenceClip,
    FaultAlert,
    Location,
    Room,
    RoomActivityEvent,
)
from app.services.live_stream import live_event_broker

logger = logging.getLogger(__name__)

STORAGE_BASE_DIR = Path(__file__).resolve().parents[2] / "storage" / "evidence_clips"


def _utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _new_code(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def get_clip_abs_path(file_path: str) -> Path:
    return STORAGE_BASE_DIR / file_path


def _is_hour_in_restricted_window(dt_utc: datetime, tz_name: str, start_h: int | None, end_h: int | None) -> bool:
    if start_h is None or end_h is None:
        return True
    try:
        local_dt = _utc(dt_utc).astimezone(ZoneInfo(tz_name))
    except Exception:
        local_dt = _utc(dt_utc)
    hour = local_dt.hour
    if start_h <= end_h:
        return start_h <= hour < end_h
    return hour >= start_h or hour < end_h


def save_frames_as_evidence_clip(
    db: Session,
    *,
    account_id: int,
    location_id: int,
    camera_id: int | None,
    camera_label: str,
    frames_bgr: list[np.ndarray],
    fps: float = 8.0,
    captured_at: datetime | None = None,
    is_demo: bool = False,
) -> EvidenceClip | None:
    """Persist a sequence of BGR frames to an MP4 clip on disk and register EvidenceClip."""
    if not frames_bgr:
        return None

    h, w = frames_bgr[0].shape[:2]
    clip_code = _new_code("CLIP")
    rel_path = f"acct_{account_id}/{clip_code}.mp4"
    abs_path = get_clip_abs_path(rel_path)
    abs_path.parent.mkdir(parents=True, exist_ok=True)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(abs_path), fourcc, fps, (w, h))
    if not writer.isOpened():
        logger.warning("Failed to open VideoWriter for %s", abs_path)
        return None

    try:
        for frame in frames_bgr:
            if frame.shape[0] != h or frame.shape[1] != w:
                frame = cv2.resize(frame, (w, h))
            writer.write(frame)
    finally:
        writer.release()

    clip = EvidenceClip(
        account_id=account_id,
        location_id=location_id,
        camera_id=camera_id,
        clip_code=clip_code,
        camera_label=camera_label[:120],
        file_path=rel_path,
        duration_sec=round(len(frames_bgr) / max(fps, 1.0), 2),
        fps=fps,
        width=w,
        height=h,
        mime_type="video/mp4",
        is_demo=is_demo,
        captured_at=_utc(captured_at),
    )
    db.add(clip)
    db.flush()
    return clip


def generate_synthetic_cctv_clip(
    db: Session,
    *,
    account_id: int,
    location_id: int,
    camera_id: int | None,
    camera_label: str,
    overlay_title: str,
    overlay_subtitle: str,
    alert_mode: str = "anomaly",
    captured_at: datetime | None = None,
    is_demo: bool = True,
) -> EvidenceClip | None:
    """Render an annotated CCTV surveillance MP4 clip when no live ring-buffer frames exist."""
    w, h = 640, 360
    fps = 8.0
    total_frames = 24  # 3 seconds
    ts_base = _utc(captured_at)
    frames: list[np.ndarray] = []

    is_intrusion = alert_mode == "intrusion"
    accent = (68, 68, 239) if is_intrusion else (16, 185, 129)  # BGR red or emerald/amber
    if alert_mode == "warning":
        accent = (0, 179, 255)

    for idx in range(total_frames):
        canvas = np.full((h, w, 3), (22, 26, 33), dtype=np.uint8)
        # Architectural perspective lines (corridor / reception desk feel)
        cv2.line(canvas, (0, 70), (200, 130), (48, 56, 68), 2)
        cv2.line(canvas, (w, 70), (440, 130), (48, 56, 68), 2)
        cv2.line(canvas, (200, 130), (200, 290), (48, 56, 68), 2)
        cv2.line(canvas, (440, 130), (440, 290), (48, 56, 68), 2)
        cv2.line(canvas, (0, 340), (200, 290), (48, 56, 68), 2)
        cv2.line(canvas, (w, 340), (440, 290), (48, 56, 68), 2)
        cv2.rectangle(canvas, (240, 138), (345, 288), (58, 66, 78), 2)  # door frame
        cv2.rectangle(canvas, (256, 154), (329, 182), (42, 48, 58), -1)  # room plaque

        # Animated person bounding box + silhouette
        progress = idx / max(total_frames - 1, 1)
        px = int(120 + progress * 165)
        py = int(165 - progress * 10)
        pw, ph = 64, 135
        cv2.rectangle(canvas, (px + 18, py + 8), (px + 46, py + 36), (165, 175, 190), -1)
        cv2.rectangle(canvas, (px + 10, py + 38), (px + 54, py + 108), (130, 142, 158), -1)
        cv2.rectangle(canvas, (px, py), (px + pw, py + ph), accent, 2)
        cv2.putText(
            canvas,
            "INTRUDER" if is_intrusion else "GUEST TRACK",
            (px, max(24, py - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            accent,
            1,
            cv2.LINE_AA,
        )

        # Top CCTV HUD bar
        cv2.rectangle(canvas, (0, 0), (w, 38), (10, 14, 20), -1)
        if idx % 6 < 4:
            cv2.circle(canvas, (20, 19), 6, (40, 40, 240), -1)
        cv2.putText(canvas, f"REC  {camera_label[:34]}", (34, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 242, 250), 1, cv2.LINE_AA)
        sec_dt = ts_base + timedelta(seconds=idx / fps)
        cv2.putText(
            canvas,
            sec_dt.strftime("%Y-%m-%d %H:%M:%S"),
            (w - 195, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (203, 213, 225),
            1,
            cv2.LINE_AA,
        )

        # Bottom forensic banner
        cv2.rectangle(canvas, (0, h - 52), (w, h), (10, 14, 20), -1)
        cv2.putText(canvas, overlay_title[:56], (14, h - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.52, accent, 1, cv2.LINE_AA)
        cv2.putText(canvas, overlay_subtitle[:68], (14, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (203, 213, 225), 1, cv2.LINE_AA)
        frames.append(canvas)

    return save_frames_as_evidence_clip(
        db,
        account_id=account_id,
        location_id=location_id,
        camera_id=camera_id,
        camera_label=camera_label,
        frames_bgr=frames,
        fps=fps,
        captured_at=captured_at,
        is_demo=is_demo,
    )


def read_clip_frames_jpeg(file_path: str, max_frames: int = 120) -> list[bytes]:
    """Decode stored MP4 evidence clip into JPEG frames for reliable browser streaming."""
    abs_path = get_clip_abs_path(file_path)
    if not abs_path.exists():
        return []
    cap = cv2.VideoCapture(str(abs_path))
    if not cap.isOpened():
        return []
    out: list[bytes] = []
    try:
        while len(out) < max_frames:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            if ok_enc:
                out.append(bytes(buf))
    finally:
        cap.release()
    return out


def _publish_fault_alert(db: Session, alert: FaultAlert) -> None:
    room = db.query(Room).filter(Room.id == alert.room_id).first() if alert.room_id else None
    live_event_broker.publish(
        alert.account_id,
        "fault_alert",
        {
            "id": alert.id,
            "alert_code": alert.alert_code,
            "case_type": alert.case_type,
            "severity": alert.severity,
            "status": alert.status,
            "title": alert.title,
            "summary": alert.summary,
            "room_number": room.room_number if room else None,
            "expected_amount": float(alert.expected_amount) if alert.expected_amount is not None else None,
            "logged_amount": float(alert.logged_amount) if alert.logged_amount is not None else None,
            "unaccounted_amount": float(alert.unaccounted_amount) if alert.unaccounted_amount is not None else None,
            "observed_days": alert.observed_days,
            "logged_days": alert.logged_days,
            "evidence_clip_ids": alert.evidence_clip_ids or [],
            "detected_at": _utc(alert.detected_at).isoformat(),
        },
        location_id=alert.location_id,
    )


def _upsert_alert(
    db: Session,
    *,
    existing: FaultAlert | None,
    account_id: int,
    location_id: int,
    room_id: int | None,
    booking_id: int | None,
    case_type: str,
    severity: str,
    title: str,
    summary: str,
    observed_days: int | None = None,
    logged_days: int | None = None,
    expected_amount: float | None = None,
    logged_amount: float | None = None,
    unaccounted_amount: float | None = None,
    timeline_json: dict | None = None,
    evidence_clip_ids: Iterable[int] = (),
    primary_camera_id: int | None = None,
    detected_at: datetime | None = None,
    is_demo: bool = False,
) -> tuple[FaultAlert, bool]:
    clip_list = list(dict.fromkeys(int(cid) for cid in evidence_clip_ids if cid is not None))
    if existing:
        changed = False
        if existing.status == "dismissed":
            return existing, False
        for attr, val in (
            ("severity", severity),
            ("title", title),
            ("summary", summary),
            ("observed_days", observed_days),
            ("logged_days", logged_days),
            ("expected_amount", expected_amount),
            ("logged_amount", logged_amount),
            ("unaccounted_amount", unaccounted_amount),
            ("timeline_json", timeline_json),
            ("primary_camera_id", primary_camera_id),
        ):
            if getattr(existing, attr) != val:
                setattr(existing, attr, val)
                changed = True
        merged_clips = list(dict.fromkeys([*(existing.evidence_clip_ids or []), *clip_list]))
        if merged_clips != (existing.evidence_clip_ids or []):
            existing.evidence_clip_ids = merged_clips
            changed = True
        return existing, changed

    alert = FaultAlert(
        account_id=account_id,
        location_id=location_id,
        room_id=room_id,
        booking_id=booking_id,
        alert_code=_new_code("BG-ALT"),
        case_type=case_type,
        severity=severity,
        status="open",
        title=title[:200],
        summary=summary,
        observed_days=observed_days,
        logged_days=logged_days,
        expected_amount=expected_amount,
        logged_amount=logged_amount,
        unaccounted_amount=unaccounted_amount,
        timeline_json=timeline_json,
        evidence_clip_ids=clip_list,
        primary_camera_id=primary_camera_id,
        detected_at=_utc(detected_at),
        is_demo=is_demo,
    )
    db.add(alert)
    db.flush()
    return alert, True


def record_room_or_zone_activity(
    db: Session,
    *,
    account_id: int,
    location_id: int,
    camera: Camera | None,
    room: Room | None,
    activity_type: str,
    person_classification: str = "visitor",
    confidence_score: float = 0.9,
    track_id: str | None = None,
    person_profile_id: int | None = None,
    clip_frames_bgr: list[np.ndarray] | None = None,
    occurred_at: datetime | None = None,
    metadata_json: dict | None = None,
    is_demo: bool = False,
) -> tuple[RoomActivityEvent, list[FaultAlert]]:
    """
    Record CCTV room/reception/restricted-zone activity, save an evidence clip if frames exist
    (or synthesize a clip when an intrusion/anomaly occurs), and immediately run reconciliation.
    """
    ts = _utc(occurred_at)
    loc = db.query(Location).filter(Location.id == location_id).first()
    tz_name = loc.timezone if loc else "Asia/Kolkata"

    cam_label = "CCTV"
    if camera:
        dev = db.query(Device).filter(Device.id == camera.device_id).first()
        cam_label = f"{dev.device_code if dev else 'CAM'} - {camera.zone}"

    # Check if camera is configured as a restricted staff-only zone
    zone_rule: CameraZoneRule | None = None
    if camera:
        zone_rule = (
            db.query(CameraZoneRule)
            .filter(
                CameraZoneRule.account_id == account_id,
                CameraZoneRule.camera_id == camera.id,
                CameraZoneRule.is_active.is_(True),
            )
            .first()
        )
        if room is None and zone_rule and zone_rule.mapped_room_id:
            room = db.query(Room).filter(Room.id == zone_rule.mapped_room_id).first()

    effective_activity = activity_type
    if (
        zone_rule
        and zone_rule.zone_type == "restricted_staff_only"
        and zone_rule.alert_on_non_staff
        and person_classification != "staff"
        and _is_hour_in_restricted_window(ts, tz_name, zone_rule.restricted_start_hour, zone_rule.restricted_end_hour)
    ):
        effective_activity = "restricted_intrusion"

    clip: EvidenceClip | None = None
    if clip_frames_bgr:
        clip = save_frames_as_evidence_clip(
            db,
            account_id=account_id,
            location_id=location_id,
            camera_id=camera.id if camera else None,
            camera_label=cam_label,
            frames_bgr=clip_frames_bgr,
            captured_at=ts,
            is_demo=is_demo,
        )
    elif effective_activity in ("restricted_intrusion", "room_entry", "key_handover"):
        overlay_title = (
            f"RESTRICTED INTRUSION: {zone_rule.zone_name if zone_rule else cam_label}"
            if effective_activity == "restricted_intrusion"
            else f"ROOM {room.room_number} {effective_activity.upper()}" if room else effective_activity.upper()
        )
        clip = generate_synthetic_cctv_clip(
            db,
            account_id=account_id,
            location_id=location_id,
            camera_id=camera.id if camera else None,
            camera_label=cam_label,
            overlay_title=overlay_title,
            overlay_subtitle=f"Track {track_id or 'AUTO'} | Class: {person_classification}",
            alert_mode="intrusion" if effective_activity == "restricted_intrusion" else "warning",
            captured_at=ts,
            is_demo=is_demo,
        )

    ev = RoomActivityEvent(
        account_id=account_id,
        location_id=location_id,
        camera_id=camera.id if camera else None,
        room_id=room.id if room else None,
        person_profile_id=person_profile_id,
        track_id=track_id,
        activity_type=effective_activity,
        person_classification=person_classification,
        confidence_score=confidence_score,
        clip_id=clip.id if clip else None,
        metadata_json=metadata_json,
        is_demo=is_demo,
        occurred_at=ts,
    )
    db.add(ev)
    db.flush()

    created_alerts = reconcile_hospitality_faults(
        db,
        account_id=account_id,
        location_id=location_id,
        is_demo=is_demo,
        now=ts,
    )
    return ev, created_alerts


def reconcile_hospitality_faults(
    db: Session,
    *,
    account_id: int,
    location_id: int | None = None,
    is_demo: bool | None = None,
    now: datetime | None = None,
) -> list[FaultAlert]:
    """
    Cross-verify CCTV RoomActivityEvents against BookingRecords and CameraZoneRules
    to detect Cases 1-4:
      1) stay_duration_mismatch
      2) price_tier_mismatch
      3) unregistered_guest
      4) restricted_intrusion
    Returns newly created or significantly updated FaultAlerts.
    """
    ref_now = _utc(now)
    room_q = db.query(Room).filter(Room.account_id == account_id, Room.is_active.is_(True))
    booking_q = db.query(BookingRecord).filter(BookingRecord.account_id == account_id, BookingRecord.status != "cancelled")
    event_q = db.query(RoomActivityEvent).filter(RoomActivityEvent.account_id == account_id)

    if location_id is not None:
        room_q = room_q.filter(Room.location_id == location_id)
        booking_q = booking_q.filter(BookingRecord.location_id == location_id)
        event_q = event_q.filter(RoomActivityEvent.location_id == location_id)

    if is_demo is not None:
        room_q = room_q.filter(Room.is_demo.is_(is_demo))
        booking_q = booking_q.filter(BookingRecord.is_demo.is_(is_demo))
        event_q = event_q.filter(RoomActivityEvent.is_demo.is_(is_demo))

    rooms = room_q.all()
    room_map = {r.id: r for r in rooms}
    bookings = booking_q.order_by(BookingRecord.check_in_at.asc()).all()
    events = event_q.order_by(RoomActivityEvent.occurred_at.asc()).all()

    bookings_by_room: dict[int, list[BookingRecord]] = {}
    for b in bookings:
        bookings_by_room.setdefault(b.room_id, []).append(b)

    events_by_room: dict[int, list[RoomActivityEvent]] = {}
    for ev in events:
        if ev.room_id is not None:
            events_by_room.setdefault(ev.room_id, []).append(ev)

    newly_emitted: list[FaultAlert] = []

    # --- CASE 1 & CASE 2: Booking-level reconciliation ---
    for booking in bookings:
        room = room_map.get(booking.room_id)
        if not room:
            continue

        b_in = _utc(booking.check_in_at)
        b_out = _utc(booking.check_out_at)
        logged_days = max(1, int(booking.logged_days or max(1, (b_out.date() - b_in.date()).days)))
        room_events = [
            ev
            for ev in events_by_room.get(room.id, [])
            if ev.person_classification != "staff" and ev.activity_type != "restricted_intrusion"
        ]

        # Bound event window up to the next booking check-in on the same room
        room_b_list = bookings_by_room.get(room.id, [])
        next_b_in: datetime | None = None
        for cand in room_b_list:
            cand_in = _utc(cand.check_in_at)
            if cand.id != booking.id and cand_in > b_in:
                next_b_in = cand_in - timedelta(hours=2)
                break

        window_events = [
            ev
            for ev in room_events
            if _utc(ev.occurred_at) >= (b_in - timedelta(hours=6))
            and (next_b_in is None or _utc(ev.occurred_at) <= next_b_in)
        ]

        # CASE 1: Stay Duration Mismatch
        if window_events:
            first_ev_ts = _utc(window_events[0].occurred_at)
            last_ev_ts = _utc(window_events[-1].occurred_at)
            effective_start = min(b_in, first_ev_ts)
            observed_span_days = max(1, (last_ev_ts.date() - effective_start.date()).days)
            if observed_span_days > logged_days:
                expected_total = round(observed_span_days * float(room.expected_nightly_rate), 2)
                logged_total = round(float(booking.logged_total_amount), 2)
                unaccounted = round(max(0.0, expected_total - logged_total), 2)
                clips = [ev.clip_id for ev in window_events if ev.clip_id is not None]
                existing = (
                    db.query(FaultAlert)
                    .filter(
                        FaultAlert.account_id == account_id,
                        FaultAlert.booking_id == booking.id,
                        FaultAlert.case_type == "stay_duration_mismatch",
                    )
                    .first()
                )
                timeline = {
                    "room_number": room.room_number,
                    "booking_ref": booking.booking_ref,
                    "cctv_start": effective_start.isoformat(),
                    "cctv_end": last_ev_ts.isoformat(),
                    "booking_start": b_in.isoformat(),
                    "booking_end": b_out.isoformat(),
                    "observed_days": observed_span_days,
                    "logged_days": logged_days,
                    "events": [
                        {
                            "activity_type": ev.activity_type,
                            "occurred_at": _utc(ev.occurred_at).isoformat(),
                            "camera_id": ev.camera_id,
                            "clip_id": ev.clip_id,
                        }
                        for ev in window_events[-12:]
                    ],
                }
                alert, changed = _upsert_alert(
                    db,
                    existing=existing,
                    account_id=account_id,
                    location_id=booking.location_id,
                    room_id=room.id,
                    booking_id=booking.id,
                    case_type="stay_duration_mismatch",
                    severity="critical" if (observed_span_days - logged_days) >= 2 else "high",
                    title=f"Possible Mismatch - Room {room.room_number}",
                    summary=(
                        f"CCTV observed {observed_span_days} day(s) of guest stay for Room {room.room_number}, "
                        f"but booking {booking.booking_ref} logged only {logged_days} day(s). "
                        f"Unaccounted stay revenue: ₹{unaccounted:,.0f}."
                    ),
                    observed_days=observed_span_days,
                    logged_days=logged_days,
                    expected_amount=expected_total,
                    logged_amount=logged_total,
                    unaccounted_amount=unaccounted,
                    timeline_json=timeline,
                    evidence_clip_ids=clips,
                    primary_camera_id=room.corridor_camera_id or room.reception_camera_id,
                    detected_at=last_ev_ts,
                    is_demo=booking.is_demo,
                )
                if changed:
                    newly_emitted.append(alert)

        # CASE 2: Room Tier / Price Mismatch
        expected_rate = float(room.expected_nightly_rate)
        logged_rate = float(booking.logged_nightly_rate)
        if expected_rate > logged_rate + 0.01:
            expected_amt = round(expected_rate * logged_days, 2)
            logged_amt = round(logged_rate * logged_days, 2)
            diff_amt = round(max(0.0, expected_amt - logged_amt), 2)
            clips = [ev.clip_id for ev in window_events if ev.clip_id is not None]
            existing = (
                db.query(FaultAlert)
                .filter(
                    FaultAlert.account_id == account_id,
                    FaultAlert.booking_id == booking.id,
                    FaultAlert.case_type == "price_tier_mismatch",
                )
                .first()
            )
            timeline = {
                "room_number": room.room_number,
                "actual_tier": room.room_tier,
                "booked_tier": booking.booked_tier,
                "booking_ref": booking.booking_ref,
                "expected_nightly_rate": expected_rate,
                "logged_nightly_rate": logged_rate,
                "logged_days": logged_days,
                "events": [
                    {
                        "activity_type": ev.activity_type,
                        "occurred_at": _utc(ev.occurred_at).isoformat(),
                        "camera_id": ev.camera_id,
                        "clip_id": ev.clip_id,
                    }
                    for ev in window_events[-8:]
                ],
            }
            alert, changed = _upsert_alert(
                db,
                existing=existing,
                account_id=account_id,
                location_id=booking.location_id,
                room_id=room.id,
                booking_id=booking.id,
                case_type="price_tier_mismatch",
                severity="critical" if diff_amt >= 2000 else "high",
                title=f"Possible Price Mismatch: ₹{diff_amt:,.0f} | Room {room.room_number}",
                summary=(
                    f"Room {room.room_number} ({room.room_tier}, ₹{expected_rate:,.0f}/night) was entered in "
                    f"booking {booking.booking_ref} as {booking.booked_tier} (₹{logged_rate:,.0f}/night). "
                    f"Discrepancy: ₹{diff_amt:,.0f}."
                ),
                observed_days=logged_days,
                logged_days=logged_days,
                expected_amount=expected_amt,
                logged_amount=logged_amt,
                unaccounted_amount=diff_amt,
                timeline_json=timeline,
                evidence_clip_ids=clips,
                primary_camera_id=room.corridor_camera_id or room.reception_camera_id,
                detected_at=(window_events[-1].occurred_at if window_events else booking.created_at),
                is_demo=booking.is_demo,
            )
            if changed:
                newly_emitted.append(alert)

    # --- CASE 3: Unregistered Guest / Missing Booking Entry ---
    for room_id, r_events in events_by_room.items():
        room = room_map.get(room_id)
        if not room:
            continue
        r_bookings = bookings_by_room.get(room_id, [])
        unmatched_events: list[RoomActivityEvent] = []
        for ev in r_events:
            if ev.person_classification == "staff" or ev.activity_type == "restricted_intrusion":
                continue
            if ev.activity_type not in ("key_handover", "room_entry", "reception_checkin"):
                continue
            ev_ts = _utc(ev.occurred_at)
            has_booking = any(
                (_utc(b.check_in_at) - timedelta(hours=4)) <= ev_ts <= (_utc(b.check_out_at) + timedelta(hours=4))
                for b in r_bookings
            )
            if not has_booking:
                unmatched_events.append(ev)

        if unmatched_events:
            latest_ev = unmatched_events[-1]
            # Group per room open unregistered alert
            existing = (
                db.query(FaultAlert)
                .filter(
                    FaultAlert.account_id == account_id,
                    FaultAlert.room_id == room.id,
                    FaultAlert.case_type == "unregistered_guest",
                    FaultAlert.status.in_(("open", "acknowledged")),
                )
                .first()
            )
            clips = [ev.clip_id for ev in unmatched_events if ev.clip_id is not None]
            expected_amt = round(float(room.expected_nightly_rate), 2)
            timeline = {
                "room_number": room.room_number,
                "room_tier": room.room_tier,
                "no_active_booking": True,
                "events": [
                    {
                        "activity_type": ev.activity_type,
                        "occurred_at": _utc(ev.occurred_at).isoformat(),
                        "camera_id": ev.camera_id,
                        "clip_id": ev.clip_id,
                    }
                    for ev in unmatched_events[-6:]
                ],
            }
            alert, changed = _upsert_alert(
                db,
                existing=existing,
                account_id=account_id,
                location_id=room.location_id,
                room_id=room.id,
                booking_id=None,
                case_type="unregistered_guest",
                severity="critical",
                title=f"Possible Unregistered Guest - Room {room.room_number}",
                summary=(
                    f"Room {room.room_number} — Guest key handover / room entry detected on CCTV with "
                    f"no active booking found in the register."
                ),
                observed_days=1,
                logged_days=0,
                expected_amount=expected_amt,
                logged_amount=0.0,
                unaccounted_amount=expected_amt,
                timeline_json=timeline,
                evidence_clip_ids=clips,
                primary_camera_id=latest_ev.camera_id or room.corridor_camera_id,
                detected_at=latest_ev.occurred_at,
                is_demo=latest_ev.is_demo,
            )
            if changed:
                newly_emitted.append(alert)

    # --- CASE 4: Restricted Area Intrusion ---
    intrusion_events = [ev for ev in events if ev.activity_type == "restricted_intrusion"]
    for ev in intrusion_events:
        cam = db.query(Camera).filter(Camera.id == ev.camera_id).first() if ev.camera_id else None
        zone_rule = (
            db.query(CameraZoneRule)
            .filter(CameraZoneRule.account_id == account_id, CameraZoneRule.camera_id == ev.camera_id)
            .first()
            if ev.camera_id
            else None
        )
        zone_label = (zone_rule.zone_name if zone_rule else None) or (cam.zone if cam else "Restricted Area")
        # Deduplicate per event timestamp/camera
        existing = (
            db.query(FaultAlert)
            .filter(
                FaultAlert.account_id == account_id,
                FaultAlert.case_type == "restricted_intrusion",
                FaultAlert.primary_camera_id == ev.camera_id,
                FaultAlert.detected_at == _utc(ev.occurred_at),
            )
            .first()
        )
        if existing:
            continue
        timeline = {
            "zone_name": zone_label,
            "camera_id": ev.camera_id,
            "track_id": ev.track_id,
            "person_classification": ev.person_classification,
            "events": [
                {
                    "activity_type": "restricted_intrusion",
                    "occurred_at": _utc(ev.occurred_at).isoformat(),
                    "camera_id": ev.camera_id,
                    "clip_id": ev.clip_id,
                }
            ],
        }
        alert, changed = _upsert_alert(
            db,
            existing=None,
            account_id=account_id,
            location_id=ev.location_id,
            room_id=ev.room_id,
            booking_id=None,
            case_type="restricted_intrusion",
            severity="critical",
            title=f"Restricted Area Intrusion - {zone_label}",
            summary=(
                f"Unauthorized entry detected in {zone_label} at {_utc(ev.occurred_at).strftime('%H:%M:%S')} "
                f"(Track {ev.track_id or 'AUTO'}). Instant video evidence clip attached."
            ),
            timeline_json=timeline,
            evidence_clip_ids=[ev.clip_id] if ev.clip_id else [],
            primary_camera_id=ev.camera_id,
            detected_at=ev.occurred_at,
            is_demo=ev.is_demo,
        )
        if changed:
            newly_emitted.append(alert)

    for alert in newly_emitted:
        _publish_fault_alert(db, alert)

    return newly_emitted


def ensure_demo_hospitality_data(db: Session, account_id: int) -> None:
    """
    Idempotently seed realistic Hotel Rooms, Camera Zone Rules, Booking Records,
    and all 4 reference Video Cases (with playable MP4 clips) for the demo hotel location.
    """
    existing_rooms = db.query(Room).filter(Room.account_id == account_id).count()
    if existing_rooms > 0:
        return

    loc = (
        db.query(Location)
        .filter(Location.account_id == account_id, Location.industry == "Hotel")
        .first()
    )
    if not loc:
        loc = db.query(Location).filter(Location.account_id == account_id).first()
    if not loc:
        return

    from app.models import Organization

    org = db.query(Organization).filter(Organization.id == loc.organization_id).first()
    if not org:
        return

    # Find reception cam on this location, and ensure corridor & restricted cams exist
    reception_cam = (
        db.query(Camera)
        .filter(Camera.account_id == account_id, Camera.location_id == loc.id)
        .order_by(Camera.id.asc())
        .first()
    )

    def _ensure_cam(code: str, name: str, zone: str) -> Camera:
        dev = db.query(Device).filter(Device.device_code == code).first()
        if dev:
            cam_row = db.query(Camera).filter(Camera.device_id == dev.id).first()
            if cam_row:
                return cam_row
        dev = Device(
            account_id=account_id,
            organization_id=org.id,
            location_id=loc.id,
            device_code=code,
            name=name,
            kind="camera",
            device_type="IP Camera",
            status="Pending",
            is_demo=True,
        )
        db.add(dev)
        db.flush()
        cam_row = Camera(
            device_id=dev.id,
            account_id=account_id,
            location_id=loc.id,
            zone=zone,
            model_name="BillGuard Vision Edge (RTSP/ONVIF)",
            supports_occupancy=True,
        )
        db.add(cam_row)
        db.flush()
        return cam_row

    if reception_cam is None:
        reception_cam = _ensure_cam("BG-CAM-003", "Hotel Lobby Reception Cam", "Lobby Reception")
    corridor_cam = _ensure_cam("BG-CAM-004", "Corridor Room 205/305 Cam", "Corridor Rooms 204-305")
    restricted_cam = _ensure_cam("BG-CAM-005", "Service Corridor Restricted Cam", "Service Corridor (Staff Only)")

    # Rooms matching Cases 1, 2, 3
    r205 = Room(
        account_id=account_id,
        location_id=loc.id,
        room_number="205",
        room_tier="Standard",
        expected_nightly_rate=2000.0,
        corridor_camera_id=corridor_cam.id,
        reception_camera_id=reception_cam.id,
        is_demo=True,
    )
    r305 = Room(
        account_id=account_id,
        location_id=loc.id,
        room_number="305",
        room_tier="Premium",
        expected_nightly_rate=5000.0,
        corridor_camera_id=corridor_cam.id,
        reception_camera_id=reception_cam.id,
        is_demo=True,
    )
    r204 = Room(
        account_id=account_id,
        location_id=loc.id,
        room_number="204",
        room_tier="Standard",
        expected_nightly_rate=2000.0,
        corridor_camera_id=corridor_cam.id,
        reception_camera_id=reception_cam.id,
        is_demo=True,
    )
    db.add_all([r205, r305, r204])
    db.flush()

    # Camera Zone Rules
    db.add_all(
        [
            CameraZoneRule(
                account_id=account_id,
                location_id=loc.id,
                camera_id=reception_cam.id,
                zone_name="Front Desk Reception",
                zone_type="reception",
                alert_on_non_staff=False,
                is_demo=True,
            ),
            CameraZoneRule(
                account_id=account_id,
                location_id=loc.id,
                camera_id=corridor_cam.id,
                zone_name="2nd & 3rd Floor Guest Corridor",
                zone_type="corridor_room",
                mapped_room_id=r305.id,
                alert_on_non_staff=False,
                is_demo=True,
            ),
            CameraZoneRule(
                account_id=account_id,
                location_id=loc.id,
                camera_id=restricted_cam.id,
                zone_name="Service Corridor (Staff Only)",
                zone_type="restricted_staff_only",
                restricted_start_hour=None,
                restricted_end_hour=None,
                alert_on_non_staff=True,
                is_demo=True,
            ),
        ]
    )
    db.flush()

    now = datetime.now(timezone.utc)

    # CASE 1: Room 205 — Guest stayed 5 days, manager logged only 2 days (₹4,000 vs ₹10,000)
    c1_in = now - timedelta(days=5)
    c1_out_logged = c1_in + timedelta(days=2)
    b1 = BookingRecord(
        account_id=account_id,
        location_id=loc.id,
        room_id=r205.id,
        booking_ref="BKG-2026-205",
        guest_label="Walk-in Guest (Room 205)",
        booked_tier="Standard",
        logged_nightly_rate=2000.0,
        logged_total_amount=4000.0,
        payment_mode="Cash",
        check_in_at=c1_in,
        check_out_at=c1_out_logged,
        logged_days=2,
        status="checked_out",
        notes="Register logged 2 days only",
        is_demo=True,
    )
    db.add(b1)
    db.flush()

    c1_clip_in = generate_synthetic_cctv_clip(
        db,
        account_id=account_id,
        location_id=loc.id,
        camera_id=reception_cam.id,
        camera_label="CCTV 01 - RECEPTION",
        overlay_title="CASE 1: CHECK-IN DAY 1 (ROOM 205)",
        overlay_subtitle="Guest Check-in Observed | Stay Started",
        alert_mode="warning",
        captured_at=c1_in,
        is_demo=True,
    )
    c1_clip_out = generate_synthetic_cctv_clip(
        db,
        account_id=account_id,
        location_id=loc.id,
        camera_id=corridor_cam.id,
        camera_label="CCTV 02 - CORRIDOR ROOM 205",
        overlay_title="CASE 1: DAY 5 CHECK-OUT OBSERVED",
        overlay_subtitle="Observed: 5 Days | Registered: 2 Days",
        alert_mode="intrusion",
        captured_at=now - timedelta(hours=2),
        is_demo=True,
    )
    db.add_all(
        [
            RoomActivityEvent(
                account_id=account_id,
                location_id=loc.id,
                camera_id=reception_cam.id,
                room_id=r205.id,
                track_id="TRK-205-IN",
                activity_type="reception_checkin",
                person_classification="visitor",
                confidence_score=0.93,
                clip_id=c1_clip_in.id if c1_clip_in else None,
                is_demo=True,
                occurred_at=c1_in,
            ),
            RoomActivityEvent(
                account_id=account_id,
                location_id=loc.id,
                camera_id=corridor_cam.id,
                room_id=r205.id,
                track_id="TRK-205-D3",
                activity_type="room_entry",
                person_classification="visitor",
                confidence_score=0.91,
                is_demo=True,
                occurred_at=c1_in + timedelta(days=3),
            ),
            RoomActivityEvent(
                account_id=account_id,
                location_id=loc.id,
                camera_id=reception_cam.id,
                room_id=r205.id,
                track_id="TRK-205-OUT",
                activity_type="reception_checkout",
                person_classification="visitor",
                confidence_score=0.94,
                clip_id=c1_clip_out.id if c1_clip_out else None,
                is_demo=True,
                occurred_at=now - timedelta(hours=2),
            ),
        ]
    )

    # CASE 2: Room 305 — Premium ₹5,000 room logged as Standard ₹2,000 (₹3,000 discrepancy)
    c2_in = now - timedelta(hours=4)
    b2 = BookingRecord(
        account_id=account_id,
        location_id=loc.id,
        room_id=r305.id,
        booking_ref="BKG-2026-305",
        guest_label="Walk-in Guest (Room 305)",
        booked_tier="Standard",
        logged_nightly_rate=2000.0,
        logged_total_amount=2000.0,
        payment_mode="Cash",
        check_in_at=c2_in,
        check_out_at=c2_in + timedelta(days=1),
        logged_days=1,
        status="checked_in",
        notes="Entered as Standard Rs.2,000 in register",
        is_demo=True,
    )
    db.add(b2)
    db.flush()

    c2_clip = generate_synthetic_cctv_clip(
        db,
        account_id=account_id,
        location_id=loc.id,
        camera_id=corridor_cam.id,
        camera_label="CCTV 02 - CORRIDOR ROOM 305",
        overlay_title="CASE 2: PREMIUM 305 ENTRY (LOGGED STANDARD)",
        overlay_subtitle="Expected Rs.5,000 | Logged Rs.2,000 | Diff Rs.3,000",
        alert_mode="warning",
        captured_at=now - timedelta(hours=3),
        is_demo=True,
    )
    db.add(
        RoomActivityEvent(
            account_id=account_id,
            location_id=loc.id,
            camera_id=corridor_cam.id,
            room_id=r305.id,
            track_id="TRK-305-IN",
            activity_type="room_entry",
            person_classification="visitor",
            confidence_score=0.95,
            clip_id=c2_clip.id if c2_clip else None,
            is_demo=True,
            occurred_at=now - timedelta(hours=3),
        )
    )

    # CASE 3: Room 204 — Cash paid, key handover + corridor entry, ZERO booking record
    c3_clip_rec = generate_synthetic_cctv_clip(
        db,
        account_id=account_id,
        location_id=loc.id,
        camera_id=reception_cam.id,
        camera_label="CAM-01 RECEPTION",
        overlay_title="CASE 3: KEY HANDOVER (NO BOOKING FOUND)",
        overlay_subtitle="Cash Payment + Room 204 Key Transfer",
        alert_mode="intrusion",
        captured_at=now - timedelta(minutes=45),
        is_demo=True,
    )
    c3_clip_cor = generate_synthetic_cctv_clip(
        db,
        account_id=account_id,
        location_id=loc.id,
        camera_id=corridor_cam.id,
        camera_label="CAM-02 CORRIDOR ROOM 204",
        overlay_title="CASE 3: UNREGISTERED ROOM 204 ENTRY",
        overlay_subtitle="No Active Booking Record in Register",
        alert_mode="intrusion",
        captured_at=now - timedelta(minutes=43),
        is_demo=True,
    )
    db.add_all(
        [
            RoomActivityEvent(
                account_id=account_id,
                location_id=loc.id,
                camera_id=reception_cam.id,
                room_id=r204.id,
                track_id="TRK-204-KEY",
                activity_type="key_handover",
                person_classification="visitor",
                confidence_score=0.92,
                clip_id=c3_clip_rec.id if c3_clip_rec else None,
                is_demo=True,
                occurred_at=now - timedelta(minutes=45),
            ),
            RoomActivityEvent(
                account_id=account_id,
                location_id=loc.id,
                camera_id=corridor_cam.id,
                room_id=r204.id,
                track_id="TRK-204-ENT",
                activity_type="room_entry",
                person_classification="visitor",
                confidence_score=0.94,
                clip_id=c3_clip_cor.id if c3_clip_cor else None,
                is_demo=True,
                occurred_at=now - timedelta(minutes=43),
            ),
        ]
    )

    # CASE 4: Restricted Service Corridor Intrusion (03:14)
    intrusion_ts = now - timedelta(minutes=18)
    c4_clip = generate_synthetic_cctv_clip(
        db,
        account_id=account_id,
        location_id=loc.id,
        camera_id=restricted_cam.id,
        camera_label="CAM 04 - SERVICE CORRIDOR (STAFF ONLY)",
        overlay_title="CASE 4: UNAUTHORIZED ENTRY DETECTED",
        overlay_subtitle="Restricted Staff-Only Zone | Track TRK-INTR-04",
        alert_mode="intrusion",
        captured_at=intrusion_ts,
        is_demo=True,
    )
    db.add(
        RoomActivityEvent(
            account_id=account_id,
            location_id=loc.id,
            camera_id=restricted_cam.id,
            room_id=None,
            track_id="TRK-INTR-04",
            activity_type="restricted_intrusion",
            person_classification="unknown",
            confidence_score=0.96,
            clip_id=c4_clip.id if c4_clip else None,
            is_demo=True,
            occurred_at=intrusion_ts,
        )
    )

    db.flush()
    reconcile_hospitality_faults(db, account_id=account_id, location_id=loc.id, is_demo=True, now=now)
    db.commit()
