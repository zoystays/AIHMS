"""Strictly property-scoped APIs for Hotel Owner Dashboard."""

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, get_schema_capabilities
from app.models import (
    AuthSession,
    Booking,
    DailyInventory,
    HotelOwnership,
    HotelSetting,
    Property,
    RatePlan,
    RoomType,
    User,
)
from app.schemas import OnboardPropertyRequest, OnboardPropertyResponse
from app.security import (
    ONBOARD_ENTRY_COOKIE_NAME,
    cookie_security_params,
    create_onboard_entry_token,
    get_active_hotel_access_property_id,
    get_current_session,
    get_owner_properties,
    get_property_approval_status,
    normalize_role,
    resolve_hotel_context,
    revoke_onboard_entry_token,
    verify_onboard_entry_token,
)
from app.services.onboarding import (
    complete_property_onboarding,
    extract_original_meal_plan,
    extract_rate_plan_occupancy_code,
)

router = APIRouter(prefix="/api/hotel-admin", tags=["Hotel Owner Admin"])


def _resolve_owner_property(
    request: Request,
    property_id: int | None = Query(default=None),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> tuple[User, Property]:
    """Resolve the authorized property for Hotel Owner/Admin or Super Admin Hotel Access Mode."""
    user, session_row = session_ctx
    role_norm = normalize_role(user.role)
    if role_norm not in ("HOTEL_OWNER", "HOTEL_ADMIN_USER", "SUPER_ADMIN", "ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access Hotel Admin resources.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, user, session_row)
    prop = resolve_hotel_context(db, user, session_row, property_id, active_property_id=active_prop_id)
    return user, prop


@router.get("/owned-properties")
def owner_list_properties(
    request: Request,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return properties accessible to the authenticated Hotel Owner, Hotel Admin, or Super Admin."""
    user, session_row = session_ctx
    role_norm = normalize_role(user.role)
    if role_norm == "HOTEL_OWNER":
        props = get_owner_properties(db, user)
    elif role_norm in ("HOTEL_ADMIN_USER", "SUPER_ADMIN", "ADMIN"):
        active_prop_id = get_active_hotel_access_property_id(request, user, session_row)
        props = [resolve_hotel_context(db, user, session_row, None, active_property_id=active_prop_id)]
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access Hotel Admin resources.",
        )
    ownership_primary: dict[int, bool] = {}
    if get_schema_capabilities(db).has_hotel_ownerships:
        ownership_primary = {
            o.property_id: bool(o.is_primary)
            for o in db.scalars(
                select(HotelOwnership).where(HotelOwnership.user_id == user.id, HotelOwnership.status == "active")
            )
        }
    return {
        "properties": [
            {
                "property_id": p.id,
                "property_name": p.name,
                "city": p.city or "",
                "state": p.state or "",
                "category": getattr(p, "category", "") or "Hotel",
                "total_rooms": int(p.total_rooms or 0),
                "slug": p.slug or "",
                "is_primary": ownership_primary.get(p.id, idx == 0),
                "approval_status": get_property_approval_status(db, p),
                "is_active": bool(p.is_active),
            }
            for idx, p in enumerate(props)
        ]
    }


@router.post("/properties/onboard-entry")
def issue_owner_onboard_entry(
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
) -> dict[str, Any]:
    """Issue a short-lived, single-use HttpOnly entry token when HOTEL_OWNER clicks Add Hotel."""
    user, session_row = session_ctx
    if normalize_role(user.role) != "HOTEL_OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authenticated Hotel Owners can initiate additional-property onboarding.",
        )
    token, max_age = create_onboard_entry_token(user, session_row)
    secure_cookie, samesite = cookie_security_params(request)
    response.set_cookie(
        key=ONBOARD_ENTRY_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=secure_cookie,
        samesite=samesite,
        max_age=max_age,
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"authorized": True, "expires_in": max_age}


@router.get("/properties/onboard-entry/status")
def check_owner_onboard_entry_status(
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
) -> dict[str, Any]:
    """Check whether the current session holds a valid explicit Add Hotel entry authorization."""
    user, session_row = session_ctx
    response.headers["Cache-Control"] = "no-store"
    if not verify_onboard_entry_token(request, user, session_row, consume=False):
        return {"authorized": False}
    return {
        "authorized": True,
        "owner": {
            "full_name": user.full_name,
            "email": user.email,
            "phone_number": user.phone_number or "",
        },
    }


@router.delete("/properties/onboard-entry")
def clear_owner_onboard_entry(
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
) -> dict[str, bool]:
    """Clear/revoke any temporary Add Hotel entry authorization on cancel or exit."""
    user, session_row = session_ctx
    revoke_onboard_entry_token(request, user, session_row)
    secure_cookie, samesite = cookie_security_params(request)
    response.delete_cookie(
        key=ONBOARD_ENTRY_COOKIE_NAME,
        path="/",
        secure=secure_cookie,
        samesite=samesite,
    )
    response.headers["Cache-Control"] = "no-store"
    return {"cleared": True}


@router.post(
    "/properties/onboard",
    response_model=OnboardPropertyResponse,
    status_code=status.HTTP_201_CREATED,
)
def owner_onboard_additional_property(
    payload: OnboardPropertyRequest,
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> OnboardPropertyResponse:
    """Register an additional property under the authenticated HOTEL_OWNER account."""
    user, session_row = session_ctx
    if normalize_role(user.role) != "HOTEL_OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authenticated Hotel Owners can add properties to their account.",
        )
    if not verify_onboard_entry_token(request, user, session_row, consume=True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing, expired, or already used Add Hotel authorization. Please click Add Hotel from My Hotels.",
        )
    secure_cookie, samesite = cookie_security_params(request)
    response.delete_cookie(
        key=ONBOARD_ENTRY_COOKIE_NAME,
        path="/",
        secure=secure_cookie,
        samesite=samesite,
    )
    country = (payload.country_code or "IN").strip().upper()
    if country != "IN":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only India (IN) is supported for hotel onboarding.",
        )
    currency = (payload.currency or "INR").strip().upper()
    if currency != "INR":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only INR currency is supported for hotel onboarding.",
        )
    timezone_val = (payload.timezone or "Asia/Kolkata").strip()
    if timezone_val != "Asia/Kolkata":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only Asia/Kolkata timezone is supported for hotel onboarding.",
        )
    payload.country_code = "IN"
    payload.currency = "INR"
    payload.timezone = "Asia/Kolkata"
    payload.owner = None
    return complete_property_onboarding(
        db=db,
        payload=payload,
        creator_user_id=user.id,
        target_property=None,
        auto_commit=True,
        existing_owner=user,
    )


class OwnerProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone_number: str = Field(default="", max_length=40)


class OwnerBookingStatusRequest(BaseModel):
    state: Literal["confirmed", "cancelled", "no_show", "checked_in", "checked_out"]


def _collect_property_bookings(db: Session, prop: Property) -> list[dict[str, Any]]:
    """Collect bookings and reservations strictly for a single property."""
    orm_rows = list(
        db.scalars(
            select(Booking)
            .where(Booking.property_id == prop.id)
            .options(selectinload(Booking.room_type))
            .order_by(Booking.booked_on.desc(), Booking.id.desc())
        )
    )
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for b in orm_rows:
        seen.add(b.booking_id)
        items.append(
            {
                "id": f"bk-{b.id}",
                "booking_id": b.booking_id,
                "property_id": prop.id,
                "property_name": prop.name,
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
                "payment_status": b.payment_status,
                "state": b.state,
            }
        )

    res_rows = db.execute(
        text(
            """
            SELECT
                r.reservation_id, r.booking_reference, r.property_id,
                COALESCE(c.name, 'Direct') AS channel,
                r.guest_name, r.guest_email, r.guest_phone,
                r.check_in_date, r.check_out_date, r.nights,
                r.total_adults, r.total_children,
                r.gross_total_amount, r.ota_commission_amount, r.net_property_revenue,
                r.payment_status, r.booking_status
            FROM reservations r
            LEFT JOIN ota_channels c ON c.channel_id = r.channel_id
            WHERE r.property_id = :pid
            ORDER BY r.created_at DESC
            """
        ),
        {"pid": prop.id},
    ).mappings().all()

    for r in res_rows:
        if r["booking_reference"] in seen:
            continue
        items.append(
            {
                "id": f"res-{r['reservation_id']}",
                "booking_id": r["booking_reference"],
                "property_id": prop.id,
                "property_name": prop.name,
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
                "payment_status": r["payment_status"] or "pending",
                "state": r["booking_status"] or "confirmed",
            }
        )

    return items


@router.get("/dashboard")
def owner_dashboard(
    property_id: int | None = Query(default=None),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return dashboard KPIs strictly for the authenticated owner's property."""
    _user, prop = ctx
    if property_id is not None and property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for requested property.",
        )

    today = date.today()
    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
            .order_by(RoomType.sort_order.asc(), RoomType.id.asc())
        )
    )
    rt_ids = [rt.id for rt in room_types]
    end_day = today + timedelta(days=6)
    inv_map: dict[tuple[int, date], int] = {}
    if rt_ids:
        for inv in db.scalars(
            select(DailyInventory).where(
                DailyInventory.room_type_id.in_(rt_ids),
                DailyInventory.stay_date >= today,
                DailyInventory.stay_date <= end_day,
            )
        ):
            inv_map[(inv.room_type_id, inv.stay_date)] = inv.available_rooms

    total_rooms = sum(
        rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        for rt in room_types
    )
    available_today = sum(
        max(
            0,
            min(
                rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0),
                inv_map.get(
                    (rt.id, today),
                    rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0),
                ),
            ),
        )
        for rt in room_types
    )
    occupied_today = max(0, total_rooms - available_today)
    occupancy_pct = round((occupied_today / total_rooms) * 100, 1) if total_rooms > 0 else 0.0

    live_count, live_revenue = db.execute(
        select(
            func.count(Booking.id),
            func.coalesce(
                func.sum(
                    case((Booking.state != "cancelled", Booking.amount_after_tax), else_=0)
                ),
                0,
            ),
        ).where(Booking.property_id == prop.id)
    ).one()
    total_bookings = int(live_count or 0)
    total_revenue = float(live_revenue or 0.0)

    try:
        legacy_row = db.execute(
            text(
                """
                SELECT
                    COUNT(*) AS cnt,
                    COALESCE(SUM(CASE WHEN LOWER(COALESCE(booking_status, '')) <> 'cancelled' THEN COALESCE(gross_total_amount, 0) ELSE 0 END), 0) AS rev
                FROM reservations
                WHERE property_id = :property_id
                """
            ),
            {"property_id": prop.id},
        ).mappings().first()
        if legacy_row:
            total_bookings += int(legacy_row["cnt"] or 0)
            total_revenue += float(legacy_row["rev"] or 0.0)
    except SQLAlchemyError:
        pass

    recent_live = list(
        db.scalars(
            select(Booking)
            .where(Booking.property_id == prop.id)
            .options(selectinload(Booking.room_type))
            .order_by(Booking.booked_on.desc(), Booking.id.desc())
            .limit(5)
        )
    )
    seen_booking_ids: set[str] = set()
    recent_bookings: list[dict[str, Any]] = []
    for b in recent_live:
        seen_booking_ids.add(b.booking_id)
        recent_bookings.append(
            {
                "id": f"bk-{b.id}",
                "booking_id": b.booking_id,
                "property_id": prop.id,
                "property_name": prop.name,
                "channel": b.channel,
                "customer_name": b.customer_name,
                "customer_email": b.customer_email,
                "customer_phone": b.customer_phone,
                "room_name": b.room_type.name if b.room_type else "",
                "checkin_date": b.checkin_date.isoformat() if b.checkin_date else "",
                "checkout_date": b.checkout_date.isoformat() if b.checkout_date else "",
                "num_room_nights": b.num_room_nights,
                "pax": b.pax,
                "amount_after_tax": float(b.amount_after_tax or 0),
                "commission": float(b.commission or 0),
                "net_after_tax": float(b.net_after_tax or 0),
                "payment_status": b.payment_status,
                "state": b.state,
            }
        )

    if len(recent_bookings) < 5:
        try:
            res_rows = db.execute(
                text(
                    """
                    SELECT
                        r.reservation_id, r.booking_reference, r.property_id,
                        COALESCE(c.name, 'Direct') AS channel,
                        r.guest_name, r.guest_email, r.guest_phone,
                        r.check_in_date, r.check_out_date, r.nights,
                        r.total_adults, r.total_children,
                        r.gross_total_amount, r.ota_commission_amount, r.net_property_revenue,
                        r.payment_status, r.booking_status
                    FROM reservations r
                    LEFT JOIN ota_channels c ON c.channel_id = r.channel_id
                    WHERE r.property_id = :pid
                    ORDER BY r.created_at DESC
                    LIMIT :lim
                    """
                ),
                {"pid": prop.id, "lim": 5},
            ).mappings().all()
            for r in res_rows:
                ref = r["booking_reference"]
                if ref in seen_booking_ids:
                    continue
                ci = r["check_in_date"]
                co = r["check_out_date"]
                recent_bookings.append(
                    {
                        "id": f"res-{r['reservation_id']}",
                        "booking_id": ref or f"RES-{r['reservation_id']}",
                        "property_id": prop.id,
                        "property_name": prop.name,
                        "channel": r["channel"] or "Direct",
                        "customer_name": r["guest_name"] or "Guest",
                        "customer_email": r["guest_email"] or "",
                        "customer_phone": r["guest_phone"] or "",
                        "room_name": "Assigned Room",
                        "checkin_date": ci.isoformat() if hasattr(ci, "isoformat") else str(ci or "")[:10],
                        "checkout_date": co.isoformat() if hasattr(co, "isoformat") else str(co or "")[:10],
                        "num_room_nights": int(r["nights"] or 1),
                        "pax": int((r["total_adults"] or 1) + (r["total_children"] or 0)),
                        "amount_after_tax": float(r["gross_total_amount"] or 0),
                        "commission": float(r["ota_commission_amount"] or 0),
                        "net_after_tax": float(r["net_property_revenue"] or 0),
                        "payment_status": r["payment_status"] or "pending",
                        "state": r["booking_status"] or "confirmed",
                    }
                )
                if len(recent_bookings) >= 5:
                    break
        except SQLAlchemyError:
            pass

    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    from app.models import HotelSetting

    tz_name = "Asia/Kolkata"
    try:
        setting = db.query(HotelSetting).filter(HotelSetting.property_id == prop.id).first()
        if setting and getattr(setting, "timezone", None):
            tz_name = setting.timezone
    except SQLAlchemyError:
        pass
    try:
        prop_tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        try:
            prop_tz = ZoneInfo("Asia/Kolkata")
        except ZoneInfoNotFoundError:
            prop_tz = timezone(timedelta(hours=5, minutes=30))

    today_local = datetime.now(prop_tz).date()
    month_start = today_local.replace(day=1)

    excluded_states = {"cancelled", "canceled", "void", "expired", "no_show", "noshow"}
    todays_bookings = 0
    todays_earning = 0.0
    todays_check_out = 0
    todays_check_in = 0
    current_month_bookings = 0
    current_month_earning = 0.0
    todays_bookings_table = []
    pending_checkins = 0
    pending_checkouts = 0
    pending_be_reservations = 0

    try:
        prop_bookings = (
            db.query(Booking)
            .filter(Booking.property_id == prop.id)
            .order_by(Booking.id.desc())
            .all()
        )
        seen_booking_ids = set()
        for b in prop_bookings:
            if b.id in seen_booking_ids:
                continue
            seen_booking_ids.add(b.id)
            state_norm = (b.state or "").strip().lower()
            if state_norm in excluded_states:
                continue

            booked_local_date = None
            if getattr(b, "booked_on", None):
                dt = b.booked_on
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                booked_local_date = dt.astimezone(prop_tz).date()

            amount_val = float(getattr(b, "total_price", 0.0) or 0.0)

            if booked_local_date == today_local:
                todays_bookings += 1
                todays_earning += amount_val

            if booked_local_date and month_start <= booked_local_date <= today_local:
                current_month_bookings += 1
                current_month_earning += amount_val

            if b.checkin_date == today_local:
                todays_check_in += 1
                if state_norm in {"confirmed", "tentative", "pending"}:
                    pending_checkins += 1

            if b.checkout_date == today_local:
                todays_check_out += 1
                if state_norm in {"checked_in", "in_house"}:
                    pending_checkouts += 1

            if state_norm in {"tentative", "pending"} and (b.channel or "").strip().lower() in {
                "booking engine",
                "booking_engine",
                "website",
                "direct",
            }:
                pending_be_reservations += 1

            if booked_local_date == today_local or b.checkin_date == today_local:
                room_name = b.room_type.name if getattr(b, "room_type", None) else "-"
                todays_bookings_table.append({
                    "id": b.id,
                    "booking_id": b.booking_id or f"BK-{b.id}",
                    "source": b.channel or "Direct",
                    "guest_name": b.customer_name or "-",
                    "check_in": str(b.checkin_date) if b.checkin_date else "-",
                    "check_out": str(b.checkout_date) if b.checkout_date else "-",
                    "room_name": room_name,
                    "room_assigned": getattr(b, "assigned_room_number", None) or "Unassigned",
                    "status": b.state or "confirmed",
                })
    except SQLAlchemyError:
        pass

    todays_tasks = []
    if pending_checkins > 0:
        todays_tasks.append({
            "id": "pending-checkins",
            "title": f"{pending_checkins} pending check-in(s) today",
            "category": "Front Desk",
            "status": "pending",
        })
    if pending_checkouts > 0:
        todays_tasks.append({
            "id": "pending-checkouts",
            "title": f"{pending_checkouts} pending check-out(s) today",
            "category": "Front Desk",
            "status": "pending",
        })
    from urllib.parse import quote
    checkout_bookings = db.scalars(
        select(Booking).where(
            Booking.property_id == prop.id,
            Booking.checkout_date == today_local,
        )
    ).all()
    for b in checkout_bookings:
        b_state = str(getattr(b, "state", "") or "").strip().lower()
        if b_state in {"cancelled", "expired", "checked_out", "checked-out", "no_show"}:
            continue
        if b_state == "tentative" and getattr(b, "hold_expires_at", None) and b.hold_expires_at <= datetime.utcnow():
            continue
        if getattr(b, "checkout_date", None) == today_local:
            ref = (
                getattr(b, "booking_reference", None)
                or getattr(b, "reservation_id", None)
                or f"BK-{b.id}"
            )
            guest = (getattr(b, "customer_name", None) or "Guest").strip()
            todays_tasks.append({
                "id": f"checkout-{b.id}",
                "title": f"CREATE CHECKOUT FOR: {guest.upper()} (ID: {ref})",
                "category": "Check-out",
                "status": "pending",
                "booking_id": b.id,
                "booking_reference": ref,
                "guest_name": guest,
                "checkout_date": today_local.isoformat(),
                "route": f"/property/reservations?search={quote(str(ref), safe='')}",
            })

    if pending_be_reservations > 0:
        todays_tasks.append({
            "id": "pending-be",
            "title": f"{pending_be_reservations} pending Booking Engine reservation(s)",
            "category": "Booking Engine",
            "status": "pending",
        })
    if not getattr(prop, "external_hotel_id", None):
        todays_tasks.append({
            "id": "missing-ota-mapping",
            "title": "Channel Manager external hotel ID is not mapped",
            "category": "Channel Manager",
            "status": "attention",
        })

    return {
        "property": {"id": prop.id, "name": prop.name, "city": prop.city},
        "summary": {
            "total_rooms": total_rooms,
            "available_today": available_today,
            "occupied_today": occupied_today,
            "occupancy_pct": occupancy_pct,
            "total_bookings": total_bookings,
            "total_revenue": total_revenue,
            "room_categories": len(room_types),
        },
        "kpis": {
            "todays_bookings": todays_bookings,
            "todays_earning": round(todays_earning, 2),
            "todays_check_out": todays_check_out,
            "todays_check_in": todays_check_in,
            "current_month_bookings": current_month_bookings,
            "current_month_earning": round(current_month_earning, 2),
        },
        "system_updates": [],
        "todays_tasks": todays_tasks,
        "todays_bookings_table": todays_bookings_table,
        "recent_bookings": recent_bookings[:5],
    }


