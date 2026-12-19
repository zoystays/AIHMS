"""API endpoints for Live Bookings listing, CSV/Excel export, creation, cancel, and no-show."""

import csv
import io
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.security import require_permission
from app.models import Booking, DailyInventory, DailyRate, Property, RatePlan, RoomType, User
from app.schemas import (
    BookingAmountBreakupOut,
    BookingMutationResponse,
    CreateBookingRequest,
    CreateReservationInfoResponse,
    CreateReservationPlanOut,
    CreateReservationRoomOut,
    LiveBookingOut,
    LiveBookingsListResponse,
)
from app.services.pricing import calculate_room_rate_with_extra_adults

OCCUPANCY_TO_GUESTS = {
    "S": 1,
    "D": 2,
    "T": 3,
    "Q": 4,
    "P": 5,
    "H": 6,
}

router = APIRouter(prefix="/api/bookings", tags=["Live Bookings"])

CSV_HEADERS = [
    "Channel",
    "Booking ID",
    "Guest Name",
    "Email",
    "Phone",
    "Payment",
    "Booked On",
    "Check-in",
    "Check-out",
    "Room",
    "Room Nights",
    "No of Rooms",
    "PAX",
    "Meal Plan",
    "Price(₹)",
    "Amount Before Tax",
    "Tax",
    "Amount After Tax",
    "Commission",
    "Commission %",
    "Net Amount (Before Tax)",
    "Net Amount (After Tax)",
    "TDS",
    "TCS",
    "To Be Paid By Customer",
    "OTA To Pay Hotel",
    "Hotel To Pay OTA",
    "Extra Charges",
]


def _get_primary_property(db: Session) -> Property:
    """Return the active property or raise 404 if database is unseeded."""
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No property configured in database. Run seed script first.",
        )
    return prop


def _parse_mealplan_and_occupancy(label: str, room_name: str, code: str) -> tuple[str, str]:
    """Extract mealplan and occupancy tokens from a rate plan label or code."""
    suffix = label
    if suffix.upper().startswith(room_name.upper()):
        suffix = suffix[len(room_name):].strip()
    if "," in suffix:
        mealplan, occupancy = suffix.split(",", 1)
        return mealplan.strip() or code.upper(), occupancy.strip() or "S"
    parts = code.split("-")
    if len(parts) == 2:
        return parts[0].upper(), parts[1].upper()
    return suffix or code.upper(), "S"


def _serialize_booking(row: Booking, today: date) -> LiveBookingOut:
    """Convert ORM Booking into LiveBookingOut with computed action flags."""
    can_cancel = row.state not in ("cancelled", "void", "expired") and row.checkout_date >= today
    eligible_no_show = row.state in ("new", "modify") and row.checkin_date <= today
    return LiveBookingOut(
        booking_id=row.booking_id,
        channel=row.channel,
        business_segment=row.business_segment,
        customer_name=row.customer_name,
        customer_email=row.customer_email,
        customer_phone=row.customer_phone,
        payment_mode=row.payment_mode,
        payment_status=row.payment_status,
        state=row.state,
        is_tentative=row.is_tentative,
        tentative_expires_at=row.tentative_expires_at,
        inventory_deducted=row.inventory_deducted,
        inventory_restored=row.inventory_restored,
        booked_on=row.booked_on,
        last_updated_at=row.last_updated_at,
        checkin_date=row.checkin_date,
        checkout_date=row.checkout_date,
        room_id=row.room_type.code,
        room_name=row.room_type.name,
        rate_plan_id=row.rate_plan.code,
        num_room_nights=row.num_room_nights,
        num_rooms=row.num_rooms,
        pax=row.pax,
        meal_plan=row.meal_plan,
        occupancy_code=row.occupancy_code,
        total_price=float(row.total_price),
        special_requests=row.special_requests,
        is_eligible_for_no_show=eligible_no_show,
        can_cancel=can_cancel,
        amount_breakup=BookingAmountBreakupOut(
            amount_before_tax=float(row.amount_before_tax),
            tax=float(row.tax),
            amount_after_tax=float(row.amount_after_tax),
            commission=float(row.commission),
            commission_pct=float(row.commission_pct),
            net_before_tax=float(row.net_before_tax),
            net_after_tax=float(row.net_after_tax),
            tds=float(row.tds),
            tcs=float(row.tcs),
            to_be_paid_by_customer=float(row.to_be_paid_by_customer),
            ota_to_pay_hotel=float(row.ota_to_pay_hotel),
            hotel_to_pay_ota=float(row.hotel_to_pay_ota),
            extra_charges=float(row.extra_charges),
        ),
    )


