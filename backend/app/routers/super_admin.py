"""Super Admin multi-property APIs backed by the shared AIHMS MySQL database."""

from datetime import date, datetime, timedelta, timezone
import json
from logging.handlers import RotatingFileHandler
import logging
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import case, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, get_schema_capabilities
from app.security import require_super_admin_permission
from app.models import (
    AuthSession,
    Booking,
    DailyInventory,
    HotelSetting,
    HotelSubUser,
    PlatformSubUser,
    Property,
    RatePublishLog,
    RoomType,
    User,
)
from app.schemas import HotelApprovalUpdateRequest
from app.services.onboarding import extract_original_meal_plan
from app.security import (
    require_permission,
    HOTEL_ACCESS_COOKIE_NAME,
    cookie_security_params,
    create_hotel_access_token,
    get_active_hotel_access_property_id,
    get_current_session,
    get_property_approval_status,
    normalize_role,
    require_roles,
)
from app.services.sub_users import require_super_admin_or_admin

_AUDIT_LOG_PATH = Path(__file__).resolve().parents[2] / "logs" / "super_admin_hotel_access.log"
_AUDIT_LOG_LOCK = Lock()
_AUDIT_LOGGER = logging.getLogger("aihms.super_admin_hotel_access")
if not _AUDIT_LOGGER.handlers:
    _AUDIT_LOGGER.setLevel(logging.INFO)
    _AUDIT_LOGGER.propagate = False


def _record_hotel_access_audit(
    user: User,
    property_id: int,
    property_name: str,
    action: str,
    ip_address: str,
) -> None:
    """Append a structured JSON audit record to a rotating log file without touching the DB."""
    entry = {
        "accessed_at": datetime.now(timezone.utc).isoformat(),
        "super_admin_user_id": user.id,
        "super_admin_name": user.full_name,
        "super_admin_email": user.email,
        "property_id": property_id,
        "property_name": property_name,
        "action": action,
        "ip_address": ip_address[:64],
    }
    try:
        with _AUDIT_LOG_LOCK:
            _AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            if not _AUDIT_LOGGER.handlers:
                handler = RotatingFileHandler(
                    _AUDIT_LOG_PATH,
                    maxBytes=2 * 1024 * 1024,
                    backupCount=5,
                    encoding="utf-8",
                )
                handler.setFormatter(logging.Formatter("%(message)s"))
                _AUDIT_LOGGER.addHandler(handler)
            _AUDIT_LOGGER.info(json.dumps(entry, ensure_ascii=False))
    except OSError:
        # Never block login/exit if log directory is read-only
        pass

router = APIRouter(
    prefix="/api/super-admin",
    tags=["Super Admin"],
    dependencies=[Depends(require_super_admin_or_admin)],
)


class HotelStatusUpdateRequest(BaseModel):
    is_active: bool


class SuperAdminBookingStatusRequest(BaseModel):
    state: Literal["confirmed", "cancelled", "no_show", "checked_in", "checked_out"]


def _fetch_legacy_reservations(db: Session) -> list[dict[str, Any]]:
    """Read reservations from the reservations table joined with properties and ota_channels."""
    sql = text(
        """
        SELECT
            r.reservation_id,
            r.booking_reference,
            r.property_id,
            p.name AS property_name,
            COALESCE(c.name, 'Direct') AS channel,
            r.guest_name,
            r.guest_email,
            r.guest_phone,
            r.check_in_date,
            r.check_out_date,
            r.nights,
            r.total_adults,
            r.total_children,
            r.gross_total_amount,
            r.ota_commission_amount,
            r.net_property_revenue,
            r.payment_mode,
            r.payment_status,
            r.booking_status,
            r.created_at
        FROM reservations r
        LEFT JOIN properties p ON p.property_id = r.property_id
        LEFT JOIN ota_channels c ON c.channel_id = r.channel_id
        ORDER BY r.created_at DESC
        """
    )
    rows = db.execute(sql).mappings().all()
    items: list[dict[str, Any]] = []
    for r in rows:
        items.append(
            {
                "id": f"res-{r['reservation_id']}",
                "source_table": "reservations",
                "booking_id": r["booking_reference"],
                "property_id": int(r["property_id"]),
                "property_name": r["property_name"] or f"Property #{r['property_id']}",
                "channel": r["channel"],
                "customer_name": r["guest_name"],
                "customer_email": r["guest_email"] or "",
                "customer_phone": r["guest_phone"] or "",
                "room_name": "Assigned Room",
                "checkin_date": r["check_in_date"].isoformat() if r["check_in_date"] else "",
                "checkout_date": r["check_out_date"].isoformat() if r["check_out_date"] else "",
                "num_room_nights": int(r["nights"] or 1),
                "pax": int((r["total_adults"] or 1) + (r["total_children"] or 0)),
                "amount_after_tax": float(r["gross_total_amount"] or 0),
                "commission": float(r["ota_commission_amount"] or 0),
                "net_after_tax": float(r["net_property_revenue"] or 0),
                "payment_mode": r["payment_mode"] or "pay_at_hotel",
                "payment_status": r["payment_status"] or "pending",
                "state": r["booking_status"] or "confirmed",
                "booked_on": r["created_at"].isoformat() if r["created_at"] else "",
            }
        )
    return items


