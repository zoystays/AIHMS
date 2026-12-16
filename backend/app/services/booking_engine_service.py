"""Shared service layer for Booking Engine hotel, availability, rate, and booking operations."""

from datetime import date, timedelta
from decimal import Decimal
import secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import (
    Booking,
    DailyInventory,
    DailyRate,
    Property,
    RatePlan,
    RoomType,
)

TAX_RATE = Decimal("0.12")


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
    prop = (
        db.query(Property)
        .filter(Property.id == property_id, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    room_types_out = []
    for rt in prop.room_types:
        inv = rt.total_inventory if rt.total_inventory is not None else (rt.total_rooms or 0)
        plans_out = [
            {
                "id": rp.id,
                "name": rp.name or rp.label or "Standard Rate",
                "meal_plan": rp.meal_plan or "EP",
                "base_rate": rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0),
            }
            for rp in rt.rate_plans
        ]
        room_types_out.append(
            {
                "id": rt.id,
                "name": rt.name,
                "total_inventory": inv,
                "rack_rate": rt.rack_rate or Decimal("0.00"),
                "rate_plans": plans_out,
            }
        )

    return {
        "id": prop.id,
        "name": prop.name,
        "slug": prop.slug,
        "category": prop.category,
        "address_line1": prop.address_line1,
        "city": prop.city,
        "state": prop.state,
        "postal_code": prop.postal_code,
        "total_rooms": prop.total_rooms,
        "room_types": room_types_out,
    }


def search_room_availability(
    db: Session,
    property_id: int,
    check_in: date,
    check_out: date,
) -> list[dict[str, Any]]:
    """Search available rooms and date-based pricing for a property."""
    if check_out <= check_in:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="check_out must be after check_in",
        )

    prop = (
        db.query(Property)
        .filter(Property.id == property_id, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    nights = (check_out - check_in).days
    stay_dates = [check_in + timedelta(days=i) for i in range(nights)]

    results: list[dict[str, Any]] = []
    for room in prop.room_types:
        min_avail = min(_get_room_inventory_for_date(db, room, d) for d in stay_dates)
        if min_avail <= 0:
            continue

        plans_out = []
        for rp in room.rate_plans:
            total_room_price = sum(
                (_get_rate_for_date(db, rp, room, d) for d in stay_dates),
                Decimal("0.00"),
            )
            avg_nightly = (total_room_price / nights).quantize(Decimal("0.01"))
            plans_out.append(
                {
                    "rate_plan_id": rp.id,
                    "name": rp.name or rp.label or "Standard Rate",
                    "meal_plan": rp.meal_plan or "EP",
                    "avg_nightly_rate": avg_nightly,
                    "total_room_price": total_room_price,
                }
            )

        if plans_out:
            results.append(
                {
                    "room_type_id": room.id,
                    "name": room.name,
                    "available_rooms": min_avail,
                    "nights": nights,
                    "rate_plans": plans_out,
                }
            )

    return results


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
        confirmation_token = f"BE-{secrets.token_urlsafe(16)}"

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
        db.add(booking)
        db.commit()
        db.refresh(booking)

        return {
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