def _query_filtered_bookings(
    db: Session,
    prop_id: int,
    filter_by: str,
    from_date: date,
    to_date: date,
    cancelled: bool,
    keyword: str,
) -> list[Booking]:
    """Query MySQL bookings matching the selected filter, date range, state, and search text."""
    if to_date < from_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="To Date cannot be earlier than From Date.",
        )

    stmt = (
        select(Booking)
        .where(Booking.property_id == prop_id)
        .options(selectinload(Booking.room_type), selectinload(Booking.rate_plan))
    )

    today = date.today()
    if filter_by == "booking":
        from_dt = datetime.combine(from_date, datetime.min.time())
        to_dt_exclusive = datetime.combine(to_date + timedelta(days=1), datetime.min.time())
        stmt = stmt.where(
            Booking.booked_on >= from_dt,
            Booking.booked_on < to_dt_exclusive,
        )
    elif filter_by == "checkin":
        stmt = stmt.where(
            Booking.checkin_date >= from_date,
            Booking.checkin_date <= to_date,
        )
    elif filter_by == "checkout":
        stmt = stmt.where(
            Booking.checkout_date >= from_date,
            Booking.checkout_date <= to_date,
        )
    elif filter_by == "stay":
        stmt = stmt.where(
            Booking.checkin_date <= to_date,
            Booking.checkout_date >= from_date,
        )
    elif filter_by == "noshow":
        stmt = stmt.where(
            Booking.checkin_date >= from_date,
            Booking.checkin_date <= to_date,
            (Booking.state == "noshow")
            | (Booking.state.in_(["new", "modify"]) & (Booking.checkin_date <= today)),
        )

    if cancelled:
        stmt = stmt.where(Booking.state == "cancelled").order_by(Booking.last_updated_at.desc())
    else:
        stmt = stmt.where(Booking.state.notin_(["cancelled", "void", "expired"])).order_by(
            Booking.booked_on.desc(), Booking.id.desc()
        )

    rows = list(db.scalars(stmt))

    needle = keyword.strip().lower()
    if not needle:
        return rows

    matched: list[Booking] = []
    for row in rows:
        haystack = " ".join(
            [
                row.channel,
                row.booking_id,
                row.customer_name,
                row.customer_email,
                row.customer_phone,
                row.payment_mode,
                row.room_type.name,
                row.meal_plan,
                row.state,
            ]
        ).lower()
        if needle in haystack:
            matched.append(row)
    return matched


def _lock_and_ensure_inventory(
    db: Session,
    room_type: RoomType,
    stay_dates: list[date],
) -> dict[date, DailyInventory]:
    """Lock the RoomType and its DailyInventory rows for stay_dates inside the active transaction."""
    locked_room = db.scalar(
        select(RoomType).where(RoomType.id == room_type.id).with_for_update()
    )
    if locked_room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found.")

    existing = list(
        db.scalars(
            select(DailyInventory)
            .where(
                DailyInventory.room_type_id == locked_room.id,
                DailyInventory.stay_date.in_(stay_dates),
            )
            .with_for_update()
        )
    )
    inv_map = {row.stay_date: row for row in existing}
    missing_dates = [d for d in stay_dates if d not in inv_map]
    if missing_dates:
        from app.services.inventory_service import get_room_date_sold_and_blocked, room_total_count

        rt_total = room_total_count(locked_room)
        missing_rows = []
        for d in missing_dates:
            sold_cnt, blocked_cnt = get_room_date_sold_and_blocked(db, locked_room.property_id, locked_room.id, d)
            missing_rows.append(
                {
                    "room_type_id": locked_room.id,
                    "stay_date": d,
                    "available_rooms": max(0, rt_total - sold_cnt - blocked_cnt),
                }
            )
        dialect = (db.bind.dialect.name if db.bind is not None else "mysql").lower()
        if dialect in ("mysql", "mariadb"):
            stmt = mysql_insert(DailyInventory).values(missing_rows)
            stmt = stmt.on_duplicate_key_update(available_rooms=DailyInventory.available_rooms)
            db.execute(stmt)
        else:
            for row_vals in missing_rows:
                db.add(DailyInventory(**row_vals))
            db.flush()
        refreshed = list(
            db.scalars(
                select(DailyInventory)
                .where(
                    DailyInventory.room_type_id == locked_room.id,
                    DailyInventory.stay_date.in_(stay_dates),
                )
                .with_for_update()
            )
        )
        inv_map = {row.stay_date: row for row in refreshed}
    return inv_map


