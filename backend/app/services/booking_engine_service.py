"""Shared service layer for Booking Engine hotel, availability, rate, and booking operations."""

from datetime import date, timedelta
from decimal import Decimal
from email.message import EmailMessage
import os
import smtplib
import threading
import time
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Booking,
    DailyInventory,
    DailyRate,
    Property,
    RatePlan,
    RoomType,
)

TAX_RATE = Decimal("0.12")
_METADATA_CACHE_TTL = 30.0
_METADATA_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_METADATA_LOCK = threading.Lock()


def clear_metadata_cache(property_id: int | None = None) -> None:
    """Clear cached static property metadata (all or for a specific property_id)."""
    with _METADATA_LOCK:
        if property_id is None:
            _METADATA_CACHE.clear()
        else:
            _METADATA_CACHE.pop(property_id, None)


def _get_property_metadata(db: Session, property_id: int) -> dict[str, Any]:
    """Return active Property, RoomType, and RatePlan metadata with a 30s in-memory cache."""
    now = time.monotonic()
    with _METADATA_LOCK:
        cached = _METADATA_CACHE.get(property_id)
        if cached is not None:
            expires_at, data = cached
            if now < expires_at:
                return data
            _METADATA_CACHE.pop(property_id, None)

    prop = (
        db.query(Property)
        .options(selectinload(Property.room_types).selectinload(RoomType.rate_plans))
        .filter(Property.id == property_id, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    room_types_meta = []
    for rt in prop.room_types:
        inv = rt.total_inventory if rt.total_inventory is not None else (rt.total_rooms or 0)
        plans_meta = [
            {
                "id": rp.id,
                "name": rp.name or rp.label or "Standard Rate",
                "meal_plan": rp.meal_plan or "EP",
                "base_rate": rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0),
                "raw_base_rate": rp.base_rate,
            }
            for rp in rt.rate_plans
        ]
        room_types_meta.append(
            {
                "id": rt.id,
                "name": rt.name,
                "total_inventory": inv,
                "rack_rate": rt.rack_rate or Decimal("0.00"),
                "max_guests": getattr(rt, "max_guests", None),
                "rate_plans": plans_meta,
            }
        )

    metadata = {
        "id": prop.id,
        "name": prop.name,
        "slug": prop.slug,
        "category": prop.category,
        "address_line1": prop.address_line1,
        "city": prop.city,
        "state": prop.state,
        "postal_code": prop.postal_code,
        "total_rooms": prop.total_rooms,
        "room_types": room_types_meta,
    }
    with _METADATA_LOCK:
        _METADATA_CACHE[property_id] = (time.monotonic() + _METADATA_CACHE_TTL, metadata)
    return metadata


def _get_room_inventory_for_date(
    db: Session, room: RoomType, stay_date: date, lock: bool = False
) -> int:
    """Return available rooms for a room type on a given stay date."""
    q = db.query(DailyInventory).filter(
        DailyInventory.room_type_id == room.id,
        DailyInventory.stay_date == stay_date,
    )
    if lock:
        q = q.with_for_update()
    inv = q.first()
    if inv is not None:
        return inv.available_rooms
    return room.total_inventory if room.total_inventory is not None else (room.total_rooms or 0)


def _get_rate_for_date(
    db: Session, plan: RatePlan, room: RoomType, stay_date: date
) -> Decimal:
    """Return nightly rate for a rate plan on a given stay date."""
    daily = (
        db.query(DailyRate)
        .filter(DailyRate.rate_plan_id == plan.id, DailyRate.stay_date == stay_date)
        .first()
    )
    if daily is not None:
        return Decimal(daily.rate)
    if plan.base_rate is not None:
        return Decimal(plan.base_rate)
    if room.rack_rate is not None:
        return Decimal(room.rack_rate)
    return Decimal("0.00")


def list_active_hotels(db: Session) -> list[dict[str, Any]]:
    """List all active hotels available for public booking."""
    props = db.query(Property).filter(Property.is_active.is_(True)).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "slug": p.slug,
            "category": p.category,
            "address_line1": p.address_line1,
            "city": p.city,
            "state": p.state,
            "postal_code": p.postal_code,
            "total_rooms": p.total_rooms,
        }
        for p in props
    ]