@router.get("/property")
def owner_property_details(
    property_id: int | None = Query(default=None),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return assigned property details and settings."""
    _user, prop = ctx
    if property_id is not None and property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for requested property.",
        )
    hs = db.scalar(select(HotelSetting).where(HotelSetting.property_id == prop.id))
    return {
        "hotel_id": prop.id,
        "property_code": prop.property_code,
        "name": prop.name,
        "city": prop.city,
        "is_active": bool(prop.is_active),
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
    }


@router.get("/rooms")
def owner_rooms(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return room categories and today's availability for the owner's property only."""
    _user, prop = ctx
    today = date.today()
    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .order_by(RoomType.sort_order.asc(), RoomType.id.asc())
        )
    )
    rt_ids = [rt.id for rt in room_types]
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
    for rt in room_types:
        rt_total = rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        avail = max(0, min(rt_total, inv_map.get(rt.id, rt_total)))
        items.append(
            {
                "id": rt.id,
                "code": rt.code or rt.room_type_code or f"RT-{rt.id}",
                "name": rt.name,
                "total_rooms": rt_total,
                "available_today": avail,
            }
        )
    return {"property_id": prop.id, "property_name": prop.name, "rooms": items}


@router.get("/rates")
def owner_rates(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return rate plans for the owner's property only."""
    _user, prop = ctx
    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
            .order_by(RoomType.sort_order.asc(), RoomType.id.asc())
        )
    )
    plans = []
    for rt in room_types:
        for rp in sorted(rt.rate_plans, key=lambda p: (p.sort_order or 0, p.id)):
            plans.append(
                {
                    "id": rp.id,
                    "room_name": rt.name,
                    "room_code": rt.code or rt.room_type_code or f"RT-{rt.id}",
                    "code": rp.code or rp.rate_plan_code or f"RP-{rp.id}",
                    "rate_plan_code": rp.rate_plan_code or rp.code or f"RP-{rp.id}",
                    "label": rp.label or rp.name or rp.meal_plan or f"Plan #{rp.id}",
                    "meal_plan": extract_original_meal_plan(rp),
                    "base_rate": rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0),
                }
            )
    return {"property_id": prop.id, "property_name": prop.name, "rates": plans}


