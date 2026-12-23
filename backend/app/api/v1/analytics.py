import csv
import io
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Location
from app.security.deps import (
    AuthContext,
    ensure_location_access,
    filter_authorized_location_ids,
    get_current_auth,
)
from app.services.analytics_service import compute_combined_analytics

router = APIRouter(tags=["Analytics & Reports"])


def _resolve_location_ids(
    auth: AuthContext,
    db: Session,
    location_id: int | None,
) -> list[int]:
    all_ids = [
        loc.id
        for loc in db.query(Location)
        .filter(Location.account_id == auth.account_id)
        .all()
    ]
    authorized = filter_authorized_location_ids(auth, all_ids)
    if location_id is not None:
        ensure_location_access(auth, location_id)
        return [location_id] if location_id in authorized else []
    return authorized


@router.get("/dashboard/summary")
def dashboard_summary(
    location_id: int | None = None,
    range: str = Query(default="today", pattern="^(today|7d|30d)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    loc_ids = _resolve_location_ids(auth, db, location_id)
    return compute_combined_analytics(
        db, account_id=auth.account_id, location_ids=loc_ids, range_key=range
    )


@router.get("/analytics/hourly")
def analytics_hourly(
    location_id: int | None = None,
    range: str = Query(default="today", pattern="^(today|7d|30d)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    loc_ids = _resolve_location_ids(auth, db, location_id)
    data = compute_combined_analytics(
        db, account_id=auth.account_id, location_ids=loc_ids, range_key=range
    )
    return {"range": range, "timezone": data["timezone"], "series": data["hourly"]}


@router.get("/analytics/daily")
def analytics_daily(
    location_id: int | None = None,
    range: str = Query(default="7d", pattern="^(today|7d|30d)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    loc_ids = _resolve_location_ids(auth, db, location_id)
    data = compute_combined_analytics(
        db, account_id=auth.account_id, location_ids=loc_ids, range_key=range
    )
    return {"range": range, "timezone": data["timezone"], "series": data["daily"]}


@router.get("/analytics/visitor-sales")
def analytics_visitor_sales(
    location_id: int | None = None,
    range: str = Query(default="today", pattern="^(today|7d|30d)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    loc_ids = _resolve_location_ids(auth, db, location_id)
    data = compute_combined_analytics(
        db, account_id=auth.account_id, location_ids=loc_ids, range_key=range
    )
    return {
        "range": range,
        "total_visitors": data["total_visitors"],
        "transaction_count": data["transaction_count"],
        "total_sales": data["total_sales"],
        "sales_per_visitor": data["sales_per_visitor"],
        "transactions_per_visitor": data["transactions_per_visitor"],
        "peak_window": data["peak_window"],
        "methodology_note": data["methodology_note"],
        "series": data["hourly"] if range == "today" else data["daily"],
    }


@router.get("/analytics/pos-breakdown")
def analytics_pos_breakdown(
    location_id: int | None = None,
    range: str = Query(default="today", pattern="^(today|7d|30d)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    loc_ids = _resolve_location_ids(auth, db, location_id)
    data = compute_combined_analytics(
        db, account_id=auth.account_id, location_ids=loc_ids, range_key=range
    )
    return {
        "range": range,
        "total_sales": data["total_sales"],
        "terminals": data["pos_breakdown"],
    }


@router.get("/reports/export")
def export_report_csv(
    location_id: int | None = None,
    range: str = Query(default="today", pattern="^(today|7d|30d)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    loc_ids = _resolve_location_ids(auth, db, location_id)
    data = compute_combined_analytics(
        db, account_id=auth.account_id, location_ids=loc_ids, range_key=range
    )
    rows = data["hourly"] if range == "today" else data["daily"]
    period_key = "hour" if range == "today" else "label"

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Period", "Visitors", "Entries", "Exits", "POS 1 Sales", "POS 2 Sales", "Total Sales", "Transactions"]
    )
    for r in rows:
        writer.writerow(
            [
                r[period_key],
                r["visitors"],
                r["entries"],
                r["exits"],
                r["pos1Sales"],
                r["pos2Sales"],
                r["totalSales"],
                r["transactions"],
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="billguard-ai-{range}-report.csv"'
        },
    )