def _collect_all_bookings(db: Session) -> list[dict[str, Any]]:
    """Combine ORM Booking rows and existing reservations table rows without fabricating data."""
    orm_rows = list(
        db.scalars(
            select(Booking)
            .options(
                selectinload(Booking.property),
                selectinload(Booking.room_type),
            )
            .order_by(Booking.booked_on.desc(), Booking.id.desc())
        )
    )
    items: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    for b in orm_rows:
        seen_refs.add(b.booking_id)
        items.append(
            {
                "id": f"bk-{b.id}",
                "source_table": "bookings",
                "booking_id": b.booking_id,
                "property_id": b.property_id,
                "property_name": b.property.name if b.property else f"Property #{b.property_id}",
                "channel": b.channel,
                "customer_name": b.customer_name,
                "customer_email": b.customer_email,
                "customer_phone": b.customer_phone,
                "room_name": b.room_type.name if b.room_type else "",
                "checkin_date": b.checkin_date.isoformat(),
                "checkout_date": b.checkout_date.isoformat(),
                "num_room_nights": b.num_room_nights,
                "pax": b.pax,
                "amount_after_tax": float(b.amount_after_tax),
                "commission": float(b.commission),
                "net_after_tax": float(b.net_after_tax),
                "payment_mode": b.payment_mode,
                "payment_status": b.payment_status,
                "state": b.state,
                "booked_on": b.booked_on.isoformat() if b.booked_on else "",
            }
        )

    for res in _fetch_legacy_reservations(db):
        if res["booking_id"] not in seen_refs:
            items.append(res)

    return items