class BaseRateUpdateItem(BaseModel):
    rate_plan_id: int = Field(..., ge=1)
    base_rate: int = Field(..., ge=0, le=10000000)


class BaseRatesUpdateRequest(BaseModel):
    updates: list[BaseRateUpdateItem] = Field(..., min_length=1, max_length=200)


@router.put("/rates/base")
def update_owner_base_rates(
    payload: BaseRatesUpdateRequest,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update Base Rate for selected rate plans strictly within the authenticated property."""
    _user, prop = ctx
    requested_ids = {item.rate_plan_id for item in payload.updates}
    plans = list(
        db.scalars(
            select(RatePlan)
            .join(RoomType, RoomType.id == RatePlan.room_type_id)
            .where(RoomType.property_id == prop.id, RatePlan.id.in_(requested_ids))
        )
    )
    plans_by_id = {rp.id: rp for rp in plans}

    missing = [item.rate_plan_id for item in payload.updates if item.rate_plan_id not in plans_by_id]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Rate plan {missing[0]} not found for this property.",
        )

    for item in payload.updates:
        plans_by_id[item.rate_plan_id].base_rate = item.base_rate

    db.commit()

    from app.services import booking_engine_service

    booking_engine_service.clear_metadata_cache(prop.id)
    return {
        "message": "Base rates updated successfully.",
        "property_id": prop.id,
        "updated": len(payload.updates),
    }


@router.get("/bookings")
def owner_bookings(
    search: str = Query(default=""),
    status_filter: str = Query(default="all"),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return reservations strictly for the owner's assigned property."""
    _user, prop = ctx
    items = _collect_property_bookings(db, prop)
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
        ]
    return {"property_id": prop.id, "property_name": prop.name, "total": len(items), "bookings": items}


