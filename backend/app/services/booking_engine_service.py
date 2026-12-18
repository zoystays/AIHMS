"""Shared service layer for Booking Engine hotel, availability, rate, and booking operations."""

from datetime import date, timedelta
from decimal import Decimal
from email.message import EmailMessage
import logging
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

_METADATA_CACHE_TTL = 30.0
_METADATA_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_SLUG_CACHE: dict[str, tuple[float, int]] = {}
_METADATA_LOCK = threading.Lock()
logger = logging.getLogger(__name__)


def clear_metadata_cache(property_id: int | None = None) -> None:
    """Clear cached static property metadata (all or for a specific property_id)."""
    with _METADATA_LOCK:
        if property_id is None:
            _METADATA_CACHE.clear()
            _SLUG_CACHE.clear()
        else:
            _METADATA_CACHE.pop(property_id, None)


def resolve_hotel_slug(db: Session, slug: str) -> int:
    """Resolve an active hotel slug to property_id with a 30s in-memory cache."""
    key = slug.strip().lower()
    now = time.monotonic()
    with _METADATA_LOCK:
        cached = _SLUG_CACHE.get(key)
        if cached is not None:
            expires_at, pid = cached
            if now < expires_at:
                return pid
            _SLUG_CACHE.pop(key, None)

    prop = (
        db.query(Property.id)
        .filter(Property.slug == slug, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    with _METADATA_LOCK:
        _SLUG_CACHE[key] = (time.monotonic() + _METADATA_CACHE_TTL, prop[0])
    return prop[0]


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
                "max_adults": getattr(rt, "max_adults", None),
                "max_children": getattr(rt, "max_children", None),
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
        "tax_rate": float(prop.tax_rate) if getattr(prop, "tax_rate", None) is not None else None,
        "star_rating": float(prop.star_rating) if getattr(prop, "star_rating", None) is not None else None,
        "check_in_time": str(prop.check_in_time) if getattr(prop, "check_in_time", None) else None,
        "check_out_time": str(prop.check_out_time) if getattr(prop, "check_out_time", None) else None,
        "gallery_images": [],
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


def resolve_effective_tax_rate(prop: Property, nightly_unit_rate: Decimal) -> Decimal:
    """Return property-specific tax_rate if configured, else centralized GST slab rate."""
    from app.config import settings
    if prop.tax_rate is not None:
        return Decimal(str(prop.tax_rate))
    threshold = Decimal(str(settings.gst_slab_threshold))
    if nightly_unit_rate <= threshold:
        return Decimal(str(settings.gst_lower_slab_rate))
    return Decimal(str(settings.gst_upper_slab_rate))


def get_hotel_details(db: Session, property_id: int) -> dict[str, Any]:
    """Fetch active hotel details, room types, and rate plans by property_id."""
    from app.models import PropertyAddon, PropertyGalleryImage
    gallery_rows = (
        db.query(PropertyGalleryImage)
        .filter(PropertyGalleryImage.property_id == property_id)
        .order_by(PropertyGalleryImage.is_primary.desc(), PropertyGalleryImage.sort_order.asc(), PropertyGalleryImage.id.asc())
        .all()
    )
    addon_rows = (
        db.query(PropertyAddon)
        .filter(PropertyAddon.property_id == property_id, PropertyAddon.is_active.is_(True))
        .order_by(PropertyAddon.id.asc())
        .all()
    )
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
        "tax_rate": meta.get("tax_rate"),
        "star_rating": meta.get("star_rating"),
        "check_in_time": meta.get("check_in_time"),
        "check_out_time": meta.get("check_out_time"),
        "gallery_images": [
            {
                "id": img.id,
                "url": img.image_url,
                "title": img.title or meta["name"],
                "sort_order": img.sort_order,
                "is_primary": bool(img.is_primary),
            }
            for img in gallery_rows
        ],
        "addons": [
            {
                "id": a.id,
                "name": a.name,
                "description": a.description,
                "price": float(a.price),
                "pricing_type": a.pricing_type,
            }
            for a in addon_rows
        ],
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


def _room_accommodates_guests(
    adults: int,
    children: int,
    num_rooms: int,
    max_adults: int | None,
    max_children: int | None,
    max_guests: int | None,
) -> bool:
    """Validate whether guests can be allocated across num_rooms within room capacity."""
    if max_adults is not None and max_children is not None:
        if adults > int(max_adults) * num_rooms or children > int(max_children) * num_rooms:
            return False
        if max_guests is not None and int(max_guests) >= int(max_adults) + int(max_children):
            if (adults + children) > int(max_guests) * num_rooms:
                return False
        return True
    if max_guests is not None:
        return (adults + children) <= int(max_guests) * num_rooms
    return True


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
        if not _room_accommodates_guests(
            adults,
            children,
            num_rooms,
            room.get("max_adults"),
            room.get("max_children"),
            room.get("max_guests"),
        ):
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
    prefix = f"BE-{ref_date.strftime('%d/%m/%Y')}-"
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


def _get_smtp_config() -> tuple[str, int, str, str, str]:
    from app.config import settings

    host = (os.getenv("SMTP_HOST") or settings.smtp_host or "").strip()
    port = int(os.getenv("SMTP_PORT") or settings.smtp_port or 587)
    user = (os.getenv("SMTP_USER") or settings.smtp_user or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or settings.smtp_password or "").strip()
    sender = (os.getenv("SMTP_FROM") or settings.smtp_from or user).strip()
    return host, port, user, password, sender


def _send_booking_confirmation_email(db: Session, booking_data: dict[str, Any]) -> bool:
    """Send HTML + text booking confirmation email with DB-backed deduplication."""
    from datetime import datetime
    from app.models import BookingConfirmationEmailLog

    booking_ref = booking_data.get("confirmation_token", "")
    if not booking_ref:
        return False

    BookingConfirmationEmailLog.__table__.create(bind=db.get_bind(), checkfirst=True)
    log_row = (
        db.query(BookingConfirmationEmailLog)
        .filter(BookingConfirmationEmailLog.booking_id == booking_ref)
        .first()
    )
    if log_row and log_row.status == "sent":
        return False

    smtp_host, smtp_port, smtp_user, smtp_password, smtp_from = _get_smtp_config()
    if not (smtp_host and smtp_user and smtp_password):
        return False
    now = datetime.utcnow()

    if log_row is None:
        log_row = BookingConfirmationEmailLog(
            booking_id=booking_ref,
            recipient_email=booking_data["customer_email"],
            status="pending",
            attempts=0,
            updated_at=now,
        )
        db.add(log_row)
        db.flush()

    msg = EmailMessage()
    msg["Subject"] = f"Booking Confirmed - {booking_ref} | {booking_data['property_name']}"
    msg["From"] = smtp_from
    msg["To"] = booking_data["customer_email"]
    msg.set_content(
        f"Dear {booking_data['customer_name']},\n\n"
        f"Your booking is confirmed!\n\n"
        f"Booking ID: {booking_ref}\n"
        f"Hotel: {booking_data['property_name']}\n"
        f"Room: {booking_data['room_name']} ({booking_data['rate_plan_name']})\n"
        f"Check-in: {booking_data['check_in']}\n"
        f"Check-out: {booking_data['check_out']}\n"
        f"Rooms: {booking_data['num_rooms']} | Guests: {booking_data['pax']}\n"
        f"Total Amount: INR {booking_data['total_price']}\n"
        f"Payment Status: {booking_data['payment_status']}\n\n"
        f"Thank you for booking with us!\n"
    )
    msg.add_alternative(
        f"""
        <html>
          <body style="font-family: Arial, sans-serif; background:#faf7f2; padding:24px; color:#1c1917;">
            <div style="max-width:600px; margin:0 auto; background:#ffffff; border:1px solid #e8d5a7; border-radius:10px; padding:24px;">
              <h2 style="margin:0 0 8px; color:#1c1917;">Booking Confirmed</h2>
              <p style="margin:0 0 16px; color:#57534e;">Dear <strong>{booking_data['customer_name']}</strong>, thank you for your reservation at <strong>{booking_data['property_name']}</strong>.</p>
              <div style="background:#fdf7ea; border:1px solid #e8d5a7; border-radius:6px; padding:10px 14px; margin-bottom:16px;">
                <strong>Booking ID:</strong> {booking_ref} &nbsp;|&nbsp; <strong>Status:</strong> Confirmed
              </div>
              <table style="width:100%; border-collapse:collapse; font-size:14px;">
                <tr><td style="padding:6px 0; color:#57534e;">Room Type</td><td style="padding:6px 0; font-weight:600;">{booking_data['room_name']} ({booking_data['rate_plan_name']})</td></tr>
                <tr><td style="padding:6px 0; color:#57534e;">Check-in</td><td style="padding:6px 0; font-weight:600;">{booking_data['check_in']}</td></tr>
                <tr><td style="padding:6px 0; color:#57534e;">Check-out</td><td style="padding:6px 0; font-weight:600;">{booking_data['check_out']}</td></tr>
                <tr><td style="padding:6px 0; color:#57534e;">Rooms / Guests</td><td style="padding:6px 0;">{booking_data['num_rooms']} Room(s) · {booking_data['pax']} Guest(s)</td></tr>
                <tr><td style="padding:6px 0; color:#57534e;">Mobile</td><td style="padding:6px 0;">{booking_data['customer_phone']}</td></tr>
                <tr><td style="padding:6px 0; color:#57534e;">Total Amount</td><td style="padding:6px 0; font-weight:700;">INR {booking_data['total_price']}</td></tr>
                <tr><td style="padding:6px 0; color:#57534e;">Payment Status</td><td style="padding:6px 0;">{booking_data['payment_status']} ({booking_data['payment_mode']})</td></tr>
              </table>
            </div>
          </body>
        </html>
        """,
        subtype="html",
    )
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        log_row.status = "sent"
        log_row.attempts += 1
        log_row.last_error = None
        log_row.sent_at = datetime.utcnow()
        log_row.updated_at = datetime.utcnow()
        db.commit()
        return True
    except Exception as exc:
        logger.exception("Failed to send booking confirmation email for %s", booking_ref)
        log_row.status = "failed"
        log_row.attempts += 1
        log_row.last_error = str(exc)[:500]
        log_row.updated_at = datetime.utcnow()
        db.commit()
        return False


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

        if not _room_accommodates_guests(
            payload.adults,
            payload.children,
            payload.num_rooms,
            getattr(room, "max_adults", None),
            getattr(room, "max_children", None),
            getattr(room, "max_guests", None),
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Selected guest count exceeds room capacity",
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

        room_charges_before_tax = amount_before_tax
        from app.models import BookingAddon, PropertyAddon

        addon_items_to_save: list[dict[str, Any]] = []
        if getattr(payload, "addons", None):
            addon_ids = [a.addon_id for a in payload.addons]
            addon_map = {
                a.id: a
                for a in db.query(PropertyAddon)
                .filter(
                    PropertyAddon.property_id == payload.property_id,
                    PropertyAddon.id.in_(addon_ids),
                    PropertyAddon.is_active.is_(True),
                )
                .all()
            }
            nights_count = len(stay_dates)
            total_guests_count = payload.adults + payload.children
            for req_addon in payload.addons:
                addon_row = addon_map.get(req_addon.addon_id)
                if not addon_row:
                    raise HTTPException(status_code=422, detail="Invalid or unavailable add-on selected.")
                ptype = (addon_row.pricing_type or "fixed").lower()
                mult = total_guests_count if ptype == "per_person" else (nights_count if ptype == "per_night" else 1)
                line_total = (Decimal(str(addon_row.price)) * Decimal(mult) * Decimal(req_addon.quantity)).quantize(Decimal("0.01"))
                amount_before_tax += line_total
                addon_items_to_save.append(
                    {
                        "addon_id": addon_row.id,
                        "name": addon_row.name,
                        "pricing_type": addon_row.pricing_type,
                        "unit_price": addon_row.price,
                        "quantity": req_addon.quantity,
                        "total_price": line_total,
                    }
                )

        avg_nightly_unit_rate = room_charges_before_tax / Decimal(len(stay_dates) * payload.num_rooms)
        effective_tax_rate = resolve_effective_tax_rate(prop, avg_nightly_unit_rate)
        tax_pct = effective_tax_rate / Decimal("100")
        tax = (amount_before_tax * tax_pct).quantize(Decimal("0.01"))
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
                    for item in addon_items_to_save:
                        db.add(BookingAddon(booking_id=booking.id, **item))
                break
            except IntegrityError:
                if attempt == max_attempts - 1:
                    raise

        db.commit()
        db.refresh(booking)

        result = {
            "confirmation_token": booking.booking_id,
            "tax_rate": float(effective_tax_rate),
            "tax_amount": tax,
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
        _send_booking_confirmation_email(db, result)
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


OTP_EXPIRY_MINUTES = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_ATTEMPTS = 5


def _hash_otp(email: str, otp: str) -> str:
    import hashlib
    from app.config import settings

    raw = f"{email.strip().lower()}:{otp}:{settings.jwt_secret_key}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _ensure_otp_table(db: Session) -> None:
    from app.models import EmailOtpVerification

    EmailOtpVerification.__table__.create(bind=db.get_bind(), checkfirst=True)


def send_email_otp(db: Session, email: str) -> dict[str, Any]:
    """Generate a 6-digit OTP, store its hash with 5-minute expiry, and send via SMTP."""
    from datetime import datetime
    import secrets
    from app.models import EmailOtpVerification

    _ensure_otp_table(db)
    norm_email = email.strip().lower()
    now = datetime.utcnow()

    existing = (
        db.query(EmailOtpVerification)
        .filter(EmailOtpVerification.email == norm_email)
        .order_by(EmailOtpVerification.id.desc())
        .first()
    )
    if existing and (now - existing.last_sent_at).total_seconds() < OTP_RESEND_COOLDOWN_SECONDS:
        remaining = int(OTP_RESEND_COOLDOWN_SECONDS - (now - existing.last_sent_at).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {max(1, remaining)} seconds before requesting a new OTP.",
        )

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    if not (smtp_host and smtp_user and smtp_password):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email OTP service is not configured (missing SMTP settings).",
        )

    otp = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = _hash_otp(norm_email, otp)
    expires_at = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    record = EmailOtpVerification(
        email=norm_email,
        otp_hash=otp_hash,
        expires_at=expires_at,
        attempts=0,
        last_sent_at=now,
        verified_at=None,
        created_at=now,
    )
    db.add(record)
    db.commit()

    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()
    msg = EmailMessage()
    msg["Subject"] = "Your AIHMS Booking Verification OTP"
    msg["From"] = smtp_from
    msg["To"] = norm_email
    msg.set_content(
        f"Your 6-digit verification code is: {otp}\n\n"
        f"This code expires in {OTP_EXPIRY_MINUTES} minutes.\n"
    )
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to send OTP email. Please check SMTP configuration.",
        ) from exc

    return {"sent": True, "expires_in_seconds": OTP_EXPIRY_MINUTES * 60}


def verify_email_otp(db: Session, email: str, otp: str) -> dict[str, Any]:
    """Verify a 6-digit OTP against the latest hashed record."""
    from datetime import datetime
    from app.models import EmailOtpVerification

    _ensure_otp_table(db)
    norm_email = email.strip().lower()
    now = datetime.utcnow()

    record = (
        db.query(EmailOtpVerification)
        .filter(EmailOtpVerification.email == norm_email)
        .order_by(EmailOtpVerification.id.desc())
        .first()
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No OTP requested for this email.")

    if record.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Please request a new OTP.",
        )

    if now > record.expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP has expired. Please request a new one.")

    if _hash_otp(norm_email, otp.strip()) != record.otp_hash:
        record.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code.")

    record.verified_at = now
    db.commit()
    return {"verified": True}
