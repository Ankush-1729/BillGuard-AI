from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import (
    AccountMember,
    Bus,
    BusCameraDevice,
    BusOccupancyRecord,
    BusPosIntegration,
    BusRevenueRecord,
    Conductor,
    ConductorAssignment,
    Driver,
    DriverAssignment,
    Fleet,
    GpsDevice,
    GpsLocationEvent,
    Organization,
    PassengerEvent,
    Route,
    RouteStop,
    Subscription,
    Trip,
    TripAssignment,
    User,
)
from app.schemas.fleet import (
    BulkBusRegisterRequest,
    BusCreateRequest,
    BusPassengerEventRequest,
    BusPosConnectRequest,
    BusTicketTransactionRequest,
    BusUpdateRequest,
    ConductorCreateRequest,
    CrewAssignmentRequest,
    DriverCreateRequest,
    FleetSetupRequest,
    FleetTeamMemberCreateRequest,
    GpsDeviceRegisterRequest,
    GpsPingRequest,
    RouteCreateRequest,
    TripCreateRequest,
    TripStatusUpdateRequest,
)
from app.security.deps import AuthContext, get_current_auth, require_roles
from app.security.passwords import hash_password
from app.services.audit_service import record_audit_log
from app.services.fleet_seed_service import ensure_fleet_for_account

router = APIRouter(prefix="/fleet", tags=["Fleet Management & Bus Intelligence"])

FLEET_MANAGER_ROLES = (
    "platform_super_admin",
    "customer_account_owner",
    "fleet_owner",
    "fleet_admin",
    "organization_admin",
    "bus_manager",
)
ROUTE_MANAGER_ROLES = FLEET_MANAGER_ROLES + ("route_manager", "regional_manager")
FLEET_ADMIN_ROLES = (
    "platform_super_admin",
    "customer_account_owner",
    "fleet_owner",
    "fleet_admin",
    "organization_admin",
)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _get_bus_quota(db: Session, account_id: int, fleet: Fleet) -> int:
    sub = db.query(Subscription).filter(Subscription.account_id == account_id).first()
    if sub and sub.max_buses:
        return max(int(sub.max_buses), int(fleet.max_buses))
    return int(fleet.max_buses or 150)


def _resolve_crew_scope(db: Session, auth: AuthContext) -> tuple[bool, set[int], set[int]]:
    """
    If caller is a Driver or Conductor, restrict visibility to ONLY their assigned buses and trips.
    Returns (is_crew_scoped, allowed_bus_ids, allowed_trip_ids).
    """
    if auth.role not in ("driver", "conductor"):
        return False, set(), set()

    bus_ids: set[int] = set()
    trip_ids: set[int] = set()

    if auth.role == "driver":
        driver = (
            db.query(Driver)
            .filter(Driver.account_id == auth.account_id, Driver.user_id == auth.user.id)
            .first()
        )
        if driver:
            for a in (
                db.query(DriverAssignment)
                .filter(DriverAssignment.driver_id == driver.id, DriverAssignment.is_current.is_(True))
                .all()
            ):
                bus_ids.add(a.bus_id)
                if a.trip_id:
                    trip_ids.add(a.trip_id)
            for ta in db.query(TripAssignment).filter(TripAssignment.driver_id == driver.id).all():
                bus_ids.add(ta.bus_id)
                trip_ids.add(ta.trip_id)

    if auth.role == "conductor":
        conductor = (
            db.query(Conductor)
            .filter(Conductor.account_id == auth.account_id, Conductor.user_id == auth.user.id)
            .first()
        )
        if conductor:
            for a in (
                db.query(ConductorAssignment)
                .filter(ConductorAssignment.conductor_id == conductor.id, ConductorAssignment.is_current.is_(True))
                .all()
            ):
                bus_ids.add(a.bus_id)
                if a.trip_id:
                    trip_ids.add(a.trip_id)
            for ta in db.query(TripAssignment).filter(TripAssignment.conductor_id == conductor.id).all():
                bus_ids.add(ta.bus_id)
                trip_ids.add(ta.trip_id)

    return True, bus_ids, trip_ids