def _adjust_inventory_for_stay(
    db: Session,
    room_type: RoomType,
    stay_dates: list[date],
    delta: int,
    check_only: bool = False,
) -> None:
    """Validate and atomically deduct (delta < 0) or restore (delta > 0) daily_inventory."""
    if not stay_dates:
        return
    from app.services.inventory_service import get_room_date_sold_and_blocked, room_total_count

    inv_map = _lock_and_ensure_inventory(db, room_type, stay_dates)
    rt_total = room_total_count(room_type)

    if delta < 0:
        needed = -delta
        for d in stay_dates:
            row = inv_map[d]
            sold_cnt, blocked_cnt = get_room_date_sold_and_blocked(db, room_type.property_id, room_type.id, d)
            formula_avail = max(0, rt_total - sold_cnt - blocked_cnt)
            avail = max(0, min(formula_avail, int(row.available_rooms)))
            if avail < needed:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Insufficient inventory for {room_type.name} on {d.isoformat()}: "
                        f"requested {needed}, only {avail} available."
                    ),
                )
        if not check_only:
            for d in stay_dates:
                row = inv_map[d]
                sold_cnt, blocked_cnt = get_room_date_sold_and_blocked(db, room_type.property_id, room_type.id, d)
                formula_avail = max(0, rt_total - sold_cnt - blocked_cnt)
                avail = max(0, min(formula_avail, int(row.available_rooms)))
                row.available_rooms = max(0, avail - needed)
    elif delta > 0 and not check_only:
        for d in stay_dates:
            row = inv_map[d]
            sold_cnt, blocked_cnt = get_room_date_sold_and_blocked(db, room_type.property_id, room_type.id, d)
            max_restorable = max(0, rt_total - sold_cnt - blocked_cnt)
            current = max(0, int(row.available_rooms))
            row.available_rooms = min(max_restorable, current + delta)


def expire_tentative_bookings(db: Session) -> int:
    """Expire overdue tentative block bookings and restore their inventory exactly once."""
    now_dt = datetime.now()
    # Fast lock-free check before acquiring InnoDB FOR UPDATE row locks
    has_overdue = db.scalar(
        select(Booking.id)
        .where(
            Booking.is_tentative.is_(True),
            Booking.state == "tentative",
            Booking.tentative_expires_at.is_not(None),
            Booking.tentative_expires_at <= now_dt,
        )
        .limit(1)
    )
    if has_overdue is None:
        return 0

    expired_rows = list(
        db.scalars(
            select(Booking)
            .where(
                Booking.is_tentative.is_(True),
                Booking.state == "tentative",
                Booking.tentative_expires_at.is_not(None),
                Booking.tentative_expires_at <= now_dt,
            )
            .options(selectinload(Booking.room_type))
            .with_for_update()
        )
    )
    if not expired_rows:
        return 0

    try:
        to_restore: list[tuple[RoomType, list[date], int]] = []
        for booking in expired_rows:
            should_restore = booking.inventory_deducted and not booking.inventory_restored
            booking.state = "expired"
            booking.last_updated_at = now_dt
            if should_restore:
                booking.inventory_restored = True
                if booking.room_type is not None:
                    nights = (booking.checkout_date - booking.checkin_date).days
                    stay_dates = [
                        booking.checkin_date + timedelta(days=i) for i in range(max(0, nights))
                    ]
                    to_restore.append((booking.room_type, stay_dates, booking.num_rooms))
        db.flush()
        for room_type, stay_dates, num_rooms in to_restore:
            _adjust_inventory_for_stay(db, room_type, stay_dates, num_rooms)

        db.commit()
    except Exception:
        db.rollback()
        raise
    return len(expired_rows)


