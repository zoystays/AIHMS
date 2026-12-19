"""Inbound Aiosell Channel Manager booking webhook (book, modify, cancel)."""

import base64
from datetime import date, timedelta
from decimal import Decimal
import logging
import secrets
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.models import Booking, Property, RatePlan, RoomType
from app.routers.bookings import _adjust_inventory_for_stay, _parse_mealplan_and_occupancy

logger = logging.getLogger("aiosell.webhook")

router = APIRouter(prefix="/api/webhooks/aiosell", tags=["Aiosell Webhooks"])


class WebhookAddress(BaseModel):
    line1: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    zipCode: str | None = None


class WebhookGuest(BaseModel):
    firstName: str | None = None
    lastName: str | None = None
    email: str | None = None
    phone: str | None = None
    address: WebhookAddress | None = None


class WebhookAmount(BaseModel):
    amountAfterTax: float = 0.0
    amountBeforeTax: float = 0.0
    tax: float = 0.0
    currency: str | None = None


class WebhookOccupancy(BaseModel):
    adults: int = 1
    children: int = 0


class WebhookRoom(BaseModel):
    roomCode: str
    rateplanCode: str
    guestName: str | None = None
    occupancy: WebhookOccupancy | None = None


class AiosellBookingWebhookPayload(BaseModel):
    action: Literal["book", "modify", "cancel"]
    hotelCode: str
    channel: str = "OTA"
    bookingId: str = Field(..., min_length=1, max_length=64)
    cmBookingId: str | None = None
    bookedOn: str | None = None
    checkin: date
    checkout: date
    segment: str | None = None
    pah: bool | None = None
    amount: WebhookAmount | None = None
    guest: WebhookGuest | None = None
    rooms: list[WebhookRoom] = Field(default_factory=list)


def _verify_webhook_basic_auth(request: Request) -> None:
    expected_user = settings.aiosell_api_username.strip()
    expected_pass = settings.aiosell_api_password.strip()
    if not expected_user or not expected_pass:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook authentication credentials are not configured.",
        )

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Basic "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Basic authentication required.",
            headers={"WWW-Authenticate": "Basic"},
        )
    try:
        decoded = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
        username, password = decoded.split(":", 1)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Basic authentication header.",
            headers={"WWW-Authenticate": "Basic"},
        ) from exc

    if not (
        secrets.compare_digest(username, expected_user)
        and secrets.compare_digest(password, expected_pass)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook credentials.",
            headers={"WWW-Authenticate": "Basic"},
        )


def _stay_dates(checkin: date, checkout: date) -> list[date]:
    nights = (checkout - checkin).days
    if nights <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="checkout must be after checkin.",
        )
    return [checkin + timedelta(days=i) for i in range(nights)]