def get_hotel_details(db: Session, property_id: int) -> dict[str, Any]:
    """Fetch active hotel details, room types, and rate plans by property_id."""
    meta = _get_property_metadata(db, property_id)
    return {
        "id": meta["id"],
        "name": meta["name"],
        "slug": meta["slug"],
        "category": meta["category"],
        "address_line1": meta["address_line1"],
        "city": meta["city"],
        "state": meta["state"],
        "postal_code": meta["postal_code"],
        "total_rooms": meta["total_rooms"],
        "room_types": [
            {
                "id": rt["id"],
                "name": rt["name"],
                "total_inventory": rt["total_inventory"],
                "rack_rate": rt["rack_rate"],
                "rate_plans": [
                    {
                        "id": rp["id"],
                        "name": rp["name"],
                        "meal_plan": rp["meal_plan"],
                        "base_rate": rp["base_rate"],
                    }
                    for rp in rt["rate_plans"]
                ],
            }
            for rt in meta["room_types"]
        ],
    }


def search_room_availability(
    db: Session,
    property_id: int,
    check_in: date,
    check_out: date,
    adults: int = 1,
    children: int = 0,
    num_rooms: int = 1,
) -> list[dict[str, Any]]:
    """Search available rooms and date-based pricing for a property."""
    if check_in < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="check_in cannot be in the past",
        )
    if check_out <= check_in:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="check_out must be after check_in",
        )

    meta = _get_property_metadata(db, property_id)

    nights = (check_out - check_in).days
    stay_dates = [check_in + timedelta(days=i) for i in range(nights)]
    total_guests = adults + children

    room_ids = [r["id"] for r in meta["room_types"]]
    plan_ids = [rp["id"] for r in meta["room_types"] for rp in r["rate_plans"]]

    inv_map: dict[tuple[int, date], int] = {}
    if room_ids:
        inv_rows = (
            db.query(DailyInventory)
            .filter(
                DailyInventory.room_type_id.in_(room_ids),
                DailyInventory.stay_date.in_(stay_dates),
            )
            .all()
        )
        inv_map = {(row.room_type_id, row.stay_date): row.available_rooms for row in inv_rows}

    rate_map: dict[tuple[int, date], Decimal] = {}
    if plan_ids:
        rate_rows = (
            db.query(DailyRate)
            .filter(
                DailyRate.rate_plan_id.in_(plan_ids),
                DailyRate.stay_date.in_(stay_dates),
            )
            .all()
        )
        rate_map = {(row.rate_plan_id, row.stay_date): Decimal(row.rate) for row in rate_rows}

    results: list[dict[str, Any]] = []
    for room in meta["room_types"]:
        max_guests = room["max_guests"]
        if max_guests is not None and total_guests > int(max_guests) * num_rooms:
            continue

        default_inv = room["total_inventory"]
        min_avail = min(inv_map.get((room["id"], d), default_inv) for d in stay_dates)
        if min_avail < num_rooms:
            continue

        plans_out = []
        for rp in room["rate_plans"]:
            fallback_rate = (
                Decimal(rp["raw_base_rate"])
                if rp["raw_base_rate"] is not None
                else Decimal(room["rack_rate"])
            )
            total_room_price = sum(
                (rate_map.get((rp["id"], d), fallback_rate) for d in stay_dates),
                Decimal("0.00"),
            )
            avg_nightly = (total_room_price / nights).quantize(Decimal("0.01"))
            plans_out.append(
                {
                    "rate_plan_id": rp["id"],
                    "name": rp["name"],
                    "meal_plan": rp["meal_plan"],
                    "avg_nightly_rate": avg_nightly,
                    "total_room_price": total_room_price,
                }
            )

        if plans_out:
            results.append(
                {
                    "room_type_id": room["id"],
                    "name": room["name"],
                    "available_rooms": min_avail,
                    "nights": nights,
                    "rate_plans": plans_out,
                }
            )

    return results