@router.patch("/bookings/{booking_id}/status")
def owner_update_booking_status(
    booking_id: str,
    payload: OwnerBookingStatusRequest,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update booking status only if the booking belongs to the owner's property."""
    _user, prop = ctx
    orm_booking = db.scalar(select(Booking).where(Booking.booking_id == booking_id))
    if orm_booking is not None:
        if orm_booking.property_id != prop.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        orm_booking.state = "noshow" if payload.state == "no_show" else payload.state
        db.commit()
        return {"booking_id": orm_booking.booking_id, "state": orm_booking.state}

    res_row = db.execute(
        text("SELECT reservation_id, property_id FROM reservations WHERE booking_reference = :ref"),
        {"ref": booking_id},
    ).mappings().first()
    if res_row is not None:
        if int(res_row["property_id"]) != prop.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        db.execute(
            text("UPDATE reservations SET booking_status = :st WHERE booking_reference = :ref AND property_id = :pid"),
            {"st": payload.state, "ref": booking_id, "pid": prop.id},
        )
        db.commit()
        return {"booking_id": booking_id, "state": payload.state}

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")


def _normalize_booking_engine_status(raw_state: str | None) -> str:
    s = (raw_state or "").strip().lower()
    if s in ("new", "pending"):
        return "pending"
    if s in ("confirmed", "cancelled"):
        return s
    return s or "pending"


def _serialize_booking_engine_row(b: Booking, prop: Property) -> dict[str, Any]:
    norm_status = _normalize_booking_engine_status(b.state)
    today = date.today()
    can_confirm = norm_status == "pending"
    can_cancel = norm_status == "pending" or (
        norm_status == "confirmed" and b.checkout_date >= today
    )
    return {
        "id": f"bk-{b.id}",
        "booking_id": b.booking_id,
        "property_id": prop.id,
        "property_name": prop.name,
        "channel": b.channel,
        "customer_name": b.customer_name,
        "customer_email": b.customer_email,
        "customer_phone": b.customer_phone,
        "room_name": b.room_type.name if b.room_type else "",
        "room_code": (b.room_type.code or b.room_type.room_type_code or "") if b.room_type else "",
        "rate_plan_name": (b.rate_plan.name or b.rate_plan.label or "") if b.rate_plan else "",
        "meal_plan": b.meal_plan or (extract_original_meal_plan(b.rate_plan) if b.rate_plan else ""),
        "occupancy_code": b.occupancy_code
        or (extract_rate_plan_occupancy_code(b.rate_plan) if b.rate_plan else "")
        or "",
        "checkin_date": b.checkin_date.isoformat(),
        "checkout_date": b.checkout_date.isoformat(),
        "num_rooms": b.num_rooms,
        "num_room_nights": b.num_room_nights,
        "pax": b.pax,
        "amount_before_tax": float(b.amount_before_tax),
        "tax": float(b.tax),
        "amount_after_tax": float(b.amount_after_tax),
        "total_price": float(b.total_price),
        "payment_mode": b.payment_mode,
        "payment_status": b.payment_status,
        "state": b.state,
        "status": norm_status,
        "booked_on": b.booked_on.isoformat() if b.booked_on else "",
        "can_confirm": can_confirm,
        "can_cancel": can_cancel,
    }


@router.get("/booking-engine/bookings")
def owner_booking_engine_bookings(
    search: str = Query(default=""),
    status_filter: str = Query(default="all"),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return Booking Engine bookings strictly for the selected authorized property."""
    from app.routers.bookings import expire_tentative_bookings

    user, prop = ctx
    expire_tentative_bookings(db)

    orm_rows = list(
        db.scalars(
            select(Booking)
            .where(
                Booking.property_id == prop.id,
                func.lower(Booking.channel) == "booking engine",
            )
            .options(selectinload(Booking.room_type), selectinload(Booking.rate_plan))
            .order_by(Booking.booked_on.desc(), Booking.id.desc())
        )
    )
    items = [_serialize_booking_engine_row(b, prop) for b in orm_rows]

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
            or q in b["customer_email"].lower()
            or q in b["room_name"].lower()
        ]

    return {
        "property_id": prop.id,
        "property_name": prop.name,
        "read_only": normalize_role(user.role) != "HOTEL_OWNER",
        "total": len(items),
        "bookings": items,
    }


def _get_owned_booking_engine_booking(
    db: Session,
    user: User,
    prop: Property,
    booking_id: str,
) -> Booking:
    if normalize_role(user.role) != "HOTEL_OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the authenticated Hotel Owner can confirm or cancel Booking Engine bookings.",
        )
    booking = db.scalar(
        select(Booking)
        .where(Booking.booking_id == booking_id)
        .options(selectinload(Booking.room_type), selectinload(Booking.rate_plan))
        .with_for_update()
    )
    if booking is None or (booking.channel or "").strip().lower() != "booking engine":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking Engine booking not found.",
        )
    if booking.property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for requested property booking.",
        )
    return booking


@router.post("/booking-engine/bookings/{booking_id}/confirm")
def owner_confirm_booking_engine_booking(
    booking_id: str,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Confirm an eligible Pending Booking Engine booking for the owner's selected property."""
    from app.routers.bookings import _adjust_inventory_for_stay, expire_tentative_bookings

    user, prop = ctx
    expire_tentative_bookings(db)
    booking = _get_owned_booking_engine_booking(db, user, prop, booking_id)

    norm_status = _normalize_booking_engine_status(booking.state)
    if norm_status == "confirmed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Booking is already confirmed.",
        )
    if norm_status in ("cancelled", "void", "expired") or booking.state in ("cancelled", "void", "expired"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cancelled or expired bookings cannot be confirmed.",
        )
    if norm_status != "pending":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Booking in '{booking.state}' state cannot be confirmed.",
        )

    try:
        deducted_now = False
        if not booking.inventory_deducted and booking.room_type is not None:
            nights = (booking.checkout_date - booking.checkin_date).days
            stay_dates = [
                booking.checkin_date + timedelta(days=i) for i in range(max(0, nights))
            ]
            _adjust_inventory_for_stay(db, booking.room_type, stay_dates, -booking.num_rooms)
            booking.inventory_deducted = True
            deducted_now = True
        booking.state = "confirmed"
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to confirm booking.",
        ) from exc

    if deducted_now and booking.room_type is not None:
        from app.services.php_inventory_sync import sync_property_inventory_to_php

        nights = (booking.checkout_date - booking.checkin_date).days
        stay_dates = [
            booking.checkin_date + timedelta(days=i) for i in range(max(0, nights))
        ]
        sync_property_inventory_to_php(
            db,
            property_id=prop.id,
            room_types=[booking.room_type],
            target_dates=stay_dates,
        )

    return {"booking_id": booking.booking_id, "state": booking.state, "status": "confirmed"}