@router.get("/dashboard", dependencies=[Depends(require_super_admin_permission("dashboard.view"))])
def get_dashboard(
    property_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return real database statistics, occupancy, 7-day projection, room distribution, and logs."""
    today = date.today()

    prop_stmt = select(Property).order_by(Property.id.asc())
    if property_id is not None:
        prop_stmt = prop_stmt.where(Property.id == property_id)
    props = list(db.scalars(prop_stmt))

    rt_stmt = (
        select(RoomType)
        .options(selectinload(RoomType.rate_plans), selectinload(RoomType.property))
        .order_by(RoomType.sort_order.asc(), RoomType.id.asc())
    )
    if property_id is not None:
        rt_stmt = rt_stmt.where(RoomType.property_id == property_id)
    room_types = list(db.scalars(rt_stmt))

    rt_ids = [rt.id for rt in room_types]
    end_day = today + timedelta(days=6)
    inv_map: dict[tuple[int, date], int] = {}
    if rt_ids:
        inv_rows = list(
            db.scalars(
                select(DailyInventory).where(
                    DailyInventory.room_type_id.in_(rt_ids),
                    DailyInventory.stay_date >= today,
                    DailyInventory.stay_date <= end_day,
                )
            )
        )
        inv_map = {(r.room_type_id, r.stay_date): r.available_rooms for r in inv_rows}

    total_rooms = sum((rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)) for rt in room_types)
    available_today = sum(
        max(
            0,
            min(
                rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0),
                inv_map.get((rt.id, today), rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)),
            ),
        )
        for rt in room_types
    )
    occupied_today = max(0, total_rooms - available_today)
    occupancy_pct = round((occupied_today / total_rooms) * 100, 1) if total_rooms > 0 else 0.0

    trend_days = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        day_avail = sum(
            max(
                0,
                min(
                    rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0),
                    inv_map.get((rt.id, d), rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)),
                ),
            )
            for rt in room_types
        )
        day_occ = max(0, total_rooms - day_avail)
        pct = round((day_occ / total_rooms) * 100) if total_rooms > 0 else 0
        trend_days.append({"date": d.strftime("%d %b"), "value": pct, "isPeak": False})

    max_pct = max((d["value"] for d in trend_days), default=0)
    for d in trend_days:
        d["isPeak"] = max_pct > 0 and d["value"] == max_pct

    room_distribution = []
    for idx, rt in enumerate(room_types):
        rt_total = rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        rt_code = rt.code or rt.room_type_code or f"RT-{rt.id}"
        open_cnt = max(0, min(rt_total, inv_map.get((rt.id, today), rt_total)))
        pct = round((open_cnt / rt_total) * 100, 1) if rt_total > 0 else 0
        plans = sorted(rt.rate_plans, key=lambda p: (p.sort_order or 0, p.id))
        p0_label = (plans[0].label or plans[0].name or plans[0].meal_plan or "Plan") if len(plans) >= 1 else ""
        p0_rate = (plans[0].base_rate if plans[0].base_rate is not None else int(rt.rack_rate or 0)) if len(plans) >= 1 else 0
        p1_code = (plans[1].code or plans[1].rate_plan_code or plans[1].meal_plan or "Plan") if len(plans) >= 2 else ""
        p1_rate = (plans[1].base_rate if plans[1].base_rate is not None else int(rt.rack_rate or 0)) if len(plans) >= 2 else 0
        left_tariff = f"{p0_label} - ₹{p0_rate:,}" if len(plans) >= 1 else ""
        right_tariff = f"{p1_code.upper()} - ₹{p1_rate:,}" if len(plans) >= 2 else ""
        room_distribution.append(
            {
                "id": f"rt-{rt.id}",
                "code": rt_code,
                "name": rt.name,
                "open": open_cnt,
                "total": rt_total,
                "progressPct": pct,
                "color": ["green", "blue", "orange"][idx % 3],
                "leftTariff": left_tariff,
                "rightTariff": right_tariff,
            }
        )

    booking_agg_stmt = select(
        func.count(Booking.id),
        func.coalesce(
            func.sum(
                case((Booking.state != "cancelled", Booking.amount_after_tax), else_=0)
            ),
            0,
        ),
    )
    if property_id is not None:
        booking_agg_stmt = booking_agg_stmt.where(Booking.property_id == property_id)
    live_count, live_revenue = db.execute(booking_agg_stmt).one()
    total_bookings = int(live_count or 0)
    total_revenue = float(live_revenue or 0.0)

    try:
        legacy_sql = """
            SELECT
                COUNT(*) AS cnt,
                COALESCE(SUM(CASE WHEN LOWER(COALESCE(booking_status, '')) <> 'cancelled' THEN COALESCE(gross_total_amount, 0) ELSE 0 END), 0) AS rev
            FROM reservations
        """
        legacy_params: dict[str, int] = {}
        if property_id is not None:
            legacy_sql += " WHERE property_id = :property_id"
            legacy_params["property_id"] = property_id
        legacy_row = db.execute(text(legacy_sql), legacy_params).mappings().first()
        if legacy_row:
            total_bookings += int(legacy_row["cnt"] or 0)
            total_revenue += float(legacy_row["rev"] or 0.0)
    except SQLAlchemyError:
        pass

    core_user_stmt = select(func.count(User.id))
    if property_id is not None:
        core_user_stmt = core_user_stmt.where(User.property_id == property_id)
    core_users = int(db.scalar(core_user_stmt) or 0)

    # Count only unmigrated legacy sub-users so migrated accounts in `users` are never double-counted
    caps = get_schema_capabilities(db)
    platform_sub_users_count = 0
    if property_id is None:
        try:
            if caps.has_option_a_user_cols:
                migrated_psu_ids = select(User.legacy_source_id).where(
                    User.legacy_source_table == "platform_sub_users",
                    User.legacy_source_id.is_not(None),
                )
                platform_sub_users_count = int(
                    db.scalar(
                        select(func.count(PlatformSubUser.id)).where(
                            ~PlatformSubUser.id.in_(migrated_psu_ids)
                        )
                    )
                    or 0
                )
            else:
                platform_sub_users_count = int(
                    db.scalar(select(func.count(PlatformSubUser.id))) or 0
                )
        except SQLAlchemyError:
            platform_sub_users_count = 0

    hotel_sub_users_count = 0
    try:
        hs_stmt = select(func.count(HotelSubUser.id))
        if caps.has_option_a_user_cols:
            migrated_hsu_ids = select(User.legacy_source_id).where(
                User.legacy_source_table == "hotel_sub_users",
                User.legacy_source_id.is_not(None),
            )
            hs_stmt = hs_stmt.where(~HotelSubUser.id.in_(migrated_hsu_ids))
        if property_id is not None:
            hs_stmt = hs_stmt.where(HotelSubUser.property_id == property_id)
        hotel_sub_users_count = int(db.scalar(hs_stmt) or 0)
    except SQLAlchemyError:
        hotel_sub_users_count = 0

    total_users = core_users + platform_sub_users_count + hotel_sub_users_count

    # Property-wise booking & revenue aggregation (single SQL GROUP BY, no N+1)
    prop_booking_map: dict[int, tuple[int, float]] = {}
    prop_agg_stmt = select(
        Booking.property_id,
        func.count(Booking.id),
        func.coalesce(
            func.sum(case((Booking.state != "cancelled", Booking.amount_after_tax), else_=0)),
            0,
        ),
    ).group_by(Booking.property_id)
    if property_id is not None:
        prop_agg_stmt = prop_agg_stmt.where(Booking.property_id == property_id)
    for pid, cnt, rev in db.execute(prop_agg_stmt).all():
        prop_booking_map[int(pid)] = (int(cnt or 0), float(rev or 0.0))

    try:
        leg_prop_sql = """
            SELECT
                property_id,
                COUNT(*) AS cnt,
                COALESCE(SUM(CASE WHEN LOWER(COALESCE(booking_status, '')) <> 'cancelled' THEN COALESCE(gross_total_amount, 0) ELSE 0 END), 0) AS rev
            FROM reservations
        """
        leg_params: dict[str, int] = {}
        if property_id is not None:
            leg_prop_sql += " WHERE property_id = :property_id"
            leg_params["property_id"] = property_id
        leg_prop_sql += " GROUP BY property_id"
        for row in db.execute(text(leg_prop_sql), leg_params).mappings().all():
            pid = int(row["property_id"])
            prev_cnt, prev_rev = prop_booking_map.get(pid, (0, 0.0))
            prop_booking_map[pid] = (prev_cnt + int(row["cnt"] or 0), prev_rev + float(row["rev"] or 0.0))
    except SQLAlchemyError:
        pass

    rooms_by_prop: dict[int, tuple[int, int]] = {}
    for rt in room_types:
        rt_total = rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        rt_avail = max(0, min(rt_total, inv_map.get((rt.id, today), rt_total)))
        prev_t, prev_a = rooms_by_prop.get(rt.property_id, (0, 0))
        rooms_by_prop[rt.property_id] = (prev_t + rt_total, prev_a + rt_avail)

    property_performance = []
    for p in props:
        p_total, p_avail = rooms_by_prop.get(p.id, (0, 0))
        p_occ = max(0, p_total - p_avail)
        p_occ_pct = round((p_occ / p_total) * 100, 1) if p_total > 0 else 0.0
        p_bk_cnt, p_rev = prop_booking_map.get(p.id, (0, 0.0))
        property_performance.append(
            {
                "property_id": p.id,
                "name": p.name,
                "city": p.city or "",
                "is_active": bool(p.is_active),
                "total_rooms": p_total,
                "available_today": p_avail,
                "occupancy_pct": p_occ_pct,
                "bookings_count": p_bk_cnt,
                "revenue": p_rev,
            }
        )

    recent_bk_stmt = (
        select(Booking)
        .order_by(Booking.booked_on.desc(), Booking.id.desc())
        .limit(5)
    )
    if property_id is not None:
        recent_bk_stmt = recent_bk_stmt.where(Booking.property_id == property_id)
    prop_name_map = {p.id: p.name for p in props}
    recent_bookings = [
        {
            "id": f"bk-{b.id}",
            "booking_id": b.booking_id,
            "property_name": prop_name_map.get(b.property_id, f"Property #{b.property_id}"),
            "channel": b.channel,
            "checkin_date": b.checkin_date.isoformat() if b.checkin_date else "",
            "checkout_date": b.checkout_date.isoformat() if b.checkout_date else "",
            "amount_after_tax": float(b.amount_after_tax or 0),
            "state": b.state,
        }
        for b in db.scalars(recent_bk_stmt)
    ]

    log_stmt = select(RatePublishLog).order_by(RatePublishLog.published_at.desc()).limit(5)
    if property_id is not None:
        log_stmt = log_stmt.where(RatePublishLog.property_id == property_id)
    logs = list(db.scalars(log_stmt))

    recent_activities = [
        {
            "id": f"log-{log.id}",
            "action": f"Published {log.updated_count} rate update(s) for {prop_name_map.get(log.property_id, f'Property #{log.property_id}')}",
            "module": "Update Rates",
            "moduleVariant": "blue",
            "time": log.published_at.strftime("%d %b, %I:%M %p"),
        }
        for log in logs
    ]

    active_properties = sum(1 for p in props if p.is_active)

    return {
        "summary": {
            "total_properties": len(props),
            "active_properties": active_properties,
            "total_rooms": total_rooms,
            "room_categories": len(room_types),
            "available_today": available_today,
            "occupied_today": occupied_today,
            "occupancy_pct": occupancy_pct,
            "total_users": int(total_users),
            "core_users": core_users,
            "platform_sub_users": platform_sub_users_count,
            "hotel_sub_users": hotel_sub_users_count,
            "total_bookings": total_bookings,
            "total_revenue": total_revenue,
        },
        "kpis": [
            {
                "id": "total-rooms",
                "label": "Total Rooms",
                "value": str(total_rooms),
                "subtitle": f"Across {len(room_types)} room categories · {len(props)} hotel(s)",
                "variant": "default",
            },
            {
                "id": "available-rooms",
                "label": "Available Rooms",
                "value": str(available_today),
                "subtitle": f"{total_bookings} total booking(s) recorded",
                "variant": "green",
            },
            {
                "id": "occupied-rooms",
                "label": "Occupied Rooms",
                "value": str(occupied_today),
                "subtitle": f"Revenue ₹{total_revenue:,.0f} · {total_users} user(s)",
                "variant": "orange",
            },
            {
                "id": "occupancy-pct",
                "label": "Occupancy Percentage",
                "value": f"{occupancy_pct}%",
                "subtitle": f"Live DB ({today.strftime('%d %b %Y')})",
                "variant": "purple",
            },
        ],
        "occupancyOverview": {
            "percentage": occupancy_pct,
            "totalUnits": total_rooms,
            "occupied": occupied_today,
            "available": available_today,
            "outOfOrder": 0,
        },
        "weeklyTrend": {
            "rangeLabel": f"Occupancy projection ({today.strftime('%d %b')} - {end_day.strftime('%d %b %Y')})",
            "peakLabel": f"Peak: {max_pct}%",
            "days": trend_days,
        },
        "roomDistribution": room_distribution,
        "recentActivities": recent_activities,
        "recentBookings": recent_bookings,
        "propertyPerformance": property_performance,
    }


@router.get("/hotels", dependencies=[Depends(require_super_admin_permission("hotels.view"))])
def list_hotels(
    search: str = Query(default=""),
    status_filter: Literal["all", "active", "inactive"] = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List all properties with room categories and settings."""
    stmt = select(Property).options(selectinload(Property.room_types)).order_by(Property.id.asc())
    if status_filter == "active":
        stmt = stmt.where(Property.is_active.is_(True))
    elif status_filter == "inactive":
        stmt = stmt.where(Property.is_active.is_(False))

    props = list(db.scalars(stmt))
    q = search.strip().lower()
    if q:
        props = [
            p
            for p in props
            if q in p.name.lower()
            or q in p.city.lower()
            or q in (p.external_hotel_id or "").lower()
        ]

    total = len(props)
    start = (page - 1) * page_size
    paged = props[start : start + page_size]

    prop_ids = [p.id for p in paged]
    settings_map: dict[int, HotelSetting] = {}
    if prop_ids:
        for hs in db.scalars(select(HotelSetting).where(HotelSetting.property_id.in_(prop_ids))):
            settings_map[hs.property_id] = hs

    hotels = []
    for p in paged:
        hs = settings_map.get(p.id)
        hotels.append(
            {
                "hotel_id": p.id,
                "external_hotel_id": p.external_hotel_id,
                "name": p.name,
                "slug": p.slug,
                "category": getattr(p, "category", "") or "Hotel",
                "onboarding_status": getattr(p, "onboarding_status", "") or "completed",
                "approval_status": get_property_approval_status(db, p),
                "city": p.city,
                "user_initial": p.user_initial,
                "is_active": bool(p.is_active),
                "created_at": p.created_at.isoformat() if p.created_at else "",
                "settings": {
                    "state": hs.state if hs else "",
                    "country_code": hs.country_code if hs else "IN",
                    "currency": hs.currency if hs else "INR",
                    "timezone": hs.timezone if hs else "Asia/Kolkata",
                    "phone": hs.phone if hs else "",
                    "email": hs.email if hs else "",
                },
                "rooms": [
                    {
                        "id": rt.id,
                        "code": rt.code or rt.room_type_code or f"RT-{rt.id}",
                        "name": rt.name,
                        "total_rooms": rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0),
                        "sort_order": rt.sort_order or 0,
                    }
                    for rt in sorted(p.room_types, key=lambda r: (r.sort_order or 0, r.id))
                ],
            }
        )

    return {"total": total, "page": page, "page_size": page_size, "hotels": hotels}