def _gps_health_label(last_signal: datetime | None, conn_status: str | None) -> tuple[str, int | None]:
    sig = _as_utc(last_signal)
    if sig is None:
        return "No GPS Signal", None
    age_min = max(0, int((datetime.now(timezone.utc) - sig).total_seconds() // 60))
    if age_min > 30 or conn_status in ("Offline", "Stale"):
        return "Stale / Offline", age_min
    if age_min > 10:
        return "Delayed", age_min
    return "Live / Recent", age_min


@router.get("/dashboard")
def get_fleet_dashboard(
    bus_number: str | None = Query(default=None),
    route_id: int | None = Query(default=None),
    driver_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    date_str: str | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    fleet = ensure_fleet_for_account(db, auth.account_id)
    max_buses = _get_bus_quota(db, auth.account_id, fleet)
    is_crew_scoped, scoped_bus_ids, scoped_trip_ids = _resolve_crew_scope(db, auth)

    buses_q = db.query(Bus).filter(Bus.account_id == auth.account_id)
    if is_crew_scoped:
        buses_q = buses_q.filter(Bus.id.in_(scoped_bus_ids or {-1}))
    buses = buses_q.order_by(Bus.id.asc()).all()

    routes = {r.id: r for r in db.query(Route).filter(Route.account_id == auth.account_id).all()}
    drivers = {d.id: d for d in db.query(Driver).filter(Driver.account_id == auth.account_id).all()}
    conductors = {c.id: c for c in db.query(Conductor).filter(Conductor.account_id == auth.account_id).all()}
    gps_devices = {g.id: g for g in db.query(GpsDevice).filter(GpsDevice.account_id == auth.account_id).all()}

    curr_driver_map = {
        a.bus_id: a.driver_id
        for a in db.query(DriverAssignment)
        .filter(DriverAssignment.account_id == auth.account_id, DriverAssignment.is_current.is_(True))
        .all()
    }
    curr_cond_map = {
        a.bus_id: a.conductor_id
        for a in db.query(ConductorAssignment)
        .filter(ConductorAssignment.account_id == auth.account_id, ConductorAssignment.is_current.is_(True))
        .all()
    }

    # Latest GPS per bus
    latest_gps: dict[int, GpsLocationEvent] = {}
    for ev in (
        db.query(GpsLocationEvent)
        .filter(GpsLocationEvent.account_id == auth.account_id)
        .order_by(GpsLocationEvent.recorded_at.desc(), GpsLocationEvent.id.desc())
        .all()
    ):
        if ev.bus_id not in latest_gps:
            latest_gps[ev.bus_id] = ev

    # Latest occupancy per bus
    latest_occ: dict[int, BusOccupancyRecord] = {}
    for occ in (
        db.query(BusOccupancyRecord)
        .filter(BusOccupancyRecord.account_id == auth.account_id)
        .order_by(BusOccupancyRecord.recorded_at.desc(), BusOccupancyRecord.id.desc())
        .all()
    ):
        if occ.bus_id not in latest_occ:
            latest_occ[occ.bus_id] = occ

    cam_map = {
        c.bus_id: c for c in db.query(BusCameraDevice).filter(BusCameraDevice.account_id == auth.account_id).all()
    }
    pos_map = {
        p.bus_id: p for p in db.query(BusPosIntegration).filter(BusPosIntegration.account_id == auth.account_id).all()
    }

    # Apply dashboard filters cleanly
    filtered_buses = []
    bus_search = bus_number.lower().strip() if bus_number else None
    for b in buses:
        if bus_search and bus_search not in b.registration_number.lower() and bus_search not in b.bus_code.lower() and bus_search not in b.bus_name.lower():
            continue
        if route_id is not None and b.assigned_route_id != route_id:
            continue
        if driver_id is not None and curr_driver_map.get(b.id) != driver_id:
            continue
        if status_filter and b.tracking_status != status_filter:
            continue
        filtered_buses.append(b)

    filtered_ids = {b.id for b in filtered_buses}

    trips_q = db.query(Trip).filter(Trip.account_id == auth.account_id)
    if is_crew_scoped:
        trips_q = trips_q.filter(Trip.id.in_(scoped_trip_ids or {-1}))
    all_trips = trips_q.order_by(Trip.planned_departure.desc()).all()
    if date_str:
        all_trips = [t for t in all_trips if t.planned_departure.date().isoformat() == date_str]
    filtered_trips = [t for t in all_trips if t.bus_id in filtered_ids]

    rev_rows = []
    if not is_crew_scoped:
        rev_q = db.query(BusRevenueRecord).filter(BusRevenueRecord.account_id == auth.account_id)
        if date_str:
            rev_rows = [
                r
                for r in rev_q.all()
                if r.bus_id in filtered_ids and r.occurred_at.date().isoformat() == date_str
            ]
        else:
            rev_rows = [r for r in rev_q.all() if r.bus_id in filtered_ids]

    running_buses = sum(1 for b in filtered_buses if b.tracking_status == "running")
    stopped_buses = sum(1 for b in filtered_buses if b.tracking_status == "stopped")
    offline_buses = sum(1 for b in filtered_buses if b.tracking_status == "offline")
    active_trips = sum(1 for t in filtered_trips if t.status == "running")

    total_passengers = sum(latest_occ[b.id].total_boardings for b in filtered_buses if b.id in latest_occ)
    current_occupancy = sum(latest_occ[b.id].current_occupancy for b in filtered_buses if b.id in latest_occ)
    total_revenue_inr = sum(float(r.net_amount_inr) for r in rev_rows)

    # Revenue by bus and by route (hidden if crew scoped)
    rev_by_bus_map: dict[int, float] = {}
    rev_by_route_map: dict[int, float] = {}
    for r in rev_rows:
        rev_by_bus_map[r.bus_id] = rev_by_bus_map.get(r.bus_id, 0.0) + float(r.net_amount_inr)
        if r.route_id:
            rev_by_route_map[r.route_id] = rev_by_route_map.get(r.route_id, 0.0) + float(r.net_amount_inr)

    bus_items = []
    gps_live_count = 0
    gps_stale_or_missing = 0
    for b in filtered_buses:
        g_dev = gps_devices.get(b.gps_device_id) if b.gps_device_id else None
        g_ev = latest_gps.get(b.id)
        health_label, age_min = _gps_health_label(
            g_ev.recorded_at if g_ev else (g_dev.last_signal_at if g_dev else None),
            g_dev.connection_status if g_dev else None,
        )
        if health_label == "Live / Recent":
            gps_live_count += 1
        else:
            gps_stale_or_missing += 1

        drv = drivers.get(curr_driver_map.get(b.id, -1))
        cnd = conductors.get(curr_cond_map.get(b.id, -1))
        rt = routes.get(b.assigned_route_id or -1)
        occ = latest_occ.get(b.id)
        cam = cam_map.get(b.id)
        pos = pos_map.get(b.id)

        bus_items.append(
            {
                "id": b.id,
                "bus_code": b.bus_code,
                "registration_number": b.registration_number,
                "bus_name": b.bus_name,
                "bus_type": b.bus_type,
                "seating_capacity": b.seating_capacity,
                "operational_status": b.operational_status,
                "tracking_status": b.tracking_status,
                "assigned_route_id": b.assigned_route_id,
                "route_number": rt.route_number if rt else None,
                "route_label": f"{rt.route_number}: {rt.origin} → {rt.destination}" if rt else "Unassigned",
                "driver_name": drv.full_name if drv else "Unassigned",
                "driver_id": drv.id if drv else None,
                "conductor_name": cnd.full_name if cnd else "Unassigned",
                "conductor_id": cnd.id if cnd else None,
                "gps_device_code": b.gps_device_code,
                "gps_health": health_label,
                "gps_signal_age_min": age_min,
                "latitude": g_ev.latitude if g_ev else None,
                "longitude": g_ev.longitude if g_ev else None,
                "speed_kmph": g_ev.speed_kmph if g_ev else None,
                "gps_source_type": g_ev.source_type if g_ev else None,
                "last_gps_at": g_ev.recorded_at if g_ev else None,
                "camera_device_code": b.camera_device_code,
                "camera_status": cam.connection_status if cam else "Not Connected",
                "pos_terminal_code": b.pos_terminal_code,
                "pos_status": pos.connection_status if pos else "Not Connected",
                "current_occupancy": occ.current_occupancy if occ else 0,
                "total_boardings": occ.total_boardings if occ else 0,
                "driver_conductor_count": occ.driver_conductor_count if occ else 0,
                "revenue_inr": round(rev_by_bus_map.get(b.id, 0.0), 2) if not is_crew_scoped else None,
                "is_demo": b.is_demo,
            }
        )

    return {
        "fleet": {
            "id": fleet.id,
            "name": fleet.name,
            "code": fleet.code,
            "max_buses": max_buses,
            "registered_buses_total": len(buses),
            "remaining_bus_slots": max(0, max_buses - len(buses)),
        },
        "role_scoped": is_crew_scoped,
        "viewer_role": auth.role,
        "has_demo_data": any(b.is_demo for b in filtered_buses),
        "kpis": {
            "total_buses": len(filtered_buses),
            "running_buses": running_buses,
            "stopped_buses": stopped_buses,
            "offline_buses": offline_buses,
            "active_trips": active_trips,
            "total_passengers": total_passengers,
            "current_fleet_occupancy": current_occupancy,
            "total_ticket_revenue_inr": round(total_revenue_inr, 2) if not is_crew_scoped else None,
            "gps_live_count": gps_live_count,
            "gps_stale_or_missing_count": gps_stale_or_missing,
        },
        "revenue_by_bus": (
            [
                {
                    "bus_id": b.id,
                    "bus_label": b.registration_number,
                    "revenue_inr": round(rev_by_bus_map.get(b.id, 0.0), 2),
                }
                for b in filtered_buses[:12]
            ]
            if not is_crew_scoped
            else []
        ),
        "revenue_by_route": (
            [
                {
                    "route_id": rid,
                    "route_label": routes[rid].route_number if rid in routes else f"Route #{rid}",
                    "revenue_inr": round(val, 2),
                }
                for rid, val in rev_by_route_map.items()
            ]
            if not is_crew_scoped
            else []
        ),
        "buses": bus_items,
        "routes": [
            {
                "id": r.id,
                "route_number": r.route_number,
                "origin": r.origin,
                "destination": r.destination,
                "stops_count": len(r.stops),
            }
            for r in routes.values()
        ],
        "drivers": (
            [{"id": d.id, "employee_id": d.employee_id, "full_name": d.full_name} for d in drivers.values()]
            if not is_crew_scoped
            else []
        ),
    }


@router.post("/setup", status_code=status.HTTP_201_CREATED)
def create_fleet(
    payload: FleetSetupRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    org_id = payload.organization_id
    if org_id is None:
        org = db.query(Organization).filter(Organization.account_id == auth.account_id).first()
        if not org:
            org = Organization(
                account_id=auth.account_id,
                name=payload.name.strip(),
                industry="Public Transit & Bus Fleet",
            )
            db.add(org)
            db.flush()
        org_id = org.id

    sub = db.query(Subscription).filter(Subscription.account_id == auth.account_id).first()
    code = (payload.code or f"FLT-{uuid.uuid4().hex[:5]}").upper()
    fleet = Fleet(
        account_id=auth.account_id,
        organization_id=org_id,
        name=payload.name.strip(),
        code=code,
        max_buses=sub.max_buses if sub and sub.max_buses else 150,
        is_demo=False,
    )
    db.add(fleet)
    db.flush()
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.create",
        resource_type="fleet",
        resource_id=fleet.code,
    )
    db.commit()
    db.refresh(fleet)
    return {"id": fleet.id, "name": fleet.name, "code": fleet.code, "max_buses": fleet.max_buses}


@router.get("/buses")
def list_buses(
    search: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    fleet = ensure_fleet_for_account(db, auth.account_id)
    is_crew_scoped, scoped_bus_ids, _ = _resolve_crew_scope(db, auth)

    q = db.query(Bus).filter(Bus.account_id == auth.account_id)
    if is_crew_scoped:
        q = q.filter(Bus.id.in_(scoped_bus_ids or {-1}))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Bus.registration_number.ilike(term))
            | (Bus.bus_code.ilike(term))
            | (Bus.bus_name.ilike(term))
        )

    total = q.count()
    items = q.order_by(Bus.id.desc()).offset(offset).limit(limit).all()
    routes = {r.id: r.route_number for r in db.query(Route).filter(Route.account_id == auth.account_id).all()}
    return {
        "total": total,
        "max_buses": _get_bus_quota(db, auth.account_id, fleet),
        "items": [
            {
                "id": b.id,
                "bus_code": b.bus_code,
                "registration_number": b.registration_number,
                "bus_name": b.bus_name,
                "bus_type": b.bus_type,
                "seating_capacity": b.seating_capacity,
                "assigned_route_id": b.assigned_route_id,
                "route_number": routes.get(b.assigned_route_id) if b.assigned_route_id else None,
                "gps_device_code": b.gps_device_code,
                "camera_device_code": b.camera_device_code,
                "pos_terminal_code": b.pos_terminal_code,
                "operational_status": b.operational_status,
                "tracking_status": b.tracking_status,
                "is_demo": b.is_demo,
                "created_at": b.created_at,
            }
            for b in items
        ],
    }


@router.post("/buses", status_code=status.HTTP_201_CREATED)
def register_bus(
    payload: BusCreateRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    fleet = ensure_fleet_for_account(db, auth.account_id)
    max_buses = _get_bus_quota(db, auth.account_id, fleet)
    current_count = (
        db.query(func.count(Bus.id))
        .filter(Bus.account_id == auth.account_id, Bus.operational_status != "deactivated")
        .scalar()
        or 0
    )
    if current_count >= max_buses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Fleet limit reached ({current_count}/{max_buses} buses). Upgrade bus quota in Super Admin.",
        )

    reg = payload.registration_number.strip().upper()
    if (
        db.query(Bus)
        .filter(Bus.account_id == auth.account_id, Bus.registration_number == reg)
        .first()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Bus with registration '{reg}' already exists in this account.",
        )

    gps_dev_id = None
    gps_code = payload.gps_device_code
    if gps_code:
        gps_dev = (
            db.query(GpsDevice)
            .filter(GpsDevice.account_id == auth.account_id, GpsDevice.device_code == gps_code)
            .first()
        )
        if not gps_dev:
            gps_dev = GpsDevice(
                account_id=auth.account_id,
                device_code=gps_code,
                provider="Hardware GPS Tracker",
                imei_or_serial=f"SER-{uuid.uuid4().hex[:8].upper()}",
                connection_status="Pending",
                is_demo=False,
            )
            db.add(gps_dev)
            db.flush()
        gps_dev_id = gps_dev.id

    bus_code = f"BUS-{auth.account_id}-{uuid.uuid4().hex[:6].upper()}"
    bus = Bus(
        account_id=auth.account_id,
        organization_id=fleet.organization_id,
        fleet_id=payload.fleet_id or fleet.id,
        bus_code=bus_code,
        registration_number=reg,
        bus_name=payload.bus_name.strip(),
        bus_type=payload.bus_type.strip(),
        seating_capacity=payload.seating_capacity,
        assigned_route_id=payload.assigned_route_id,
        gps_device_id=gps_dev_id,
        gps_device_code=gps_code,
        camera_device_code=payload.camera_device_code,
        pos_terminal_code=payload.pos_terminal_code,
        operational_status=payload.operational_status,
        tracking_status="offline",
        is_demo=False,
    )
    db.add(bus)
    db.flush()

    if payload.camera_device_code:
        db.add(
            BusCameraDevice(
                account_id=auth.account_id,
                bus_id=bus.id,
                camera_code=payload.camera_device_code,
                connection_status="Pending",
                is_demo=False,
            )
        )
    if payload.pos_terminal_code:
        db.add(
            BusPosIntegration(
                account_id=auth.account_id,
                bus_id=bus.id,
                terminal_code=payload.pos_terminal_code,
                provider_name="Pending Bus ETM / POS",
                connection_status="Pending",
                is_demo=False,
            )
        )

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.bus_registered",
        resource_type="bus",
        resource_id=bus.bus_code,
        details={"registration_number": reg},
    )
    db.commit()
    db.refresh(bus)
    return {
        "id": bus.id,
        "bus_code": bus.bus_code,
        "registration_number": bus.registration_number,
        "bus_name": bus.bus_name,
        "operational_status": bus.operational_status,
    }


@router.post("/buses/bulk", status_code=status.HTTP_201_CREATED)
def bulk_register_buses(
    payload: BulkBusRegisterRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    fleet = ensure_fleet_for_account(db, auth.account_id)
    max_buses = _get_bus_quota(db, auth.account_id, fleet)
    current_count = (
        db.query(func.count(Bus.id))
        .filter(Bus.account_id == auth.account_id, Bus.operational_status != "deactivated")
        .scalar()
        or 0
    )
    if current_count + payload.count > max_buses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Cannot register {payload.count} buses: exceeds account limit ({current_count}/{max_buses}).",
        )

    existing_regs = {
        r[0]
        for r in db.query(Bus.registration_number)
        .filter(Bus.account_id == auth.account_id)
        .all()
    }
    created: list[dict] = []
    num = payload.start_number
    while len(created) < payload.count:
        reg = f"{payload.registration_prefix.strip().upper()}{num}"
        num += 1
        if reg in existing_regs:
            continue
        existing_regs.add(reg)
        bus = Bus(
            account_id=auth.account_id,
            organization_id=fleet.organization_id,
            fleet_id=payload.fleet_id or fleet.id,
            bus_code=f"BUS-{auth.account_id}-{uuid.uuid4().hex[:6].upper()}",
            registration_number=reg,
            bus_name=f"{payload.bus_name_prefix} #{len(created) + 1}",
            bus_type=payload.bus_type,
            seating_capacity=payload.seating_capacity,
            assigned_route_id=payload.assigned_route_id,
            operational_status="active",
            tracking_status="offline",
            is_demo=False,
        )
        db.add(bus)
        created.append({"registration_number": reg, "bus_code": bus.bus_code})

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.buses_bulk_registered",
        resource_type="fleet",
        resource_id=fleet.code,
        details={"count": len(created)},
    )
    db.commit()
    return {"created_count": len(created), "total_buses_now": current_count + len(created), "max_buses": max_buses}