@router.post("/booking-engine/bookings/{booking_id}/cancel")
def owner_cancel_booking_engine_booking(
    booking_id: str,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cancel an eligible Booking Engine booking and atomically restore inventory once."""
    from app.routers.bookings import _adjust_inventory_for_stay, expire_tentative_bookings

    user, prop = ctx
    expire_tentative_bookings(db)
    booking = _get_owned_booking_engine_booking(db, user, prop, booking_id)

    norm_status = _normalize_booking_engine_status(booking.state)
    if norm_status in ("cancelled", "void", "expired") or booking.state in ("cancelled", "void", "expired"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Booking is already cancelled.",
        )
    if norm_status == "confirmed" and booking.checkout_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Completed stays cannot be cancelled.",
        )
    if norm_status not in ("pending", "confirmed"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Booking in '{booking.state}' state cannot be cancelled.",
        )

    try:
        restored_now = False
        should_restore = (
            booking.inventory_deducted
            and not booking.inventory_restored
            and booking.room_type is not None
        )
        booking.state = "cancelled"
        if should_restore:
            booking.inventory_restored = True
            restored_now = True
        db.flush()
        if should_restore:
            nights = (booking.checkout_date - booking.checkin_date).days
            stay_dates = [
                booking.checkin_date + timedelta(days=i) for i in range(max(0, nights))
            ]
            _adjust_inventory_for_stay(db, booking.room_type, stay_dates, booking.num_rooms)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel booking.",
        ) from exc

    if restored_now and booking.room_type is not None:
        from app.services.php_inventory_sync import sync_property_inventory_to_php

        nights = (booking.checkout_date - booking.checkin_date).days
        stay_dates = [
            booking.checkin_date + timedelta(days=i) for i in range(max(0, nights))
        ]
        sync_property_inventory_to_php(
            db,
            property_id=prop.id,
            room_types=[booking.room_type],
            target_dates=stay_dates,
        )

    return {"booking_id": booking.booking_id, "state": booking.state, "status": "cancelled"}


@router.get("/guests")
def owner_guests(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return unique guests derived strictly from the owner's property bookings."""
    _user, prop = ctx
    bookings = _collect_property_bookings(db, prop)
    guest_map: dict[str, dict[str, Any]] = {}
    for b in bookings:
        key = (b["customer_email"] or b["customer_phone"] or b["customer_name"]).lower()
        if key not in guest_map:
            guest_map[key] = {
                "name": b["customer_name"],
                "email": b["customer_email"],
                "phone": b["customer_phone"],
                "stays": 0,
                "total_spent": 0.0,
                "last_checkin": b["checkin_date"],
            }
        guest_map[key]["stays"] += 1
        if b["state"] != "cancelled":
            guest_map[key]["total_spent"] += b["amount_after_tax"]
    return {"property_id": prop.id, "guests": list(guest_map.values())}


@router.get("/reports")
def owner_reports(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return revenue and channel analytics strictly for the owner's property."""
    _user, prop = ctx
    bookings = _collect_property_bookings(db, prop)
    active_bookings = [b for b in bookings if b["state"] != "cancelled"]
    total_revenue = sum(b["amount_after_tax"] for b in active_bookings)
    total_commission = sum(b["commission"] for b in active_bookings)
    net_revenue = sum(b["net_after_tax"] for b in active_bookings)
    total_nights = sum(b["num_room_nights"] for b in active_bookings)
    adr = round(total_revenue / total_nights, 2) if total_nights > 0 else 0.0

    channels: dict[str, dict[str, Any]] = {}
    for b in active_bookings:
        ch = b["channel"] or "Direct"
        if ch not in channels:
            channels[ch] = {"channel": ch, "bookings": 0, "revenue": 0.0}
        channels[ch]["bookings"] += 1
        channels[ch]["revenue"] += b["amount_after_tax"]

    return {
        "property_id": prop.id,
        "property_name": prop.name,
        "summary": {
            "total_bookings": len(active_bookings),
            "total_revenue": total_revenue,
            "total_commission": total_commission,
            "net_revenue": net_revenue,
            "adr": adr,
        },
        "channels": list(channels.values()),
    }


@router.get("/profile")
def owner_get_profile(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
) -> dict[str, Any]:
    """Return authenticated owner profile (never includes password_hash)."""
    user, prop = ctx
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number or "",
        "role": user.role,
        "property_id": prop.id,
        "property_name": prop.name,
    }


@router.put("/profile")
def owner_update_profile(
    payload: OwnerProfileUpdateRequest,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Allow owner to update only their own name and phone (never role or property_id)."""
    user, prop = ctx
    user.full_name = payload.full_name.strip()
    user.phone_number = payload.phone_number.strip()
    db.commit()
    return {
        "message": "Profile updated successfully.",
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number,
        "role": user.role,
        "property_id": prop.id,
        "property_name": prop.name,
    }


@router.get("/booking-engine/settings")
def owner_get_booking_engine_settings(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Fetch property-scoped Booking Engine CMS settings for the Hotel Owner."""
    from app.services.booking_engine_cms import get_property_cms_settings

    _user, prop = ctx
    return get_property_cms_settings(db, prop)


@router.put("/booking-engine/settings")
def owner_update_booking_engine_settings(
    payload: dict[str, Any] = Body(...),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update property-scoped Booking Engine CMS settings for the authorized Hotel Owner."""
    from app.services.booking_engine_cms import upsert_property_cms_settings

    user, prop = ctx
    if normalize_role(user.role) not in ("HOTEL_OWNER", "SUPER_ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Hotel Owner or Super Admin can update Booking Engine settings.",
        )
    return upsert_property_cms_settings(db, prop=prop, user=user, payload=payload)


@router.post("/booking-engine/media")
def owner_upload_booking_engine_media(
    payload: dict[str, Any] = Body(...),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
) -> dict[str, str]:
    """Upload a property-scoped image for the Booking Engine."""
    from app.services.booking_engine_cms import save_property_media_base64

    user, prop = ctx
    if normalize_role(user.role) not in ("HOTEL_OWNER", "SUPER_ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Hotel Owner or Super Admin can upload Booking Engine media.",
        )
    return save_property_media_base64(
        prop.id,
        content_type=str(payload.get("content_type") or ""),
        data_base64=str(payload.get("data_base64") or ""),
    )


@router.delete("/booking-engine/media/{filename}")
def owner_delete_booking_engine_media(
    filename: str,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
) -> dict[str, str]:
    """Delete an uploaded property-scoped Booking Engine image."""
    from app.services.booking_engine_cms import delete_property_media_file

    user, prop = ctx
    if normalize_role(user.role) not in ("HOTEL_OWNER", "SUPER_ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Hotel Owner or Super Admin can delete Booking Engine media.",
        )
    delete_property_media_file(prop.id, filename)
    return {"message": "Media deleted."}


# ── OTA Management (strict HOTEL_OWNER only) ────────────────────────────────

@router.get("/ota/credentials")
def get_ota_credentials_endpoint(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import list_ota_credentials, require_strict_hotel_owner

    user, prop = ctx
    require_strict_hotel_owner(user)
    return {"credentials": list_ota_credentials(db, prop=prop), "property_id": prop.id}


@router.post("/ota/credentials", status_code=201)
def create_ota_credential_endpoint(
    payload: dict,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import create_ota_credential, require_strict_hotel_owner

    user, prop = ctx
    require_strict_hotel_owner(user)
    return create_ota_credential(db, prop=prop, payload=payload)


@router.put("/ota/credentials/{credential_id}")
def update_ota_credential_endpoint(
    credential_id: int,
    payload: dict,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import require_strict_hotel_owner, update_ota_credential

    user, prop = ctx
    require_strict_hotel_owner(user)
    return update_ota_credential(db, prop=prop, credential_id=credential_id, payload=payload)


@router.get("/ota/room-mappings")
def get_ota_room_mappings_endpoint(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import get_ota_room_mappings, require_strict_hotel_owner

    user, prop = ctx
    require_strict_hotel_owner(user)
    return get_ota_room_mappings(db, prop=prop)


@router.put("/ota/room-mappings")
def save_ota_room_mappings_endpoint(
    payload: dict,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import require_strict_hotel_owner, upsert_ota_room_mappings

    user, prop = ctx
    require_strict_hotel_owner(user)
    items = payload.get("mappings") if isinstance(payload, dict) else []
    return upsert_ota_room_mappings(db, prop=prop, items=items or [])


@router.get("/ota/rate-plan-mappings")
def get_ota_rate_plan_mappings_endpoint(
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import get_ota_rate_plan_mappings, require_strict_hotel_owner

    user, prop = ctx
    require_strict_hotel_owner(user)
    return get_ota_rate_plan_mappings(db, prop=prop)


@router.put("/ota/rate-plan-mappings")
def save_ota_rate_plan_mappings_endpoint(
    payload: dict,
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
):
    from app.services.ota_service import require_strict_hotel_owner, upsert_ota_rate_plan_mappings

    user, prop = ctx
    require_strict_hotel_owner(user)
    items = payload.get("mappings") if isinstance(payload, dict) else []
    return upsert_ota_rate_plan_mappings(db, prop=prop, items=items or [])


def _map_room_chart_status(booking: Booking, today: date) -> str:
    raw = str(getattr(booking, "state", "") or "").strip().lower()
    if raw in {"checked_out", "checked-out"}:
        return "checked_out"
    if raw in {"checked_in", "checked-in", "in_house", "in-house"}:
        return "in_house"
    if raw in {"tentative", "hold", "on_hold"}:
        return "hold_booking"
    if getattr(booking, "checkin_date", None) == today:
        return "check_in"
    if getattr(booking, "checkout_date", None) == today:
        return "check_out"
    return "booking"


@router.get("/room-chart")
def get_hotel_room_chart(
    start_date: date | None = Query(default=None),
    days: int = Query(default=15, ge=7, le=31),
    ctx: tuple[User, Property] = Depends(_resolve_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return room types, physical rooms, daily availability, bookings, and blocks for Room Chart."""
    from app.models import Booking, DailyInventory, PhysicalRoom, RoomBlock
    from app.services.inventory_service import (
        compute_room_inventory_metrics,
        has_room_blocks_table,
        room_total_count,
    )

    _user, prop = ctx

    today = date.today()
    chart_start = start_date or today
    dates = [chart_start + timedelta(days=offset) for offset in range(days)]
    chart_end = dates[-1]

    room_types = db.scalars(
        select(RoomType).where(RoomType.property_id == prop.id).order_by(RoomType.id.asc())
    ).all()
    room_ids = [rt.id for rt in room_types]

    physical_rooms = (
        db.scalars(
            select(PhysicalRoom)
            .where(PhysicalRoom.property_id == prop.id)
            .order_by(PhysicalRoom.room_type_id.asc(), PhysicalRoom.room_number.asc())
        ).all()
        if room_ids
        else []
    )
    rooms_by_type: dict[int, list[dict[str, Any]]] = {}
    for pr in physical_rooms:
        rooms_by_type.setdefault(pr.room_type_id, []).append(
            {
                "id": pr.id,
                "room_number": pr.room_number,
                "floor_label": pr.floor_label,
                "housekeeping_status": pr.housekeeping_status,
            }
        )

    inv_map: dict[tuple[int, date], int] = {}
    if room_ids:
        inv_rows = db.scalars(
            select(DailyInventory).where(
                DailyInventory.room_type_id.in_(room_ids),
                DailyInventory.stay_date >= chart_start,
                DailyInventory.stay_date <= chart_end,
            )
        ).all()
        for row in inv_rows:
            inv_map[(row.room_type_id, row.stay_date)] = int(row.available_rooms or 0)

    metrics = compute_room_inventory_metrics(db, prop.id, room_types, dates, inv_map)

    rt_payload = []
    for rt in room_types:
        total_rooms = room_total_count(rt)
        daily_summary = {}
        for d in dates:
            key = (rt.id, d)
            d_iso = d.isoformat()
            daily_summary[d_iso] = {
                "total": total_rooms,
                "sold": int(metrics["sold"].get(key, 0)),
                "blocked": int(metrics["blocked"].get(key, 0)),
                "available": int(metrics["available"].get(key, total_rooms)),
            }
        rt_payload.append(
            {
                "id": rt.id,
                "code": rt.code,
                "name": rt.name,
                "total_rooms": total_rooms,
                "physical_rooms": rooms_by_type.get(rt.id, []),
                "daily_summary": daily_summary,
            }
        )

    bookings = db.scalars(
        select(Booking)
        .where(
            Booking.property_id == prop.id,
            Booking.checkin_date <= chart_end,
            Booking.checkout_date > chart_start,
        )
        .order_by(Booking.checkin_date.asc(), Booking.id.asc())
    ).all()

    from datetime import datetime
    now_dt = datetime.utcnow()
    booking_payload = []
    for b in bookings:
        raw_status = str(b.state or "").strip().lower()
        if raw_status in {"cancelled", "expired"}:
            continue
        if raw_status == "tentative" and b.hold_expires_at and b.hold_expires_at <= now_dt:
            continue
        booking_payload.append(
            {
                "id": b.id,
                "booking_reference": getattr(b, "booking_reference", None) or getattr(b, "reservation_id", None) or f"BK-{b.id}",
                "room_type_id": b.room_type_id,
                "room_type_code": getattr(b, "room_type_code", None),
                "room_number": getattr(b, "room_number", None),
                "guest_name": b.customer_name,
                "guest_phone": b.customer_phone,
                "checkin_date": b.checkin_date.isoformat(),
                "checkout_date": b.checkout_date.isoformat(),
                "num_rooms": int(b.num_rooms or 1),
                "status": raw_status,
                "chart_status": _map_room_chart_status(b, today),
                "source": b.channel or "Direct",
                "total_amount": float(b.total_amount) if getattr(b, "total_amount", None) is not None else None,
            }
        )

    block_payload = []
    if has_room_blocks_table(db):
        blocks = db.scalars(
            select(RoomBlock)
            .where(
                RoomBlock.property_id == prop.id,
                RoomBlock.status == "active",
                RoomBlock.start_date <= chart_end,
                RoomBlock.end_date > chart_start,
            )
            .order_by(RoomBlock.start_date.asc(), RoomBlock.id.asc())
        ).all()
        pr_num_by_id = {pr.id: pr.room_number for pr in physical_rooms}
        for blk in blocks:
            pr_id = getattr(blk, "physical_room_id", None)
            block_payload.append(
                {
                    "id": blk.id,
                    "room_type_id": blk.room_type_id,
                    "physical_room_id": pr_id,
                    "room_number": pr_num_by_id.get(pr_id) if pr_id is not None else None,
                    "start_date": blk.start_date.isoformat(),
                    "end_date": blk.end_date.isoformat(),
                    "blocked_rooms": int(blk.quantity or 1),
                    "reason": blk.reason or "Blocked",
                }
            )

    return {
        "property_id": prop.id,
        "property_name": prop.name,
        "start_date": chart_start.isoformat(),
        "days": days,
        "dates": [d.isoformat() for d in dates],
        "room_types": rt_payload,
        "bookings": booking_payload,
        "blocks": block_payload,
    }