def _generate_booking_reference(db: Session, created_date: date | None = None) -> str:
    """Generate sequential global booking reference in BE-YYYY/MM/DD-001 format."""
    ref_date = created_date or date.today()
    prefix = f"BE-{ref_date.strftime('%Y/%m/%d')}-"
    existing_refs = (
        db.query(Booking.booking_id)
        .filter(Booking.booking_id.like(f"{prefix}%"))
        .all()
    )
    max_seq = 0
    for (ref,) in existing_refs:
        if not ref or not ref.startswith(prefix):
            continue
        suffix = ref[len(prefix) :]
        if suffix.isdigit():
            max_seq = max(max_seq, int(suffix))
    return f"{prefix}{max_seq + 1:03d}"


def _send_booking_confirmation_email(booking_data: dict[str, Any]) -> None:
    """Send booking confirmation email to the guest if SMTP is configured."""
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    if not (smtp_host and smtp_user and smtp_password):
        return

    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()

    msg = EmailMessage()
    msg["Subject"] = f"Booking Confirmed - {booking_data['confirmation_token']} | {booking_data['property_name']}"
    msg["From"] = smtp_from
    msg["To"] = booking_data["customer_email"]
    msg.set_content(
        f"Dear {booking_data['customer_name']},\n\n"
        f"Your booking is confirmed!\n\n"
        f"Booking Reference: {booking_data['confirmation_token']}\n"
        f"Hotel: {booking_data['property_name']}\n"
        f"Room: {booking_data['room_name']} ({booking_data['rate_plan_name']})\n"
        f"Check-in: {booking_data['check_in']}\n"
        f"Check-out: {booking_data['check_out']}\n"
        f"Rooms: {booking_data['num_rooms']} | Guests: {booking_data['pax']}\n"
        f"Total Amount: INR {booking_data['total_price']}\n\n"
        f"Thank you for booking with us!\n"
    )
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    except Exception:
        # Do not fail confirmed booking if email delivery fails
        pass


