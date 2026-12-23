from collections import defaultdict
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session
from app.models import Location, OccupancySnapshot, PosIntegration, PosTransaction, VisitorEvent


METHODOLOGY_NOTE = (
    "POS transaction counts represent completed checkout events and are not "
    "necessarily confirmed unique customers (a single visitor may complete multiple "
    "purchases, or a group may pay on a single bill)."
)

IST_FALLBACK = timezone(timedelta(hours=5, minutes=30))


def _resolve_tz(tz_name: str) -> tzinfo:
    try:
        return ZoneInfo(tz_name)
    except Exception:
        if tz_name == "Asia/Kolkata":
            return IST_FALLBACK
        return timezone.utc


def _to_tz(dt: datetime, tz_name: str) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_resolve_tz(tz_name))


def _window_bounds(range_key: str, tz_name: str) -> tuple[datetime, datetime]:
    now_local = _to_tz(datetime.now(timezone.utc), tz_name)
    end_local = now_local.replace(hour=23, minute=59, second=59, microsecond=999999)
    if range_key == "7d":
        start_local = (now_local - timedelta(days=6)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    elif range_key == "30d":
        start_local = (now_local - timedelta(days=29)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    else:
        start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def compute_combined_analytics(
    db: Session,
    *,
    account_id: int,
    location_ids: list[int],
    range_key: str = "today",
) -> dict:
    if not location_ids:
        return {
            "range": range_key,
            "timezone": "Asia/Kolkata",
            "is_demo_data": False,
            "total_visitors": 0,
            "total_entries": 0,
            "total_exits": 0,
            "current_occupancy": 0,
            "total_sales": 0.0,
            "transaction_count": 0,
            "avg_transaction_value": 0.0,
            "sales_per_visitor": 0.0,
            "transactions_per_visitor": 0.0,
            "peak_window": "—",
            "pos_breakdown": [],
            "hourly": [],
            "daily": [],
            "methodology_note": METHODOLOGY_NOTE,
        }

    locs = (
        db.query(Location)
        .filter(Location.account_id == account_id, Location.id.in_(location_ids))
        .all()
    )
    tz_name = locs[0].timezone if locs else "Asia/Kolkata"
    start_utc, end_utc = _window_bounds(range_key, tz_name)

    visitor_events = (
        db.query(VisitorEvent)
        .filter(
            VisitorEvent.account_id == account_id,
            VisitorEvent.location_id.in_(location_ids),
            VisitorEvent.occurred_at >= start_utc,
            VisitorEvent.occurred_at <= end_utc,
        )
        .order_by(VisitorEvent.occurred_at.asc())
        .all()
    )
    has_live_camera = any(not e.is_demo for e in visitor_events)
    if has_live_camera:
        visitor_events = [e for e in visitor_events if not e.is_demo]

    integrations = (
        db.query(PosIntegration)
        .filter(
            PosIntegration.account_id == account_id,
            PosIntegration.location_id.in_(location_ids),
        )
        .order_by(PosIntegration.id.asc())
        .all()
    )
    int_map = {i.id: i for i in integrations}

    txns = (
        db.query(PosTransaction)
        .filter(
            PosTransaction.account_id == account_id,
            PosTransaction.location_id.in_(location_ids),
            PosTransaction.occurred_at >= start_utc,
            PosTransaction.occurred_at <= end_utc,
        )
        .order_by(PosTransaction.occurred_at.asc())
        .all()
    )

    total_entries = sum(e.entries_count for e in visitor_events)
    total_exits = sum(e.exits_count for e in visitor_events)
    total_visitors = total_entries
    live_snaps = (
        db.query(OccupancySnapshot)
        .filter(
            OccupancySnapshot.account_id == account_id,
            OccupancySnapshot.location_id.in_(location_ids),
            OccupancySnapshot.is_demo.is_(False),
        )
        .all()
    )
    if live_snaps:
        current_occupancy = sum(s.total_occupancy for s in live_snaps)
        has_live_camera = True
    else:
        latest_occ_by_loc: dict[int, int] = {}
        for e in visitor_events:
            if e.occupancy_estimate is not None:
                latest_occ_by_loc[e.location_id] = e.occupancy_estimate
        current_occupancy = sum(latest_occ_by_loc.values())

    active_txns = [t for t in txns if t.status not in ("cancelled", "voided")]
    has_live_pos = any(not t.is_demo for t in active_txns)
    if has_live_pos:
        active_txns = [t for t in active_txns if not t.is_demo]
    total_sales = round(sum(float(t.net_amount) for t in active_txns), 2)
    transaction_count = len(active_txns)
    avg_tx = round(total_sales / transaction_count, 2) if transaction_count > 0 else 0.0
    sales_per_visitor = round(total_sales / total_visitors, 2) if total_visitors > 0 else 0.0
    tx_per_visitor = round(transaction_count / total_visitors, 4) if total_visitors > 0 else 0.0

    # Dynamic POS Breakdown (POS 1, POS 2, ... POS N)
    pos_sales_map: dict[int, float] = defaultdict(float)
    pos_count_map: dict[int, int] = defaultdict(int)
    for t in active_txns:
        pos_sales_map[t.integration_id] += float(t.net_amount)
        pos_count_map[t.integration_id] += 1

    pos_breakdown = [
        {
            "integration_id": item.id,
            "terminal_code": item.terminal_code,
            "terminal_label": item.terminal_label,
            "provider_name": item.provider_name,
            "sales": round(pos_sales_map[item.id], 2),
            "transactions": pos_count_map[item.id],
            "status": item.status,
            "is_demo": item.is_demo,
        }
        for item in integrations
    ]

    # Hourly and Daily aggregation aligned to Location timezone
    hourly_buckets: dict[str, dict] = defaultdict(
        lambda: {
            "hour": "",
            "visitors": 0,
            "entries": 0,
            "exits": 0,
            "pos1Sales": 0.0,
            "pos2Sales": 0.0,
            "totalSales": 0.0,
            "transactions": 0,
        }
    )
    daily_buckets: dict[str, dict] = defaultdict(
        lambda: {
            "label": "",
            "visitors": 0,
            "entries": 0,
            "exits": 0,
            "pos1Sales": 0.0,
            "pos2Sales": 0.0,
            "totalSales": 0.0,
            "transactions": 0,
        }
    )

    pos1_id = integrations[0].id if len(integrations) >= 1 else None
    pos2_id = integrations[1].id if len(integrations) >= 2 else None

    for e in visitor_events:
        local_dt = _to_tz(e.occurred_at, tz_name)
        hr_key = local_dt.strftime("%H:00")
        day_key = local_dt.strftime("%Y-%m-%d")

        hb = hourly_buckets[hr_key]
        hb["hour"] = hr_key
        hb["visitors"] += e.entries_count
        hb["entries"] += e.entries_count
        hb["exits"] += e.exits_count

        db_row = daily_buckets[day_key]
        db_row["label"] = day_key
        db_row["visitors"] += e.entries_count
        db_row["entries"] += e.entries_count
        db_row["exits"] += e.exits_count

    for t in active_txns:
        local_dt = _to_tz(t.occurred_at, tz_name)
        hr_key = local_dt.strftime("%H:00")
        day_key = local_dt.strftime("%Y-%m-%d")
        amt = float(t.net_amount)

        hb = hourly_buckets[hr_key]
        hb["hour"] = hr_key
        hb["totalSales"] = round(hb["totalSales"] + amt, 2)
        hb["transactions"] += 1
        if t.integration_id == pos1_id:
            hb["pos1Sales"] = round(hb["pos1Sales"] + amt, 2)
        elif t.integration_id == pos2_id or (
            t.integration_id in int_map and "2" in int_map[t.integration_id].terminal_label
        ):
            hb["pos2Sales"] = round(hb["pos2Sales"] + amt, 2)

        db_row = daily_buckets[day_key]
        db_row["label"] = day_key
        db_row["totalSales"] = round(db_row["totalSales"] + amt, 2)
        db_row["transactions"] += 1
        if t.integration_id == pos1_id:
            db_row["pos1Sales"] = round(db_row["pos1Sales"] + amt, 2)
        else:
            db_row["pos2Sales"] = round(db_row["pos2Sales"] + amt, 2)

    hourly_list = [hourly_buckets[k] for k in sorted(hourly_buckets.keys())]
    daily_list = [daily_buckets[k] for k in sorted(daily_buckets.keys())]

    peak_window = "—"
    if hourly_list:
        peak_row = max(hourly_list, key=lambda r: r["visitors"])
        peak_hr = int(peak_row["hour"][:2])
        peak_window = f"{peak_hr:02d}:00 – {peak_hr + 1:02d}:00"

    is_demo_data = bool(
        (visitor_events or active_txns) and not has_live_camera and not has_live_pos
    )

    return {
        "range": range_key,
        "timezone": tz_name,
        "is_demo_data": is_demo_data,
        "has_live_camera": has_live_camera,
        "has_live_pos": has_live_pos,
        "total_visitors": total_visitors,
        "total_entries": total_entries,
        "total_exits": total_exits,
        "current_occupancy": current_occupancy,
        "total_sales": total_sales,
        "transaction_count": transaction_count,
        "avg_transaction_value": avg_tx,
        "sales_per_visitor": sales_per_visitor,
        "transactions_per_visitor": tx_per_visitor,
        "peak_window": peak_window,
        "pos_breakdown": pos_breakdown,
        "hourly": hourly_list,
        "daily": daily_list,
        "methodology_note": METHODOLOGY_NOTE,
    }