@router.post("/booking")
def receive_aiosell_booking_webhook(
    payload: AiosellBookingWebhookPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Receive Aiosell reservation webhooks (book, modify, cancel) via HTTP Basic Auth."""
    _verify_webhook_basic_auth(request)

    incoming_hc = payload.hotelCode.strip()
    prop = db.scalar(select(Property).where(Property.external_hotel_id == incoming_hc))
    if prop is None:
        configured_hc = settings.aiosell_hotel_code.strip()
        if configured_hc and incoming_hc.lower() != configured_hc.lower():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown hotelCode '{payload.hotelCode}'.",
            )
        prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not configured.")

    stay_dates = _stay_dates(payload.checkin, payload.checkout)
    existing = db.scalar(
        select(Booking)
        .where(Booking.booking_id == payload.bookingId)
        .options(selectinload(Booking.room_type))
    )

    if payload.action == "cancel":
        if existing is None:
            return {"success": True, "message": "Booking not found; nothing to cancel.", "bookingId": payload.bookingId}
        if existing.state != "cancelled":
            try:
                should_restore = existing.inventory_deducted and not existing.inventory_restored
                old_room_type = existing.room_type
                old_dates = _stay_dates(existing.checkin_date, existing.checkout_date) if should_restore else []
                old_num_rooms = existing.num_rooms
                existing.state = "cancelled"
                if should_restore:
                    existing.inventory_restored = True
                db.flush()
                if should_restore and old_room_type is not None:
                    _adjust_inventory_for_stay(db, old_room_type, old_dates, old_num_rooms)
                db.commit()
            except Exception:
                db.rollback()
                raise
        logger.info("Aiosell webhook cancel processed for bookingId=%s", payload.bookingId)
        return {"success": True, "message": "Booking cancelled.", "bookingId": payload.bookingId}

    if not payload.rooms:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="rooms array is required.")

    first_room = payload.rooms[0]
    reverse_room_map = {v: k for k, v in settings.aiosell_room_map_dict.items()}
    reverse_plan_map = {v: k for k, v in settings.aiosell_rateplan_map_dict.items()}
    internal_room_code = reverse_room_map.get(first_room.roomCode, first_room.roomCode)
    internal_plan_code = reverse_plan_map.get(first_room.rateplanCode, first_room.rateplanCode)

    room_type = db.scalar(
        select(RoomType).where(RoomType.property_id == prop.id, RoomType.code == internal_room_code)
    )
    if room_type is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown roomCode '{first_room.roomCode}'.",
        )
    rate_plan = db.scalar(
        select(RatePlan).where(
            RatePlan.room_type_id == room_type.id,
            RatePlan.code == internal_plan_code,
        )
    )
    if rate_plan is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown rateplanCode '{first_room.rateplanCode}'.",
        )

    guest = payload.guest
    addr = guest.address if guest else None
    full_name = (
        " ".join(p for p in [guest.firstName if guest else None, guest.lastName if guest else None] if p).strip()
        or first_room.guestName
        or "OTA Guest"
    )
    num_rooms = len(payload.rooms)
    pax = sum(
        ((r.occupancy.adults + r.occupancy.children) if r.occupancy else 1)
        for r in payload.rooms
    )
    meal_plan, occupancy_code = _parse_mealplan_and_occupancy(rate_plan.label, room_type.name, rate_plan.code)

    amt = payload.amount or WebhookAmount()
    total_dec = Decimal(str(round(amt.amountAfterTax, 2)))
    before_dec = Decimal(str(round(amt.amountBeforeTax or amt.amountAfterTax, 2)))
    tax_dec = Decimal(str(round(amt.tax, 2)))
    payment_mode = "Postpaid" if payload.pah else "Prepaid"

    if payload.action == "book" and existing is not None:
        return {"success": True, "message": "Booking already recorded.", "bookingId": payload.bookingId}

    if existing is None:
        _adjust_inventory_for_stay(db, room_type, stay_dates, -num_rooms)
        row = Booking(
            property_id=prop.id,
            room_type_id=room_type.id,
            rate_plan_id=rate_plan.id,
            booking_id=payload.bookingId,
            channel=payload.channel,
            business_segment=payload.segment or "OTA",
            customer_name=full_name,
            customer_email=(guest.email or "") if guest else "",
            customer_phone=(guest.phone or "") if guest else "",
            address_line1=addr.line1 if addr else None,
            city=addr.city if addr else None,
            state_name=addr.state if addr else None,
            country=addr.country if addr else None,
            zip_code=addr.zipCode if addr else None,
            payment_mode=payment_mode,
            payment_status="pending" if payload.pah else "paid",
            state="new",
            is_tentative=False,
            inventory_deducted=True,
            inventory_restored=False,
            checkin_date=payload.checkin,
            checkout_date=payload.checkout,
            num_room_nights=len(stay_dates) * num_rooms,
            num_rooms=num_rooms,
            pax=pax,
            meal_plan=meal_plan,
            occupancy_code=occupancy_code,
            total_price=total_dec,
            amount_before_tax=before_dec,
            tax=tax_dec,
            amount_after_tax=total_dec,
            net_before_tax=before_dec,
            net_after_tax=total_dec,
            to_be_paid_by_customer=total_dec if payload.pah else Decimal("0"),
            ota_to_pay_hotel=Decimal("0") if payload.pah else total_dec,
        )
        db.add(row)
        db.commit()
        logger.info("Aiosell webhook book processed for bookingId=%s", payload.bookingId)
        return {"success": True, "message": "Booking created.", "bookingId": payload.bookingId}

    from app.services.inventory_service import NON_CONSUMING_STATES

    same_inventory_footprint = (
        existing.room_type_id == room_type.id
        and existing.checkin_date == payload.checkin
        and existing.checkout_date == payload.checkout
        and existing.num_rooms == num_rooms
    )
    currently_active_deducted = (
        bool(existing.inventory_deducted)
        and not bool(existing.inventory_restored)
        and (existing.state or "").strip().lower() not in NON_CONSUMING_STATES
    )

    try:
        if not (same_inventory_footprint and currently_active_deducted):
            should_restore = bool(existing.inventory_deducted) and not bool(existing.inventory_restored)
            old_room_type = existing.room_type
            old_dates = _stay_dates(existing.checkin_date, existing.checkout_date) if should_restore else []
            old_num_rooms = existing.num_rooms

            # Exclude this booking from Sold counts during both old-date restoration and new-date deduction.
            existing.state = "cancelled"
            if should_restore:
                existing.inventory_restored = True
            db.flush()

            if should_restore and old_room_type is not None:
                _adjust_inventory_for_stay(db, old_room_type, old_dates, old_num_rooms)
            _adjust_inventory_for_stay(db, room_type, stay_dates, -num_rooms)

        existing.room_type_id = room_type.id
        existing.rate_plan_id = rate_plan.id
        existing.channel = payload.channel
        existing.customer_name = full_name
        existing.customer_email = (guest.email or "") if guest else ""
        existing.customer_phone = (guest.phone or "") if guest else ""
        existing.address_line1 = addr.line1 if addr else None
        existing.city = addr.city if addr else None
        existing.state_name = addr.state if addr else None
        existing.country = addr.country if addr else None
        existing.zip_code = addr.zipCode if addr else None
        existing.payment_mode = payment_mode
        existing.state = "modify"
        existing.inventory_deducted = True
        existing.inventory_restored = False
        existing.checkin_date = payload.checkin
        existing.checkout_date = payload.checkout
        existing.num_room_nights = len(stay_dates) * num_rooms
        existing.num_rooms = num_rooms
        existing.pax = pax
        existing.meal_plan = meal_plan
        existing.occupancy_code = occupancy_code
        existing.total_price = total_dec
        existing.amount_before_tax = before_dec
        existing.tax = tax_dec
        existing.amount_after_tax = total_dec
        existing.net_before_tax = before_dec
        existing.net_after_tax = total_dec
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info("Aiosell webhook modify processed for bookingId=%s", payload.bookingId)
    return {"success": True, "message": "Booking modified.", "bookingId": payload.bookingId}