@router.get("/live", response_model=LiveBookingsListResponse)
def list_live_bookings(
    filter_by: Literal["booking", "checkin", "noshow", "stay", "checkout"] = Query(
        default="booking"
    ),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    cancelled: bool = Query(default=False),
    keyword: str = Query(default=""),
    _user: User = Depends(require_permission("live_bookings")),
    db: Session = Depends(get_db),
) -> LiveBookingsListResponse:
    """Return live bookings from MySQL filtered by date mode, date range, cancellation, and keyword."""
    expire_tentative_bookings(db)
    prop = _get_primary_property(db)
    today = date.today()
    effective_to = to_date or today
    effective_from = from_date or (effective_to - timedelta(days=7))

    rows = _query_filtered_bookings(
        db=db,
        prop_id=prop.id,
        filter_by=filter_by,
        from_date=effective_from,
        to_date=effective_to,
        cancelled=cancelled,
        keyword=keyword,
    )
    items = [_serialize_booking(row, today) for row in rows]
    return LiveBookingsListResponse(
        from_date=effective_from,
        to_date=effective_to,
        filter_by=filter_by,
        cancelled=cancelled,
        total=len(items),
        bookings=items,
    )


@router.get("/live/export")
def export_live_bookings_csv(
    filter_by: Literal["booking", "checkin", "noshow", "stay", "checkout"] = Query(
        default="booking"
    ),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    cancelled: bool = Query(default=False),
    keyword: str = Query(default=""),
    _user: User = Depends(require_permission("live_bookings")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Download filtered MySQL live bookings as live_bookings.csv matching AIHMS reference columns."""
    prop = _get_primary_property(db)
    expire_tentative_bookings(db)
    today = date.today()
    effective_to = to_date or today
    effective_from = from_date or (effective_to - timedelta(days=7))

    rows = _query_filtered_bookings(
        db=db,
        prop_id=prop.id,
        filter_by=filter_by,
        from_date=effective_from,
        to_date=effective_to,
        cancelled=cancelled,
        keyword=keyword,
    )

    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADERS)

    for row in rows:
        channel_name = "AIOSELL" if row.channel.upper() == "BUZZOTEL" else row.channel
        writer.writerow(
            [
                channel_name,
                row.booking_id,
                row.customer_name,
                row.customer_email,
                row.customer_phone,
                row.payment_mode,
                row.booked_on.strftime("%d %b %y %I:%M %p"),
                row.checkin_date.strftime("%d %b %y"),
                row.checkout_date.strftime("%d %b %y"),
                row.room_type.name,
                row.num_room_nights,
                row.num_rooms,
                row.pax,
                row.meal_plan.upper(),
                f"{float(row.total_price):.2f}",
                f"{float(row.amount_before_tax):.2f}",
                f"{float(row.tax):.2f}",
                f"{float(row.amount_after_tax):.2f}",
                f"{float(row.commission):.2f}",
                f"{float(row.commission_pct):.2f}",
                f"{float(row.net_before_tax):.2f}",
                f"{float(row.net_after_tax):.2f}",
                f"{float(row.tds):.2f}",
                f"{float(row.tcs):.2f}",
                f"{float(row.to_be_paid_by_customer):.2f}",
                f"{float(row.ota_to_pay_hotel):.2f}",
                f"{float(row.hotel_to_pay_ota):.2f}",
                f"{float(row.extra_charges):.2f}",
            ]
        )

    csv_bytes = buffer.getvalue().encode("utf-8")
    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="live_bookings.csv"'},
    )


@router.get("/live/create-info", response_model=CreateReservationInfoResponse)
def get_create_reservation_info(
    checkin_date: date = Query(default_factory=date.today),
    checkout_date: date | None = Query(default=None),
    _user: User = Depends(require_permission("create_reservation")),
    db: Session = Depends(get_db),
) -> CreateReservationInfoResponse:
    """Return MySQL room types, availability, mealplans, and stay rates for Create Reservation."""
    expire_tentative_bookings(db)
    prop = _get_primary_property(db)
    effective_checkout = checkout_date or (checkin_date + timedelta(days=1))
    if effective_checkout <= checkin_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Checkout Date must be after Checkin Date.",
        )

    nights = (effective_checkout - checkin_date).days
    stay_dates = [checkin_date + timedelta(days=i) for i in range(nights)]

    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    if not room_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No room types found for this property.",
        )

    room_ids = [rt.id for rt in room_types]
    plan_ids = [rp.id for rt in room_types for rp in rt.rate_plans]

    inv_rows = db.scalars(
        select(DailyInventory).where(
            DailyInventory.room_type_id.in_(room_ids),
            DailyInventory.stay_date >= checkin_date,
            DailyInventory.stay_date < effective_checkout,
        )
    )
    inv_map = {(row.room_type_id, row.stay_date): row.available_rooms for row in inv_rows}

    rate_map: dict[tuple[int, date], int] = {}
    if plan_ids:
        rate_rows = db.scalars(
            select(DailyRate).where(
                DailyRate.rate_plan_id.in_(plan_ids),
                DailyRate.stay_date >= checkin_date,
                DailyRate.stay_date < effective_checkout,
            )
        )
        rate_map = {(row.rate_plan_id, row.stay_date): row.rate for row in rate_rows}

    room_outputs: list[CreateReservationRoomOut] = []
    for rt in room_types:
        min_avail = min(
            max(0, min(rt.total_rooms, inv_map.get((rt.id, d), rt.total_rooms)))
            for d in stay_dates
        )
        sorted_plans = sorted(rt.rate_plans, key=lambda p: (p.sort_order, p.id))
        mealplans_seen: list[str] = []
        guests_seen: list[int] = []
        plan_outputs: list[CreateReservationPlanOut] = []

        for rp in sorted_plans:
            mealplan, occ_code = _parse_mealplan_and_occupancy(rp.label, rt.name, rp.code)
            num_guests = OCCUPANCY_TO_GUESTS.get(occ_code.upper(), 1)
            if mealplan not in mealplans_seen:
                mealplans_seen.append(mealplan)
            if num_guests not in guests_seen:
                guests_seen.append(num_guests)

            total_for_one_room = sum(rate_map.get((rp.id, d), rp.base_rate) for d in stay_dates)
            per_day = round(total_for_one_room / nights, 2)
            plan_outputs.append(
                CreateReservationPlanOut(
                    rate_plan_id=rp.code,
                    mealplan=mealplan,
                    occupancy_code=occ_code,
                    num_guests=num_guests,
                    per_day_rate=per_day,
                    total_rate=float(total_for_one_room),
                )
            )

        guests_seen.sort()
        room_outputs.append(
            CreateReservationRoomOut(
                room_id=rt.code,
                room_name=rt.name,
                max_available_rooms=min_avail,
                mealplans=mealplans_seen,
                guests_allowed=guests_seen,
                rateplans=plan_outputs,
            )
        )

    return CreateReservationInfoResponse(
        checkin_date=checkin_date,
        checkout_date=effective_checkout,
        nights=nights,
        rooms=room_outputs,
    )


def _resolve_authorized_booking_property(
    db: Session,
    user: User,
    requested_property_id: int | None = None,
) -> Property:
    """Resolve booking property from authenticated user context without defaulting to property 101."""
    from app.security import get_owner_properties, get_property_approval_status, normalize_role

    role_norm = normalize_role(user.role)
    if role_norm == "SUPER_ADMIN":
        target_id = requested_property_id if requested_property_id is not None else user.property_id
        if target_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="property_id is required for Super Admin booking creation.",
            )
        prop = db.scalar(select(Property).where(Property.id == target_id))
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Requested property not found.",
            )
        return prop

    if role_norm == "HOTEL_OWNER":
        owned = get_owner_properties(db, user)
        if not owned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No property is assigned to this user account.",
            )
        if requested_property_id is not None:
            matched = next((p for p in owned if p.id == requested_property_id), None)
            if matched is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied for requested property.",
                )
            approval = get_property_approval_status(db, matched)
            if approval != "approved":
                detail = (
                    "This property is pending Super Admin approval and cannot open the operational dashboard yet."
                    if approval == "pending"
                    else "This property has been rejected and cannot open the operational dashboard."
                )
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
            return matched
        approved_owned = [p for p in owned if get_property_approval_status(db, p) == "approved"]
        if not approved_owned:
            first_status = get_property_approval_status(db, owned[0])
            detail = (
                "This property is pending Super Admin approval and cannot open the operational dashboard yet."
                if first_status == "pending"
                else "No approved property is available for operational access."
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
        return approved_owned[0]

    prop = None
    if not bool(getattr(user, "needs_property_assignment", False)) and user.property_id is not None:
        prop = db.scalar(select(Property).where(Property.id == user.property_id))

    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No property is assigned to this user account.",
        )

    if requested_property_id is not None and requested_property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for requested property.",
        )
    return prop


@router.post("/live", response_model=BookingMutationResponse, status_code=status.HTTP_201_CREATED)
def create_live_booking(
    payload: CreateBookingRequest,
    _user: User = Depends(require_permission("create_reservation")),
    db: Session = Depends(get_db),
) -> BookingMutationResponse:
    """Create a reservation in MySQL using active room types, rate plans, and daily rates."""
    expire_tentative_bookings(db)
    prop = _resolve_authorized_booking_property(db, _user, payload.property_id)

    if payload.checkout_date <= payload.checkin_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Checkout date must be after Checkin date.",
        )

    room_type = db.scalar(
        select(RoomType).where(
            RoomType.property_id == prop.id,
            RoomType.code == payload.room_type_id,
        )
    )
    if room_type is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown room type '{payload.room_type_id}'.",
        )

    if payload.num_rooms > room_type.total_rooms:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Number of rooms cannot exceed {room_type.name} total rooms ({room_type.total_rooms}).",
        )

    rate_plan = db.scalar(
        select(RatePlan).where(
            RatePlan.property_id == prop.id,
            RatePlan.room_type_id == room_type.id,
            RatePlan.code == payload.rate_plan_id,
        )
    )
    if rate_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown rate plan '{payload.rate_plan_id}'.",
        )

    nights = (payload.checkout_date - payload.checkin_date).days
    stay_dates = [payload.checkin_date + timedelta(days=i) for i in range(nights)]

    rate_rows = db.scalars(
        select(DailyRate).where(
            DailyRate.rate_plan_id == rate_plan.id,
            DailyRate.stay_date >= payload.checkin_date,
            DailyRate.stay_date < payload.checkout_date,
        )
    )
    rate_map = {row.stay_date: row.rate for row in rate_rows}

    nightly_total = sum(rate_map.get(d, rate_plan.base_rate) for d in stay_dates)
    total_adults = payload.num_adults if payload.num_adults is not None else payload.pax
    max_guests_total = (getattr(room_type, "max_guests", 0) or 0) * payload.num_rooms
    if max_guests_total > 0 and (total_adults + payload.num_children) > max_guests_total:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Total guests ({total_adults + payload.num_children}) exceeds allowed "
                f"capacity ({max_guests_total}) for {payload.num_rooms} room(s)."
            ),
        )

    if payload.total_rate is not None:
        amount_before_tax = Decimal(str(payload.total_rate)).quantize(Decimal("0.01"))
    elif payload.per_day_rate is not None:
        amount_before_tax = Decimal(str(payload.per_day_rate * nights * payload.num_rooms)).quantize(
            Decimal("0.01")
        )
    else:
        base_amount = Decimal(nightly_total * payload.num_rooms).quantize(Decimal("0.01"))
        extra_adult_rate = int(getattr(room_type, "extra_adult_rate", 0) or 0)
        if payload.num_adults is not None and extra_adult_rate > 0:
            included_per_room = int(getattr(room_type, "included_adults", 2) or 2)
            if (rate_plan.code or "").lower().endswith("-d"):
                included_per_room = max(included_per_room, 2)
            per_room_adults = max(1, (total_adults + payload.num_rooms - 1) // payload.num_rooms)
            per_night_with_extra = calculate_room_rate_with_extra_adults(
                base_rate=Decimal("0.00"),
                total_adults=per_room_adults,
                included_adults=included_per_room,
                extra_adult_rate=extra_adult_rate,
                max_guests=0,
                num_children=0,
            )
            amount_before_tax = (base_amount + (per_night_with_extra * nights * payload.num_rooms)).quantize(
                Decimal("0.01")
            )
        else:
            amount_before_tax = base_amount

    tax = Decimal("0.00")
    amount_after_tax = amount_before_tax + tax
    partial_amt = Decimal(str(payload.partial_payment_amount or 0)).quantize(Decimal("0.01"))
    if partial_amt > amount_after_tax:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Partial payment amount cannot exceed total booking amount.",
        )

    to_be_paid_by_customer = (
        max(Decimal("0.00"), amount_after_tax - partial_amt)
        if payload.payment_mode == "Postpaid"
        else Decimal("0.00")
    )

    is_tentative = payload.expiration_mins is not None and payload.expiration_mins > 0
    now_dt = datetime.now()
    if is_tentative:
        booking_state = "tentative"
        tentative_expires_at = now_dt + timedelta(minutes=payload.expiration_mins)
        payment_status = (
            "pending_payment"
            if payload.send_payment_link
            else ("partial" if partial_amt > 0 else "pending")
        )
        should_deduct_inventory = True
    elif payload.send_payment_link or payload.payment_mode == "Prepaid":
        booking_state = "pending"
        tentative_expires_at = None
        payment_status = "pending_payment" if payload.send_payment_link else "pending_verification"
        should_deduct_inventory = False
    else:
        booking_state = "new"
        tentative_expires_at = None
        payment_status = "partial" if partial_amt > 0 else "unpaid"
        should_deduct_inventory = True

    meal_plan, occupancy_code = _parse_mealplan_and_occupancy(
        rate_plan.label, room_type.name, rate_plan.code
    )
    generated_id = f"AIHMS-{now_dt.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    segment = "Direct" if payload.channel.strip().upper() in ("DIRECT", "AIOSELL") else "OTA"

    booking = Booking(
        property_id=prop.id,
        room_type_id=room_type.id,
        rate_plan_id=rate_plan.id,
        booking_id=generated_id,
        channel=payload.channel.strip(),
        business_segment=segment,
        customer_name=payload.customer_name.strip(),
        customer_email=payload.customer_email.strip(),
        customer_phone=payload.customer_phone.strip(),
        payment_mode=payload.payment_mode,
        payment_status=payment_status,
        state=booking_state,
        is_tentative=is_tentative,
        tentative_expires_at=tentative_expires_at,
        inventory_deducted=should_deduct_inventory,
        inventory_restored=False,
        booked_on=now_dt,
        last_updated_at=now_dt,
        checkin_date=payload.checkin_date,
        checkout_date=payload.checkout_date,
        num_room_nights=nights * payload.num_rooms,
        num_rooms=payload.num_rooms,
        pax=payload.pax,
        meal_plan=meal_plan,
        occupancy_code=occupancy_code,
        total_price=amount_after_tax,
        amount_before_tax=amount_before_tax,
        tax=tax,
        amount_after_tax=amount_after_tax,
        commission=Decimal("0.00"),
        commission_pct=Decimal("0.00"),
        net_before_tax=amount_before_tax,
        net_after_tax=amount_after_tax,
        tds=Decimal("0.00"),
        tcs=Decimal("0.00"),
        to_be_paid_by_customer=to_be_paid_by_customer,
        ota_to_pay_hotel=Decimal("0.00"),
        hotel_to_pay_ota=Decimal("0.00"),
        extra_charges=Decimal("0.00"),
        booked_by=payload.booked_by.strip() if payload.booked_by else None,
        address_line1=payload.address_line1.strip() if payload.address_line1 else None,
        city=payload.city.strip() if payload.city else None,
        state_name=payload.state.strip() if payload.state else None,
        country=payload.country.strip() if payload.country else None,
        zip_code=payload.zip_code.strip() if payload.zip_code else None,
        discount_pct=Decimal(str(payload.discount_value or 0)).quantize(Decimal("0.01")),
        partial_payment_amount=partial_amt,
        partial_payment_mode=payload.partial_payment_mode.strip()
        if payload.partial_payment_mode
        else None,
        partial_payment_company=payload.partial_payment_company.strip()
        if payload.partial_payment_company
        else None,
        partial_payment_comments=payload.partial_payment_comments.strip()
        if payload.partial_payment_comments
        else None,
        expiration_mins=payload.expiration_mins,
        special_requests=payload.special_requests.strip() if payload.special_requests else None,
    )

    try:
        _adjust_inventory_for_stay(
            db,
            room_type,
            stay_dates,
            -payload.num_rooms,
            check_only=not should_deduct_inventory,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking = db.scalar(
            select(Booking)
            .where(Booking.id == booking.id)
            .options(selectinload(Booking.room_type), selectinload(Booking.rate_plan))
        )
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save booking to MySQL.",
        ) from exc

    if should_deduct_inventory:
        from app.services.php_inventory_sync import sync_property_inventory_to_php

        sync_property_inventory_to_php(
            db,
            property_id=prop.id,
            room_types=[room_type],
            target_dates=stay_dates,
        )

    if is_tentative:
        msg = "Tentative block created successfully"
    elif booking_state == "pending":
        msg = "Reservation saved as pending payment verification"
    else:
        msg = "Booking created successfully"

    return BookingMutationResponse(
        message=msg,
        booking=_serialize_booking(booking, date.today()),
    )


@router.patch("/live/{booking_id}/cancel", response_model=BookingMutationResponse)
def cancel_live_booking(
    booking_id: str,
    property_id: int | None = Query(default=None, ge=1),
    _user: User = Depends(require_permission("live_bookings")),
    db: Session = Depends(get_db),
) -> BookingMutationResponse:
    """Mark a booking as cancelled and atomically restore its booked inventory once."""
    expire_tentative_bookings(db)
    prop = _resolve_authorized_booking_property(db, _user, property_id)
    booking = db.scalar(
        select(Booking)
        .where(Booking.property_id == prop.id, Booking.booking_id == booking_id)
        .options(selectinload(Booking.room_type), selectinload(Booking.rate_plan))
        .with_for_update()
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    if booking.state in ("cancelled", "void"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Booking is already cancelled.",
        )
    if booking.state == "expired":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Expired tentative booking has already released inventory.",
        )

    try:
        restored_inventory = False
        should_restore = booking.inventory_deducted and not booking.inventory_restored
        booking.state = "cancelled"
        booking.last_updated_at = datetime.now()
        if should_restore:
            booking.inventory_restored = True
            restored_inventory = True
        db.flush()
        if should_restore:
            nights = (booking.checkout_date - booking.checkin_date).days
            stay_dates = [
                booking.checkin_date + timedelta(days=i) for i in range(max(0, nights))
            ]
            _adjust_inventory_for_stay(db, booking.room_type, stay_dates, booking.num_rooms)

        db.commit()
        db.refresh(booking)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel booking in MySQL.",
        ) from exc

    if restored_inventory and booking.room_type is not None:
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

    return BookingMutationResponse(
        message="Booking cancelled successfully",
        booking=_serialize_booking(booking, date.today()),
    )


@router.patch("/live/{booking_id}/no-show", response_model=BookingMutationResponse)
def mark_booking_no_show(
    booking_id: str,
    _user: User = Depends(require_permission("live_bookings")),
    db: Session = Depends(get_db),
) -> BookingMutationResponse:
    """Mark an eligible confirmed booking as NO-SHOW in MySQL without restoring inventory."""
    expire_tentative_bookings(db)
    prop = _get_primary_property(db)
    booking = db.scalar(
        select(Booking)
        .where(Booking.property_id == prop.id, Booking.booking_id == booking_id)
        .options(selectinload(Booking.room_type), selectinload(Booking.rate_plan))
        .with_for_update()
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    if booking.state == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cancelled booking cannot be marked as No-Show.",
        )
    if booking.state == "noshow":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Booking is already marked as No-Show.",
        )
    if booking.state not in ("new", "modify"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only confirmed active bookings can be marked as No-Show.",
        )
    if booking.checkin_date > date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Booking is not eligible for No-Show before check-in date.",
        )

    booking.state = "noshow"
    booking.last_updated_at = datetime.now()
    db.commit()
    db.refresh(booking)

    return BookingMutationResponse(
        message="Booking marked as No-Show",
        booking=_serialize_booking(booking, date.today()),
    )