@router.patch("/buses/{bus_id}")
def update_bus(
    bus_id: int,
    payload: BusUpdateRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    for field in (
        "bus_name",
        "bus_type",
        "seating_capacity",
        "assigned_route_id",
        "gps_device_code",
        "camera_device_code",
        "pos_terminal_code",
        "operational_status",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(bus, field, val)

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.bus_updated",
        resource_type="bus",
        resource_id=bus.bus_code,
        details={"operational_status": bus.operational_status},
    )
    db.commit()
    return {"id": bus.id, "bus_code": bus.bus_code, "operational_status": bus.operational_status}


@router.delete("/buses/{bus_id}")
def remove_bus(
    bus_id: int,
    auth: AuthContext = Depends(require_roles(*FLEET_ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")
    code = bus.bus_code
    db.delete(bus)
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.bus_removed",
        resource_type="bus",
        resource_id=code,
    )
    db.commit()
    return {"deleted": True, "bus_code": code}


@router.get("/drivers")
def list_drivers_and_conductors(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ensure_fleet_for_account(db, auth.account_id)
    buses = {b.id: b.registration_number for b in db.query(Bus).filter(Bus.account_id == auth.account_id).all()}
    drivers = db.query(Driver).filter(Driver.account_id == auth.account_id).order_by(Driver.id.desc()).all()
    conductors = db.query(Conductor).filter(Conductor.account_id == auth.account_id).order_by(Conductor.id.desc()).all()

    drv_history = (
        db.query(DriverAssignment)
        .filter(DriverAssignment.account_id == auth.account_id)
        .order_by(DriverAssignment.assigned_at.desc())
        .limit(50)
        .all()
    )
    cnd_history = (
        db.query(ConductorAssignment)
        .filter(ConductorAssignment.account_id == auth.account_id)
        .order_by(ConductorAssignment.assigned_at.desc())
        .limit(50)
        .all()
    )
    drv_name = {d.id: d.full_name for d in drivers}
    cnd_name = {c.id: c.full_name for c in conductors}

    return {
        "drivers": [
            {
                "id": d.id,
                "employee_id": d.employee_id,
                "full_name": d.full_name,
                "contact_number": d.contact_number,
                "license_number": d.license_number,
                "license_expiry": d.license_expiry,
                "status": d.status,
                "is_demo": d.is_demo,
            }
            for d in drivers
        ],
        "conductors": [
            {
                "id": c.id,
                "employee_id": c.employee_id,
                "full_name": c.full_name,
                "contact_number": c.contact_number,
                "badge_number": c.badge_number,
                "status": c.status,
                "is_demo": c.is_demo,
            }
            for c in conductors
        ],
        "assignment_history": [
            {
                "id": f"DRV-{a.id}",
                "role": "Driver",
                "person_name": drv_name.get(a.driver_id, f"Driver #{a.driver_id}"),
                "bus_registration": buses.get(a.bus_id, f"Bus #{a.bus_id}"),
                "trip_id": a.trip_id,
                "assigned_at": a.assigned_at,
                "unassigned_at": a.unassigned_at,
                "is_current": a.is_current,
                "notes": a.notes,
            }
            for a in drv_history
        ]
        + [
            {
                "id": f"CND-{a.id}",
                "role": "Conductor",
                "person_name": cnd_name.get(a.conductor_id, f"Conductor #{a.conductor_id}"),
                "bus_registration": buses.get(a.bus_id, f"Bus #{a.bus_id}"),
                "trip_id": a.trip_id,
                "assigned_at": a.assigned_at,
                "unassigned_at": a.unassigned_at,
                "is_current": a.is_current,
                "notes": a.notes,
            }
            for a in cnd_history
        ],
    }


@router.post("/drivers", status_code=status.HTTP_201_CREATED)
def register_driver(
    payload: DriverCreateRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    if (
        db.query(Driver)
        .filter(Driver.account_id == auth.account_id, Driver.employee_id == payload.employee_id.strip())
        .first()
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Driver employee ID already exists.")

    drv = Driver(
        account_id=auth.account_id,
        employee_id=payload.employee_id.strip(),
        full_name=payload.full_name.strip(),
        contact_number=payload.contact_number.strip(),
        license_number=payload.license_number.strip(),
        license_expiry=payload.license_expiry,
        status="active",
        is_demo=False,
    )
    db.add(drv)
    db.flush()
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.driver_registered",
        resource_type="driver",
        resource_id=drv.employee_id,
    )
    db.commit()
    db.refresh(drv)
    return {"id": drv.id, "employee_id": drv.employee_id, "full_name": drv.full_name}


@router.post("/conductors", status_code=status.HTTP_201_CREATED)
def register_conductor(
    payload: ConductorCreateRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    if (
        db.query(Conductor)
        .filter(Conductor.account_id == auth.account_id, Conductor.employee_id == payload.employee_id.strip())
        .first()
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Conductor employee ID already exists.")

    cnd = Conductor(
        account_id=auth.account_id,
        employee_id=payload.employee_id.strip(),
        full_name=payload.full_name.strip(),
        contact_number=payload.contact_number.strip(),
        badge_number=payload.badge_number,
        status="active",
        is_demo=False,
    )
    db.add(cnd)
    db.flush()
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.conductor_registered",
        resource_type="conductor",
        resource_id=cnd.employee_id,
    )
    db.commit()
    db.refresh(cnd)
    return {"id": cnd.id, "employee_id": cnd.employee_id, "full_name": cnd.full_name}


@router.post("/assignments", status_code=status.HTTP_201_CREATED)
def assign_crew_to_bus_or_trip(
    payload: CrewAssignmentRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    now = datetime.now(timezone.utc)
    if payload.driver_id is not None:
        drv = db.query(Driver).filter(Driver.id == payload.driver_id, Driver.account_id == auth.account_id).first()
        if not drv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Driver not found.")
        for prev in (
            db.query(DriverAssignment)
            .filter(
                DriverAssignment.account_id == auth.account_id,
                DriverAssignment.bus_id == bus.id,
                DriverAssignment.is_current.is_(True),
            )
            .all()
        ):
            prev.is_current = False
            prev.unassigned_at = now
        db.add(
            DriverAssignment(
                account_id=auth.account_id,
                bus_id=bus.id,
                driver_id=drv.id,
                trip_id=payload.trip_id,
                assigned_at=now,
                is_current=True,
                notes=payload.notes or "Shift roster update",
            )
        )

    if payload.conductor_id is not None:
        cnd = db.query(Conductor).filter(Conductor.id == payload.conductor_id, Conductor.account_id == auth.account_id).first()
        if not cnd:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conductor not found.")
        for prev in (
            db.query(ConductorAssignment)
            .filter(
                ConductorAssignment.account_id == auth.account_id,
                ConductorAssignment.bus_id == bus.id,
                ConductorAssignment.is_current.is_(True),
            )
            .all()
        ):
            prev.is_current = False
            prev.unassigned_at = now
        db.add(
            ConductorAssignment(
                account_id=auth.account_id,
                bus_id=bus.id,
                conductor_id=cnd.id,
                trip_id=payload.trip_id,
                assigned_at=now,
                is_current=True,
                notes=payload.notes or "Shift roster update",
            )
        )

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.crew_assigned",
        resource_type="bus",
        resource_id=bus.bus_code,
        details={"driver_id": payload.driver_id, "conductor_id": payload.conductor_id, "trip_id": payload.trip_id},
    )
    db.commit()
    return {"assigned": True, "bus_id": bus.id}


@router.get("/gps/live")
def get_live_gps_overview(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ensure_fleet_for_account(db, auth.account_id)
    is_crew_scoped, scoped_bus_ids, _ = _resolve_crew_scope(db, auth)

    buses_q = db.query(Bus).filter(Bus.account_id == auth.account_id)
    if is_crew_scoped:
        buses_q = buses_q.filter(Bus.id.in_(scoped_bus_ids or {-1}))
    buses = buses_q.all()

    gps_devs = {g.id: g for g in db.query(GpsDevice).filter(GpsDevice.account_id == auth.account_id).all()}
    routes = {r.id: r for r in db.query(Route).filter(Route.account_id == auth.account_id).all()}
    latest_events: dict[int, GpsLocationEvent] = {}
    for ev in (
        db.query(GpsLocationEvent)
        .filter(GpsLocationEvent.account_id == auth.account_id)
        .order_by(GpsLocationEvent.recorded_at.desc(), GpsLocationEvent.id.desc())
        .all()
    ):
        if ev.bus_id not in latest_events:
            latest_events[ev.bus_id] = ev

    positions = []
    for b in buses:
        ev = latest_events.get(b.id)
        g_dev = gps_devs.get(b.gps_device_id) if b.gps_device_id else None
        health, age_min = _gps_health_label(
            ev.recorded_at if ev else (g_dev.last_signal_at if g_dev else None),
            g_dev.connection_status if g_dev else None,
        )
        rt = routes.get(b.assigned_route_id or -1)
        positions.append(
            {
                "bus_id": b.id,
                "bus_code": b.bus_code,
                "registration_number": b.registration_number,
                "bus_name": b.bus_name,
                "route_number": rt.route_number if rt else None,
                "tracking_status": "offline" if health in ("No GPS Signal", "Stale / Offline") else b.tracking_status,
                "gps_device_code": b.gps_device_code,
                "gps_provider": g_dev.provider if g_dev else "Not Linked",
                "gps_health": health,
                "signal_age_minutes": age_min,
                "latitude": ev.latitude if ev else None,
                "longitude": ev.longitude if ev else None,
                "speed_kmph": ev.speed_kmph if ev else None,
                "source_type": ev.source_type if ev else None,
                "is_demo": bool(ev.is_demo) if ev else b.is_demo,
                "recorded_at": ev.recorded_at if ev else None,
            }
        )

    route_paths = [
        {
            "id": r.id,
            "route_number": r.route_number,
            "origin": r.origin,
            "destination": r.destination,
            "stops": [
                {
                    "stop_order": s.stop_order,
                    "stop_name": s.stop_name,
                    "latitude": s.latitude,
                    "longitude": s.longitude,
                    "eta_offset_min": s.eta_offset_min,
                }
                for s in r.stops
            ],
        }
        for r in routes.values()
    ]
    return {"buses": positions, "routes": route_paths}


@router.get("/gps/history/{bus_id}")
def get_bus_gps_history(
    bus_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")
    events = (
        db.query(GpsLocationEvent)
        .filter(GpsLocationEvent.bus_id == bus_id, GpsLocationEvent.account_id == auth.account_id)
        .order_by(GpsLocationEvent.recorded_at.desc())
        .limit(50)
        .all()
    )
    return {
        "bus_code": bus.bus_code,
        "registration_number": bus.registration_number,
        "events": [
            {
                "id": e.id,
                "latitude": e.latitude,
                "longitude": e.longitude,
                "speed_kmph": e.speed_kmph,
                "movement_status": e.movement_status,
                "source_type": e.source_type,
                "is_demo": e.is_demo,
                "recorded_at": e.recorded_at,
            }
            for e in events
        ],
    }


@router.post("/gps/devices", status_code=status.HTTP_201_CREATED)
def register_gps_device(
    payload: GpsDeviceRegisterRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    code = f"GPS-{auth.account_id}-{uuid.uuid4().hex[:6].upper()}"
    dev = GpsDevice(
        account_id=auth.account_id,
        device_code=code,
        provider=payload.provider,
        imei_or_serial=payload.imei_or_serial.strip(),
        connection_status="Pending",
        is_demo=False,
    )
    db.add(dev)
    db.flush()
    if payload.bus_id:
        bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
        if bus:
            bus.gps_device_id = dev.id
            bus.gps_device_code = dev.device_code
    db.commit()
    return {"id": dev.id, "device_code": dev.device_code, "connection_status": dev.connection_status}


@router.post("/gps/ping", status_code=status.HTTP_201_CREATED)
def ingest_gps_ping(
    payload: GpsPingRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    now = datetime.now(timezone.utc)
    if bus.gps_device_id:
        g_dev = db.query(GpsDevice).filter(GpsDevice.id == bus.gps_device_id).first()
        if g_dev:
            g_dev.connection_status = "Offline" if payload.movement_status == "offline" else "Online"
            g_dev.last_signal_at = now

    bus.tracking_status = payload.movement_status
    ev = GpsLocationEvent(
        account_id=auth.account_id,
        bus_id=bus.id,
        gps_device_id=bus.gps_device_id,
        trip_id=payload.trip_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        speed_kmph=payload.speed_kmph,
        heading_deg=payload.heading_deg,
        movement_status=payload.movement_status,
        source_type=payload.source_type,
        is_demo=(payload.source_type == "simulated_demo"),
        recorded_at=now,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {"id": ev.id, "bus_id": bus.id, "movement_status": ev.movement_status, "recorded_at": ev.recorded_at}


@router.get("/routes")
def list_routes_and_trips(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ensure_fleet_for_account(db, auth.account_id)
    is_crew_scoped, _, scoped_trip_ids = _resolve_crew_scope(db, auth)

    routes = db.query(Route).filter(Route.account_id == auth.account_id).order_by(Route.id.asc()).all()
    buses = {b.id: b.registration_number for b in db.query(Bus).filter(Bus.account_id == auth.account_id).all()}
    drivers = {d.id: d.full_name for d in db.query(Driver).filter(Driver.account_id == auth.account_id).all()}
    conductors = {c.id: c.full_name for c in db.query(Conductor).filter(Conductor.account_id == auth.account_id).all()}
    trip_assign = {
        ta.trip_id: ta
        for ta in db.query(TripAssignment).filter(TripAssignment.account_id == auth.account_id).all()
    }

    trips_q = db.query(Trip).filter(Trip.account_id == auth.account_id)
    if is_crew_scoped:
        trips_q = trips_q.filter(Trip.id.in_(scoped_trip_ids or {-1}))
    trips = trips_q.order_by(Trip.planned_departure.desc()).limit(100).all()
    route_nums = {r.id: r.route_number for r in routes}

    return {
        "routes": [
            {
                "id": r.id,
                "route_number": r.route_number,
                "origin": r.origin,
                "destination": r.destination,
                "planned_duration_min": r.planned_duration_min,
                "distance_km": r.distance_km,
                "status": r.status,
                "is_demo": r.is_demo,
                "stops": [
                    {
                        "id": s.id,
                        "stop_order": s.stop_order,
                        "stop_name": s.stop_name,
                        "latitude": s.latitude,
                        "longitude": s.longitude,
                        "eta_offset_min": s.eta_offset_min,
                    }
                    for s in r.stops
                ],
            }
            for r in routes
        ],
        "trips": [
            {
                "id": t.id,
                "trip_code": t.trip_code,
                "route_id": t.route_id,
                "route_number": route_nums.get(t.route_id),
                "bus_id": t.bus_id,
                "bus_registration": buses.get(t.bus_id),
                "driver_name": drivers.get(trip_assign[t.id].driver_id) if t.id in trip_assign and trip_assign[t.id].driver_id else "Unassigned",
                "conductor_name": conductors.get(trip_assign[t.id].conductor_id) if t.id in trip_assign and trip_assign[t.id].conductor_id else "Unassigned",
                "planned_departure": t.planned_departure,
                "planned_arrival": t.planned_arrival,
                "actual_departure": t.actual_departure,
                "actual_arrival": t.actual_arrival,
                "status": t.status,
                "is_demo": t.is_demo,
            }
            for t in trips
        ],
    }


@router.post("/routes", status_code=status.HTTP_201_CREATED)
def create_route(
    payload: RouteCreateRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    fleet = ensure_fleet_for_account(db, auth.account_id)
    if (
        db.query(Route)
        .filter(Route.account_id == auth.account_id, Route.route_number == payload.route_number.strip())
        .first()
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Route number already exists.")

    route = Route(
        account_id=auth.account_id,
        fleet_id=payload.fleet_id or fleet.id,
        route_number=payload.route_number.strip(),
        origin=payload.origin.strip(),
        destination=payload.destination.strip(),
        planned_duration_min=payload.planned_duration_min,
        distance_km=payload.distance_km,
        status="active",
        is_demo=False,
    )
    db.add(route)
    db.flush()

    for s in payload.stops:
        db.add(
            RouteStop(
                route_id=route.id,
                stop_order=s.stop_order,
                stop_name=s.stop_name.strip(),
                latitude=s.latitude,
                longitude=s.longitude,
                eta_offset_min=s.eta_offset_min,
            )
        )

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.route_created",
        resource_type="route",
        resource_id=route.route_number,
    )
    db.commit()
    db.refresh(route)
    return {"id": route.id, "route_number": route.route_number}


@router.post("/trips", status_code=status.HTTP_201_CREATED)
def create_trip(
    payload: TripCreateRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    fleet = ensure_fleet_for_account(db, auth.account_id)
    route = db.query(Route).filter(Route.id == payload.route_id, Route.account_id == auth.account_id).first()
    bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
    if not route or not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route or Bus not found.")

    trip = Trip(
        account_id=auth.account_id,
        fleet_id=fleet.id,
        route_id=route.id,
        bus_id=bus.id,
        trip_code=f"TRP-{route.route_number}-{uuid.uuid4().hex[:4].upper()}",
        planned_departure=payload.planned_departure,
        planned_arrival=payload.planned_arrival,
        status="scheduled",
        is_demo=False,
    )
    db.add(trip)
    db.flush()

    db.add(
        TripAssignment(
            account_id=auth.account_id,
            trip_id=trip.id,
            bus_id=bus.id,
            driver_id=payload.driver_id,
            conductor_id=payload.conductor_id,
        )
    )
    if payload.driver_id:
        db.add(
            DriverAssignment(
                account_id=auth.account_id,
                bus_id=bus.id,
                driver_id=payload.driver_id,
                trip_id=trip.id,
                is_current=True,
                notes=f"Scheduled for trip {trip.trip_code}",
            )
        )
    if payload.conductor_id:
        db.add(
            ConductorAssignment(
                account_id=auth.account_id,
                bus_id=bus.id,
                conductor_id=payload.conductor_id,
                trip_id=trip.id,
                is_current=True,
                notes=f"Scheduled for trip {trip.trip_code}",
            )
        )

    db.commit()
    db.refresh(trip)
    return {"id": trip.id, "trip_code": trip.trip_code, "status": trip.status}


@router.patch("/trips/{trip_id}")
def update_trip_status(
    trip_id: int,
    payload: TripStatusUpdateRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    trip = db.query(Trip).filter(Trip.id == trip_id, Trip.account_id == auth.account_id).first()
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    now = datetime.now(timezone.utc)
    trip.status = payload.status
    if payload.status == "running" and not trip.actual_departure:
        trip.actual_departure = now
    if payload.status == "completed":
        trip.actual_arrival = now
    db.commit()
    return {"id": trip.id, "trip_code": trip.trip_code, "status": trip.status}


@router.get("/intelligence")
def get_bus_ai_intelligence(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ensure_fleet_for_account(db, auth.account_id)
    is_crew_scoped, scoped_bus_ids, _ = _resolve_crew_scope(db, auth)

    buses_q = db.query(Bus).filter(Bus.account_id == auth.account_id)
    if is_crew_scoped:
        buses_q = buses_q.filter(Bus.id.in_(scoped_bus_ids or {-1}))
    buses = {b.id: b for b in buses_q.all()}

    cameras = db.query(BusCameraDevice).filter(BusCameraDevice.account_id == auth.account_id).all()
    cam_by_bus = {c.bus_id: c for c in cameras if c.bus_id in buses}

    occ_latest: dict[int, BusOccupancyRecord] = {}
    for o in (
        db.query(BusOccupancyRecord)
        .filter(BusOccupancyRecord.account_id == auth.account_id)
        .order_by(BusOccupancyRecord.recorded_at.desc(), BusOccupancyRecord.id.desc())
        .all()
    ):
        if o.bus_id in buses and o.bus_id not in occ_latest:
            occ_latest[o.bus_id] = o

    events = [
        e
        for e in db.query(PassengerEvent)
        .filter(PassengerEvent.account_id == auth.account_id)
        .order_by(PassengerEvent.recorded_at.desc())
        .limit(40)
        .all()
        if e.bus_id in buses
    ]

    bus_metrics = []
    for bid, b in buses.items():
        o = occ_latest.get(bid)
        cam = cam_by_bus.get(bid)
        bus_metrics.append(
            {
                "bus_id": bid,
                "bus_code": b.bus_code,
                "registration_number": b.registration_number,
                "bus_name": b.bus_name,
                "seating_capacity": b.seating_capacity,
                "camera_code": cam.camera_code if cam else b.camera_device_code,
                "camera_status": cam.connection_status if cam else "Not Connected",
                "total_boardings": o.total_boardings if o else 0,
                "total_alightings": o.total_alightings if o else 0,
                "current_occupancy": o.current_occupancy if o else 0,
                "driver_conductor_count": o.driver_conductor_count if o else 0,
                "unique_passengers_estimate": o.unique_passengers_estimate if o else 0,
                "is_demo": b.is_demo,
            }
        )

    return {
        "summary": {
            "total_passenger_boardings": sum(m["total_boardings"] for m in bus_metrics),
            "total_passenger_alightings": sum(m["total_alightings"] for m in bus_metrics),
            "current_passenger_occupancy": sum(m["current_occupancy"] for m in bus_metrics),
            "classified_crew_excluded": sum(m["driver_conductor_count"] for m in bus_metrics),
            "unique_passengers_estimate": sum(m["unique_passengers_estimate"] for m in bus_metrics),
        },
        "buses": bus_metrics,
        "recent_events": [
            {
                "id": e.id,
                "bus_registration": buses[e.bus_id].registration_number,
                "person_role": e.person_role,
                "event_type": e.event_type,
                "person_ref_code": e.person_ref_code,
                "passenger_count_delta": e.passenger_count_delta,
                "staff_excluded": e.staff_excluded,
                "is_demo": e.is_demo,
                "recorded_at": e.recorded_at,
            }
            for e in events
        ],
    }


@router.post("/intelligence/events", status_code=status.HTTP_201_CREATED)
def record_bus_passenger_or_crew_event(
    payload: BusPassengerEventRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    # Strictly separate passenger counts from driver and conductor detections
    is_crew = payload.person_role in ("driver", "conductor")
    delta = 0 if is_crew else payload.count

    ev = PassengerEvent(
        account_id=auth.account_id,
        bus_id=bus.id,
        trip_id=payload.trip_id,
        person_role=payload.person_role,
        event_type=payload.event_type,
        person_ref_code=payload.person_ref_code or f"{'CREW' if is_crew else 'PAX'}-{uuid.uuid4().hex[:5].upper()}",
        passenger_count_delta=delta,
        staff_excluded=is_crew,
        is_demo=payload.is_demo,
    )
    db.add(ev)

    latest = (
        db.query(BusOccupancyRecord)
        .filter(BusOccupancyRecord.bus_id == bus.id, BusOccupancyRecord.account_id == auth.account_id)
        .order_by(BusOccupancyRecord.recorded_at.desc(), BusOccupancyRecord.id.desc())
        .first()
    )
    boards = latest.total_boardings if latest else 0
    alights = latest.total_alightings if latest else 0
    occ = latest.current_occupancy if latest else 0
    crew_cnt = latest.driver_conductor_count if latest else 0
    uniq = latest.unique_passengers_estimate if latest else 0

    if is_crew:
        crew_cnt = max(crew_cnt, 1 if payload.person_role == "driver" else 2)
    elif payload.event_type == "board":
        boards += payload.count
        occ += payload.count
        uniq += payload.count
    elif payload.event_type == "alight":
        alights += payload.count
        occ = max(0, occ - payload.count)

    new_occ = BusOccupancyRecord(
        account_id=auth.account_id,
        bus_id=bus.id,
        trip_id=payload.trip_id,
        total_boardings=boards,
        total_alightings=alights,
        current_occupancy=occ,
        driver_conductor_count=crew_cnt,
        unique_passengers_estimate=uniq,
        is_demo=payload.is_demo,
    )
    db.add(new_occ)
    db.commit()
    return {
        "event_id": ev.id,
        "staff_excluded": is_crew,
        "current_occupancy": occ,
        "driver_conductor_count": crew_cnt,
    }


@router.get("/ticketing")
def get_bus_ticketing_and_revenue(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role in ("driver", "conductor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fleet financial revenue ledger is restricted to management roles.",
        )
    ensure_fleet_for_account(db, auth.account_id)
    buses = {b.id: b for b in db.query(Bus).filter(Bus.account_id == auth.account_id).all()}
    routes = {r.id: r.route_number for r in db.query(Route).filter(Route.account_id == auth.account_id).all()}
    integrations = db.query(BusPosIntegration).filter(BusPosIntegration.account_id == auth.account_id).all()
    records = (
        db.query(BusRevenueRecord)
        .filter(BusRevenueRecord.account_id == auth.account_id)
        .order_by(BusRevenueRecord.occurred_at.desc())
        .limit(100)
        .all()
    )

    total_gross = sum(float(r.gross_amount_inr) for r in records)
    total_refunds = sum(float(r.refund_amount_inr) for r in records)
    total_net = sum(float(r.net_amount_inr) for r in records)
    total_tickets = sum(int(r.ticket_count) for r in records)

    return {
        "summary": {
            "total_gross_inr": round(total_gross, 2),
            "total_refunds_inr": round(total_refunds, 2),
            "total_net_revenue_inr": round(total_net, 2),
            "total_tickets_issued": total_tickets,
        },
        "integrations": [
            {
                "id": i.id,
                "bus_id": i.bus_id,
                "bus_registration": buses[i.bus_id].registration_number if i.bus_id in buses else f"Bus #{i.bus_id}",
                "terminal_code": i.terminal_code,
                "provider_name": i.provider_name,
                "sync_mode": i.sync_mode,
                "connection_status": i.connection_status,
                "last_synced_at": i.last_synced_at,
                "is_demo": i.is_demo,
            }
            for i in integrations
        ],
        "transactions": [
            {
                "id": r.id,
                "ticket_ref": r.ticket_ref,
                "bus_id": r.bus_id,
                "bus_registration": buses[r.bus_id].registration_number if r.bus_id in buses else f"Bus #{r.bus_id}",
                "route_number": routes.get(r.route_id) if r.route_id else None,
                "trip_id": r.trip_id,
                "gross_amount_inr": float(r.gross_amount_inr),
                "refund_amount_inr": float(r.refund_amount_inr),
                "net_amount_inr": float(r.net_amount_inr),
                "ticket_count": r.ticket_count,
                "status": r.status,
                "payment_method": r.payment_method,
                "is_demo": r.is_demo,
                "occurred_at": r.occurred_at,
            }
            for r in records
        ],
    }


@router.post("/ticketing/connect", status_code=status.HTTP_201_CREATED)
def connect_bus_pos_terminal(
    payload: BusPosConnectRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    code = f"BG-BUSPOS-{auth.account_id}-{uuid.uuid4().hex[:5].upper()}"
    pos = BusPosIntegration(
        account_id=auth.account_id,
        bus_id=bus.id,
        terminal_code=code,
        provider_name=payload.provider_name.strip(),
        sync_mode=payload.sync_mode,
        connection_status="Online",
        last_synced_at=datetime.now(timezone.utc),
        is_demo=False,
    )
    bus.pos_terminal_code = code
    db.add(pos)
    db.commit()
    return {"id": pos.id, "terminal_code": pos.terminal_code, "connection_status": pos.connection_status}


@router.post("/ticketing/transactions", status_code=status.HTTP_201_CREATED)
def record_bus_ticket_transaction(
    payload: BusTicketTransactionRequest,
    auth: AuthContext = Depends(require_roles(*ROUTE_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.id == payload.bus_id, Bus.account_id == auth.account_id).first()
    if not bus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    refund = payload.gross_amount_inr if payload.status == "cancelled" else payload.refund_amount_inr
    net = max(0.0, payload.gross_amount_inr - refund)
    rec = BusRevenueRecord(
        account_id=auth.account_id,
        bus_id=bus.id,
        route_id=bus.assigned_route_id,
        trip_id=payload.trip_id,
        ticket_ref=f"TKT-{uuid.uuid4().hex[:8].upper()}",
        gross_amount_inr=payload.gross_amount_inr,
        refund_amount_inr=refund,
        net_amount_inr=net,
        ticket_count=payload.ticket_count,
        status=payload.status,
        payment_method=payload.payment_method,
        is_demo=payload.is_demo,
    )
    db.add(rec)
    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.ticket_recorded",
        resource_type="bus_revenue",
        resource_id=rec.ticket_ref,
        details={"net_amount_inr": net, "status": payload.status},
    )
    db.commit()
    return {"id": rec.id, "ticket_ref": rec.ticket_ref, "net_amount_inr": float(rec.net_amount_inr)}


@router.get("/team")
def list_fleet_team_members(
    auth: AuthContext = Depends(require_roles(*FLEET_MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AccountMember, User)
        .join(User, AccountMember.user_id == User.id)
        .filter(AccountMember.account_id == auth.account_id)
        .order_by(AccountMember.id.asc())
        .all()
    )
    return {
        "items": [
            {
                "member_id": m.id,
                "user_id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "role": m.role,
                "status": m.status,
            }
            for m, u in rows
        ]
    }


@router.post("/team", status_code=status.HTTP_201_CREATED)
def create_fleet_team_member(
    payload: FleetTeamMemberCreateRequest,
    auth: AuthContext = Depends(require_roles(*FLEET_ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    normalized = payload.email.lower().strip()
    if db.query(User).filter(User.email == normalized).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    user = User(
        email=normalized,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
        is_super_admin=False,
    )
    db.add(user)
    db.flush()

    member = AccountMember(
        account_id=auth.account_id,
        user_id=user.id,
        role=payload.role,
        status="Active",
    )
    db.add(member)

    if payload.role == "driver":
        db.add(
            Driver(
                account_id=auth.account_id,
                user_id=user.id,
                employee_id=payload.employee_id or f"DRV-{uuid.uuid4().hex[:5].upper()}",
                full_name=user.full_name,
                contact_number=payload.contact_number or "N/A",
                license_number=payload.license_number or "PENDING-VERIFY",
                status="active",
                is_demo=False,
            )
        )
    elif payload.role == "conductor":
        db.add(
            Conductor(
                account_id=auth.account_id,
                user_id=user.id,
                employee_id=payload.employee_id or f"CND-{uuid.uuid4().hex[:5].upper()}",
                full_name=user.full_name,
                contact_number=payload.contact_number or "N/A",
                badge_number=payload.employee_id,
                status="active",
                is_demo=False,
            )
        )

    record_audit_log(
        db,
        account_id=auth.account_id,
        actor_user_id=auth.user.id,
        action="fleet.team_member_created",
        resource_type="account_member",
        resource_id=str(user.id),
        details={"role": payload.role},
    )
    db.commit()
    return {"user_id": user.id, "email": user.email, "role": member.role}
