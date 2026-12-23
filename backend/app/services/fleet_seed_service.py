from sqlalchemy.orm import Session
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

DEMO_DRIVER_EMAIL = "driver.demo@apexhospitality.in"
DEMO_CONDUCTOR_EMAIL = "conductor.demo@apexhospitality.in"


def ensure_fleet_for_account(db: Session, account_id: int) -> Fleet:
    """
    Ensure the account has an empty Fleet container and Subscription bus quota.
    No dummy/demo buses, routes, drivers, GPS traces, or revenue records are seeded.
    """
    sub = db.query(Subscription).filter(Subscription.account_id == account_id).first()
    if sub and (not sub.max_buses or sub.max_buses < 150):
        sub.max_buses = 150
        db.flush()

    fleet = db.query(Fleet).filter(Fleet.account_id == account_id).first()
    if fleet:
        return fleet

    org = db.query(Organization).filter(Organization.account_id == account_id).first()
    if not org:
        org = Organization(
            account_id=account_id,
            name="Transport Operations Division",
            industry="Public Transit & Bus Fleet",
            region="India",
        )
        db.add(org)
        db.flush()

    fleet = Fleet(
        account_id=account_id,
        organization_id=org.id,
        name="BillGuard Bus Fleet",
        code=f"FLT-{account_id:03d}",
        max_buses=sub.max_buses if sub else 150,
        is_demo=False,
    )
    db.add(fleet)
    db.commit()
    db.refresh(fleet)
    return fleet


def purge_demo_fleet_data(db: Session) -> dict[str, int]:
    """Delete any previously seeded is_demo=True records from all bus/fleet tables."""
    counts: dict[str, int] = {}

    demo_route_ids = [r.id for r in db.query(Route.id).filter(Route.is_demo.is_(True)).all()]
    if demo_route_ids:
        counts["route_stops"] = (
            db.query(RouteStop).filter(RouteStop.route_id.in_(demo_route_ids)).delete(synchronize_session=False)
        )

    for label, model in (
        ("bus_revenue_records", BusRevenueRecord),
        ("bus_occupancy_records", BusOccupancyRecord),
        ("passenger_events", PassengerEvent),
        ("gps_location_events", GpsLocationEvent),
        ("bus_camera_devices", BusCameraDevice),
        ("bus_pos_integrations", BusPosIntegration),
    ):
        counts[label] = db.query(model).filter(model.is_demo.is_(True)).delete(synchronize_session=False)

    demo_trip_ids = [t.id for t in db.query(Trip.id).filter(Trip.is_demo.is_(True)).all()]
    if demo_trip_ids:
        counts["trip_assignments"] = (
            db.query(TripAssignment).filter(TripAssignment.trip_id.in_(demo_trip_ids)).delete(synchronize_session=False)
        )

    demo_bus_ids = [b.id for b in db.query(Bus.id).filter(Bus.is_demo.is_(True)).all()]
    if demo_bus_ids:
        counts["driver_assignments"] = (
            db.query(DriverAssignment).filter(DriverAssignment.bus_id.in_(demo_bus_ids)).delete(synchronize_session=False)
        )
        counts["conductor_assignments"] = (
            db.query(ConductorAssignment)
            .filter(ConductorAssignment.bus_id.in_(demo_bus_ids))
            .delete(synchronize_session=False)
        )

    for label, model in (
        ("trips", Trip),
        ("drivers", Driver),
        ("conductors", Conductor),
        ("buses", Bus),
        ("gps_devices", GpsDevice),
        ("routes", Route),
    ):
        counts[label] = db.query(model).filter(model.is_demo.is_(True)).delete(synchronize_session=False)

    demo_users = db.query(User).filter(User.email.in_([DEMO_DRIVER_EMAIL, DEMO_CONDUCTOR_EMAIL])).all()
    if demo_users:
        uids = [u.id for u in demo_users]
        db.query(AccountMember).filter(AccountMember.user_id.in_(uids)).delete(synchronize_session=False)
        counts["demo_crew_users"] = db.query(User).filter(User.id.in_(uids)).delete(synchronize_session=False)

    db.query(Fleet).filter(Fleet.is_demo.is_(True)).update({Fleet.is_demo: False}, synchronize_session=False)
    db.commit()
    return counts