@router.get("/hotels/{property_id}", dependencies=[Depends(require_super_admin_permission("hotels.view"))])
def get_hotel_details(
    property_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full property details, settings, room types, and rate plans for a single hotel."""
    prop = db.scalar(
        select(Property)
        .where(Property.id == property_id)
        .options(selectinload(Property.room_types).selectinload(RoomType.rate_plans))
    )
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found.")

    hs = db.scalar(select(HotelSetting).where(HotelSetting.property_id == prop.id))
    today = date.today()
    rt_ids = [rt.id for rt in prop.room_types]
    inv_map: dict[int, int] = {}
    if rt_ids:
        for inv in db.scalars(
            select(DailyInventory).where(
                DailyInventory.room_type_id.in_(rt_ids),
                DailyInventory.stay_date == today,
            )
        ):
            inv_map[inv.room_type_id] = inv.available_rooms

    rooms_out = []
    for rt in sorted(prop.room_types, key=lambda r: (r.sort_order or 0, r.id)):
        rt_total = rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        avail = max(0, min(rt_total, inv_map.get(rt.id, rt_total)))
        rooms_out.append(
            {
                "id": rt.id,
                "code": rt.code or rt.room_type_code or f"RT-{rt.id}",
                "name": rt.name,
                "total_rooms": rt_total,
                "available_today": avail,
                "rate_plans": [
                    {
                        "id": rp.id,
                        "code": rp.code or rp.rate_plan_code or f"RP-{rp.id}",
                        "rate_plan_code": rp.rate_plan_code or rp.code or f"RP-{rp.id}",
                        "label": rp.label or rp.name or rp.meal_plan or f"Plan #{rp.id}",
                        "meal_plan": extract_original_meal_plan(rp),
                        "base_rate": rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0),
                    }
                    for rp in sorted(rt.rate_plans, key=lambda p: (p.sort_order or 0, p.id))
                ],
            }
        )

    return {
        "hotel_id": prop.id,
        "property_code": prop.property_code,
        "external_hotel_id": prop.external_hotel_id,
        "name": prop.name,
        "slug": prop.slug,
        "category": getattr(prop, "category", "") or "Hotel",
        "onboarding_status": getattr(prop, "onboarding_status", "") or "completed",
        "approval_status": get_property_approval_status(db, prop),
        "city": prop.city,
        "user_initial": prop.user_initial or (prop.name[0].upper() if prop.name else "H"),
        "is_active": bool(prop.is_active),
        "created_at": prop.created_at.isoformat() if prop.created_at else "",
        "settings": {
            "address": (hs.address if hs and hs.address else prop.address_line1) or "",
            "state": (hs.state if hs and hs.state else prop.state) or "",
            "country_code": hs.country_code if hs else "IN",
            "pin_code": (hs.pin_code if hs and hs.pin_code else prop.postal_code) or "",
            "currency": hs.currency if hs else "INR",
            "timezone": hs.timezone if hs else "Asia/Kolkata",
            "phone": hs.phone if hs else "",
            "email": hs.email if hs else "",
            "website": hs.website if hs else "",
        },
        "rooms": rooms_out,
    }


@router.patch("/hotels/{property_id}/status", dependencies=[Depends(require_super_admin_permission("hotels.status"))])
def update_hotel_status(
    property_id: int,
    payload: HotelStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Activate or deactivate a property."""
    prop = db.scalar(select(Property).where(Property.id == property_id))
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    prop.is_active = payload.is_active
    db.commit()
    return {"hotel_id": prop.id, "is_active": bool(prop.is_active)}


@router.patch("/hotels/{property_id}/approval", dependencies=[Depends(require_super_admin_permission("hotels.approve"))])
def update_hotel_approval(
    property_id: int,
    payload: HotelApprovalUpdateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Independently approve, reject, or mark pending a single property."""
    prop = db.scalar(select(Property).where(Property.id == property_id))
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    prop.is_active = payload.approval_status == "approved"
    prop.onboarding_status = "rejected" if payload.approval_status == "rejected" else "completed"
    if get_schema_capabilities(db).has_property_approval_status:
        db.execute(
            text("UPDATE properties SET approval_status = :st WHERE property_id = :pid"),
            {"st": payload.approval_status, "pid": prop.id},
        )
    db.commit()
    return {
        "hotel_id": prop.id,
        "approval_status": get_property_approval_status(db, prop),
        "is_active": bool(prop.is_active),
    }


@router.get("/rooms", dependencies=[Depends(require_super_admin_permission("rooms.view"))])
def list_rooms_and_rate_plans(
    search: str = Query(default=""),
    property_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List room types and rate plans across properties with today's availability."""
    today = date.today()
    stmt = (
        select(RoomType)
        .options(selectinload(RoomType.property), selectinload(RoomType.rate_plans))
        .order_by(RoomType.property_id.asc(), RoomType.sort_order.asc(), RoomType.id.asc())
    )
    if property_id is not None:
        stmt = stmt.where(RoomType.property_id == property_id)

    rows = list(db.scalars(stmt))
    q = search.strip().lower()
    if q:
        rows = [
            rt
            for rt in rows
            if q in rt.name.lower()
            or q in rt.code.lower()
            or (rt.property and q in rt.property.name.lower())
        ]

    total = len(rows)
    start = (page - 1) * page_size
    paged = rows[start : start + page_size]

    rt_ids = [rt.id for rt in paged]
    inv_map: dict[int, int] = {}
    if rt_ids:
        for inv in db.scalars(
            select(DailyInventory).where(
                DailyInventory.room_type_id.in_(rt_ids),
                DailyInventory.stay_date == today,
            )
        ):
            inv_map[inv.room_type_id] = inv.available_rooms

    items = []
    for rt in paged:
        rt_total = rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        avail = max(0, min(rt_total, inv_map.get(rt.id, rt_total)))
        items.append(
            {
                "id": rt.id,
                "property_id": rt.property_id,
                "property_name": rt.property.name if rt.property else f"Property #{rt.property_id}",
                "code": rt.code or rt.room_type_code or f"RT-{rt.id}",
                "name": rt.name,
                "total_rooms": rt_total,
                "available_today": avail,
                "rate_plans": [
                    {
                        "id": rp.id,
                        "code": rp.code or rp.rate_plan_code or f"RP-{rp.id}",
                        "rate_plan_code": rp.rate_plan_code or rp.code or f"RP-{rp.id}",
                        "label": rp.label or rp.name or rp.meal_plan or f"Plan #{rp.id}",
                        "base_rate": rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0),
                        "is_bold": bool(rp.is_bold),
                    }
                    for rp in sorted(rt.rate_plans, key=lambda p: (p.sort_order or 0, p.id))
                ],
            }
        )

    return {"total": total, "page": page, "page_size": page_size, "room_types": items}


@router.get("/bookings", dependencies=[Depends(require_super_admin_permission("bookings.view"))])
def list_all_bookings(
    search: str = Query(default=""),
    property_id: int | None = Query(default=None),
    status_filter: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List bookings across all properties from bookings and reservations tables."""
    items = _collect_all_bookings(db)

    if property_id is not None:
        items = [b for b in items if b["property_id"] == property_id]
    if status_filter != "all":
        items = [b for b in items if b["state"] == status_filter]

    q = search.strip().lower()
    if q:
        items = [
            b
            for b in items
            if q in b["booking_id"].lower()
            or q in b["customer_name"].lower()
            or q in b["channel"].lower()
            or q in b["property_name"].lower()
        ]

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]

    return {"total": total, "page": page, "page_size": page_size, "bookings": paged}


@router.get("/booking-engine/bookings", dependencies=[Depends(require_super_admin_permission("booking_engine.view"))])
def list_booking_engine_bookings_readonly(
    search: str = Query(default=""),
    property_id: int | None = Query(default=None),
    status_filter: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Read-only Super Admin view of ALL Booking Engine bookings (Pending, Confirmed, Cancelled)."""
    stmt = (
        select(Booking)
        .where(func.lower(Booking.channel) == "booking engine")
        .options(
            selectinload(Booking.property),
            selectinload(Booking.room_type),
            selectinload(Booking.rate_plan),
        )
        .order_by(Booking.booked_on.desc(), Booking.id.desc())
    )
    if property_id is not None:
        stmt = stmt.where(Booking.property_id == property_id)

    orm_rows = list(db.scalars(stmt))
    items: list[dict[str, Any]] = []
    for b in orm_rows:
        raw_s = (b.state or "").strip().lower()
        norm_status = "pending" if raw_s in ("new", "pending") else raw_s
        items.append(
            {
                "id": f"bk-{b.id}",
                "booking_id": b.booking_id,
                "property_id": b.property_id,
                "property_name": b.property.name if b.property else "",
                "channel": b.channel,
                "customer_name": b.customer_name,
                "customer_email": b.customer_email,
                "customer_phone": b.customer_phone,
                "room_name": b.room_type.name if b.room_type else "",
                "meal_plan": b.meal_plan or "",
                "occupancy_code": b.occupancy_code or "",
                "checkin_date": b.checkin_date.isoformat(),
                "checkout_date": b.checkout_date.isoformat(),
                "num_rooms": b.num_rooms,
                "num_room_nights": b.num_room_nights,
                "pax": b.pax,
                "amount_after_tax": float(b.amount_after_tax),
                "total_price": float(b.total_price),
                "payment_status": b.payment_status,
                "state": b.state,
                "status": norm_status,
                "booked_on": b.booked_on.isoformat() if b.booked_on else "",
            }
        )

    sf = status_filter.strip().lower()
    if sf != "all":
        items = [b for b in items if b["status"] == sf]

    q = search.strip().lower()
    if q:
        items = [
            b
            for b in items
            if q in b["booking_id"].lower()
            or q in b["customer_name"].lower()
            or q in b["property_name"].lower()
            or q in b["room_name"].lower()
        ]

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]

    return {
        "read_only": True,
        "total": total,
        "page": page,
        "page_size": page_size,
        "bookings": paged,
    }


@router.patch("/bookings/{booking_id}/status", dependencies=[Depends(require_super_admin_permission("reservations.edit"))])
def update_booking_status(
    booking_id: str,
    payload: SuperAdminBookingStatusRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update booking status in bookings or reservations table (Booking Engine is read-only for Super Admin)."""
    orm_booking = db.scalar(select(Booking).where(Booking.booking_id == booking_id))
    if orm_booking is not None:
        if (orm_booking.channel or "").strip().lower() == "booking engine":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Booking Engine bookings are read-only for Super Admin and must be managed by the Hotel Owner.",
            )
        orm_booking.state = "noshow" if payload.state == "no_show" else payload.state
        db.commit()
        return {"booking_id": orm_booking.booking_id, "state": orm_booking.state}

    res_row = db.execute(
        text("SELECT reservation_id FROM reservations WHERE booking_reference = :ref"),
        {"ref": booking_id},
    ).first()
    if res_row is not None:
        db.execute(
            text("UPDATE reservations SET booking_status = :st WHERE booking_reference = :ref"),
            {"st": payload.state, "ref": booking_id},
        )
        db.commit()
        return {"booking_id": booking_id, "state": payload.state}

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")


@router.get("/logs", dependencies=[Depends(require_super_admin_permission("logs.view"))])
def list_audit_logs(
    search: str = Query(default=""),
    property_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List rate publish audit logs across properties."""
    stmt = select(RatePublishLog).order_by(RatePublishLog.published_at.desc(), RatePublishLog.id.desc())
    if property_id is not None:
        stmt = stmt.where(RatePublishLog.property_id == property_id)
    rows = list(db.scalars(stmt))

    prop_map = {p.id: p.name for p in db.scalars(select(Property))}
    logs = [
        {
            "id": row.id,
            "property_id": row.property_id,
            "property_name": prop_map.get(row.property_id, f"Property #{row.property_id}"),
            "module": "Update Rates",
            "moduleVariant": "blue",
            "updated_count": row.updated_count,
            "summary": f"Published {row.updated_count} rate update(s)",
            "published_at": row.published_at.strftime("%Y-%m-%d %H:%M:%S"),
        }
        for row in rows
    ]

    q = search.strip().lower()
    if q:
        logs = [
            l
            for l in logs
            if q in l["summary"].lower() or q in l["property_name"].lower() or q in l["module"].lower()
        ]

    total = len(logs)
    start = (page - 1) * page_size
    paged = logs[start : start + page_size]

    return {"total": total, "page": page, "page_size": page_size, "logs": paged}


@router.post("/hotels/{property_id}/access", dependencies=[Depends(require_super_admin_permission("hotels.access"))])
def enter_hotel_access_mode(
    property_id: int,
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Activate backend-validated Super Admin Hotel Access Mode via signed HttpOnly cookie."""
    user, session_row = session_ctx
    if normalize_role(user.role) not in ("SUPER_ADMIN", "ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admin or authorized Admin can enter Hotel Access Mode.",
        )

    prop = db.scalar(select(Property).where(Property.id == property_id))
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found.")

    token, max_age = create_hotel_access_token(user, session_row, prop.id)
    secure, samesite = cookie_security_params(request)
    response.set_cookie(
        key=HOTEL_ACCESS_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite=samesite,  # type: ignore[arg-type]
        secure=secure,
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"

    client_ip = request.client.host if request.client else ""
    _record_hotel_access_audit(
        user=user,
        property_id=prop.id,
        property_name=prop.name,
        action="enter",
        ip_address=client_ip,
    )

    return {
        "message": f"Entered Hotel Admin access mode for {prop.name}.",
        "hotel_access": {
            "is_super_admin_hotel_mode": True,
            "property_id": prop.id,
            "property_name": prop.name,
            "city": prop.city or "",
        },
    }


@router.post("/hotel-access/exit")
def exit_hotel_access_mode(
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Exit Super Admin Hotel Access Mode by clearing the signed HttpOnly cookie."""
    user, session_row = session_ctx
    if normalize_role(user.role) != "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admin can exit Hotel Access Mode.",
        )

    prev_prop_id = get_active_hotel_access_property_id(request, user, session_row)
    if prev_prop_id is not None:
        prop = db.scalar(select(Property).where(Property.id == prev_prop_id))
        client_ip = request.client.host if request.client else ""
        _record_hotel_access_audit(
            user=user,
            property_id=prev_prop_id,
            property_name=prop.name if prop else f"Property #{prev_prop_id}",
            action="exit",
            ip_address=client_ip,
        )

    secure, samesite = cookie_security_params(request)
    response.delete_cookie(
        key=HOTEL_ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite=samesite,  # type: ignore[arg-type]
        secure=secure,
    )
    response.headers["Cache-Control"] = "no-store"

    return {"message": "Returned to Super Admin mode.", "hotel_access": None}


@router.get("/hotel-access-logs", dependencies=[Depends(require_super_admin_permission("logs.view"))])
def list_hotel_access_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """List Super Admin hotel access mode audit logs from the rotating audit log file."""
    entries: list[dict[str, Any]] = []
    if _AUDIT_LOG_PATH.exists():
        try:
            with _AUDIT_LOG_LOCK:
                lines = _AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines()
            for idx, line in enumerate(reversed(lines), start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                    parsed["id"] = idx
                    entries.append(parsed)
                except json.JSONDecodeError:
                    continue
        except OSError:
            entries = []


@router.get("/master/rate-plans", dependencies=[Depends(require_super_admin_permission("master.rate_plans.view"))])
def get_master_rate_plans() -> dict[str, Any]:
    """Fetch centralized master rate plans from the external GET API."""
    from app.services.master_rate_plans_service import fetch_master_rate_plans

    return fetch_master_rate_plans()

    total = len(entries)
    start = (page - 1) * page_size
    paged = entries[start : start + page_size]
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "logs": paged,
    }


from app.schemas import (
    HotelSubscriptionActivateRequest,
    HotelSubscriptionAuditOut,
    HotelSubscriptionExtendRequest,
)


@router.get("/hotels/{property_id}/subscription")
def get_hotel_subscription(
    property_id: int,
    _actor: User = Depends(require_permission("subscriptions.view")),
    db: Session = Depends(get_db),
):
    """Return subscription summary for a hotel."""
    from app.services.subscription_service import get_hotel_subscription_summary

    prop = db.get(Property, property_id)
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return get_hotel_subscription_summary(db, property_id)


@router.post("/hotels/{property_id}/subscription/activate")
def activate_hotel_subscription(
    property_id: int,
    payload: HotelSubscriptionActivateRequest,
    actor: User = Depends(require_permission("subscriptions.manage")),
    db: Session = Depends(get_db),
):
    """Activate a hotel subscription for N calendar months."""
    from app.services.subscription_service import (
        activate_or_extend_subscription,
        evaluate_subscription_summary,
    )

    prop = db.get(Property, property_id)
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    sub = activate_or_extend_subscription(
        db,
        property_id=property_id,
        months=payload.months,
        action="activated",
        reason=payload.reason.strip(),
        actor_user_id=actor.id,
        actor_identifier=actor.email or actor.username,
    )
    return evaluate_subscription_summary(sub)


@router.post("/hotels/{property_id}/subscription/extend")
def extend_hotel_subscription(
    property_id: int,
    payload: HotelSubscriptionExtendRequest,
    actor: User = Depends(require_permission("subscriptions.manage")),
    db: Session = Depends(get_db),
):
    """Extend or renew a hotel subscription, preserving start_date."""
    from app.services.subscription_service import (
        activate_or_extend_subscription,
        evaluate_subscription_summary,
    )

    prop = db.get(Property, property_id)
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    sub = activate_or_extend_subscription(
        db,
        property_id=property_id,
        months=payload.months,
        action="extended",
        reason=payload.reason.strip(),
        actor_user_id=actor.id,
        actor_identifier=actor.email or actor.username,
    )
    return evaluate_subscription_summary(sub)


@router.get("/hotels/{property_id}/subscription/audit", response_model=list[HotelSubscriptionAuditOut])
def list_hotel_subscription_audit(
    property_id: int,
    _actor: User = Depends(require_permission("subscriptions.view")),
    db: Session = Depends(get_db),
):
    """List subscription audit history for a hotel."""
    from app.models import HotelSubscriptionAuditLog
    from app.services.subscription_service import has_subscription_tables

    if not has_subscription_tables(db):
        return []
    rows = list(
        db.scalars(
            select(HotelSubscriptionAuditLog)
            .where(HotelSubscriptionAuditLog.property_id == property_id)
            .order_by(HotelSubscriptionAuditLog.id.desc())
            .limit(50)
        )
    )
    return rows