def create_booking(db: Session, payload: Any) -> dict[str, Any]:
    """Create a public customer reservation with transactional inventory locking."""
    prop = (
        db.query(Property)
        .filter(Property.id == payload.property_id, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    nights = (payload.check_out - payload.check_in).days
    stay_dates = [payload.check_in + timedelta(days=i) for i in range(nights)]

    try:
        room = (
            db.query(RoomType)
            .filter(
                RoomType.id == payload.room_type_id,
                RoomType.property_id == payload.property_id,
            )
            .with_for_update()
            .first()
        )
        if not room:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found"
            )

        plan = (
            db.query(RatePlan)
            .filter(
                RatePlan.id == payload.rate_plan_id,
                RatePlan.room_type_id == room.id,
            )
            .first()
        )
        if not plan:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Rate plan not found"
            )

        # Lock and deduct inventory per stay date
        amount_before_tax = Decimal("0.00")
        for d in stay_dates:
            inv_row = (
                db.query(DailyInventory)
                .filter(
                    DailyInventory.room_type_id == room.id,
                    DailyInventory.stay_date == d,
                )
                .with_for_update()
                .first()
            )
            if inv_row is None:
                default_inv = (
                    room.total_inventory
                    if room.total_inventory is not None
                    else (room.total_rooms or 0)
                )
                inv_row = DailyInventory(
                    room_type_id=room.id,
                    stay_date=d,
                    available_rooms=default_inv,
                )
                db.add(inv_row)
                db.flush()

            if inv_row.available_rooms < payload.num_rooms:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Insufficient inventory for {room.name} on {d.isoformat()}",
                )
            inv_row.available_rooms -= payload.num_rooms
            amount_before_tax += _get_rate_for_date(db, plan, room, d) * payload.num_rooms

        tax = (amount_before_tax * TAX_RATE).quantize(Decimal("0.01"))
        total_price = amount_before_tax + tax

        max_attempts = 5
        booking = None
        for attempt in range(max_attempts):
            confirmation_token = _generate_booking_reference(db)
            if attempt > 0:
                prefix, seq_str = confirmation_token.rsplit("-", 1)
                confirmation_token = f"{prefix}-{int(seq_str) + attempt:03d}"

            booking = Booking(
                property_id=prop.id,
                room_type_id=room.id,
                rate_plan_id=plan.id,
                booking_id=confirmation_token,
                channel="Booking Engine",
                business_segment="Direct",
                customer_name=payload.customer_name.strip(),
                customer_email=payload.customer_email.strip(),
                customer_phone=payload.customer_phone.strip(),
                payment_mode=payload.payment_mode,
                state="new",
                checkin_date=payload.check_in,
                checkout_date=payload.check_out,
                num_room_nights=nights * payload.num_rooms,
                num_rooms=payload.num_rooms,
                pax=payload.adults + payload.children,
                meal_plan=plan.meal_plan or "EP",
                total_price=total_price,
                amount_before_tax=amount_before_tax,
                tax=tax,
                amount_after_tax=total_price,
                net_before_tax=amount_before_tax,
                net_after_tax=total_price,
                to_be_paid_by_customer=total_price,
                special_requests=payload.special_requests,
                payment_status="unpaid",
                inventory_deducted=True,
            )
            try:
                with db.begin_nested():
                    db.add(booking)
                    db.flush()
                break
            except IntegrityError:
                if attempt == max_attempts - 1:
                    raise

        db.commit()
        db.refresh(booking)

        result = {
            "confirmation_token": booking.booking_id,
            "property_id": prop.id,
            "property_name": prop.name,
            "room_type_id": room.id,
            "room_name": room.name,
            "rate_plan_id": plan.id,
            "rate_plan_name": plan.name or plan.label or "Standard Rate",
            "check_in": booking.checkin_date,
            "check_out": booking.checkout_date,
            "nights": nights,
            "num_rooms": booking.num_rooms,
            "pax": booking.pax,
            "customer_name": booking.customer_name,
            "customer_email": booking.customer_email,
            "customer_phone": booking.customer_phone,
            "amount_before_tax": booking.amount_before_tax,
            "tax": booking.tax,
            "total_price": booking.total_price,
            "state": booking.state,
            "payment_status": booking.payment_status,
            "payment_mode": booking.payment_mode,
        }
        _send_booking_confirmation_email(result)
        return result

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create booking",
        ) from exc


def get_booking_by_token(db: Session, confirmation_token: str) -> dict[str, Any]:
    """Fetch booking confirmation details using the unguessable confirmation token."""
    booking = db.query(Booking).filter(Booking.booking_id == confirmation_token).first()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    nights = (booking.checkout_date - booking.checkin_date).days
    return {
        "confirmation_token": booking.booking_id,
        "property_id": booking.property_id,
        "property_name": booking.property.name if booking.property else "",
        "room_type_id": booking.room_type_id,
        "room_name": booking.room_type.name if booking.room_type else "",
        "rate_plan_id": booking.rate_plan_id,
        "rate_plan_name": (
            booking.rate_plan.name or booking.rate_plan.label or "Standard Rate"
            if booking.rate_plan
            else "Standard Rate"
        ),
        "check_in": booking.checkin_date,
        "check_out": booking.checkout_date,
        "nights": nights,
        "num_rooms": booking.num_rooms,
        "pax": booking.pax,
        "customer_name": booking.customer_name,
        "customer_email": booking.customer_email,
        "customer_phone": booking.customer_phone,
        "amount_before_tax": booking.amount_before_tax,
        "tax": booking.tax,
        "total_price": booking.total_price,
        "state": booking.state,
        "payment_status": booking.payment_status,
        "payment_mode": booking.payment_mode,
    }
