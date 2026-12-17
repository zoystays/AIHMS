"""Public Booking Engine router reusing existing AIHMS models."""

from datetime import date, timedelta
from decimal import Decimal
import secrets
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Booking,
    DailyInventory,
    DailyRate,
    Property,
    RatePlan,
    RoomType,
)
from app.services.onboarding import (
    MAX_SUPPORTED_OCCUPANCY,
    OCCUPANCY_CODES_BY_GUESTS,
    extract_original_meal_plan,
    extract_rate_plan_occupancy_code,
    extract_rate_plan_occupancy_guests,
)

router = APIRouter(prefix="/api/booking-engine", tags=["Booking Engine"])

TAX_RATE = Decimal("0.12")


class PublicRatePlanOut(BaseModel):
    id: int
    name: str
    meal_plan: str
    occupancy_code: Optional[str] = None
    base_rate: int


class PublicRoomTypeOut(BaseModel):
    id: int
    name: str
    total_inventory: int
    rack_rate: Decimal
    rate_plans: List[PublicRatePlanOut] = []


class PublicHotelSummaryOut(BaseModel):
    id: int
    name: str
    slug: str
    category: str
    address_line1: str
    city: str
    state: str
    postal_code: str
    total_rooms: int


class PublicHotelDetailOut(PublicHotelSummaryOut):
    room_types: List[PublicRoomTypeOut] = []


class AvailableRatePlanOut(BaseModel):
    rate_plan_id: int
    name: str
    meal_plan: str
    occupancy_code: Optional[str] = None
    avg_nightly_rate: Decimal
    total_room_price: Decimal


class AvailableRoomOut(BaseModel):
    room_type_id: int
    name: str
    available_rooms: int
    nights: int
    rate_plans: List[AvailableRatePlanOut]


class PublicBookingCreate(BaseModel):
    property_id: int
    room_type_id: int
    rate_plan_id: int
    check_in: date
    check_out: date
    num_rooms: int = Field(1, ge=1, le=10)
    adults: int = Field(1, ge=1, le=20)
    children: int = Field(0, ge=0, le=20)
    customer_name: str = Field(..., min_length=2, max_length=120)
    customer_email: str = Field(..., min_length=5, max_length=160)
    customer_phone: str = Field(..., min_length=7, max_length=40)
    payment_mode: str = Field("Postpaid", max_length=30)
    special_requests: Optional[str] = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self


class PublicBookingOut(BaseModel):
    confirmation_token: str
    property_id: int
    property_name: str
    room_type_id: int
    room_name: str
    rate_plan_id: int
    rate_plan_name: str
    occupancy_code: Optional[str] = None
    check_in: date
    check_out: date
    nights: int
    num_rooms: int
    pax: int
    customer_name: str
    customer_email: str
    customer_phone: str
    amount_before_tax: Decimal
    tax: Decimal
    total_price: Decimal
    state: str
    payment_status: str
    payment_mode: str


def _get_room_inventory_for_date(db: Session, room: RoomType, stay_date: date, lock: bool = False) -> int:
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


def _get_rate_for_date(db: Session, plan: RatePlan, room: RoomType, stay_date: date) -> Decimal:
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


@router.get("/hotels", response_model=List[PublicHotelSummaryOut])
def list_public_hotels(db: Session = Depends(get_db)):
    """List all active hotels available for public booking."""
    props = db.query(Property).filter(Property.is_active.is_(True)).all()
    return [
        PublicHotelSummaryOut(
            id=p.id,
            name=p.name,
            slug=p.slug,
            category=p.category,
            address_line1=p.address_line1,
            city=p.city,
            state=p.state,
            postal_code=p.postal_code,
            total_rooms=p.total_rooms,
        )
        for p in props
    ]


@router.get("/hotels/by-slug/{slug}", response_model=PublicHotelDetailOut)
def get_public_hotel_by_slug(slug: str, db: Session = Depends(get_db)):
    """Fetch public hotel details, room types, and rate plans by property slug."""
    prop = (
        db.query(Property)
        .filter(Property.slug == slug, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    return get_public_hotel_details(prop.id, db)


@router.get("/hotels/{property_id}", response_model=PublicHotelDetailOut)
def get_public_hotel_details(property_id: int, db: Session = Depends(get_db)):
    """Fetch public hotel details, room types, and rate plans."""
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
            PublicRatePlanOut(
                id=rp.id,
                name=rp.name or rp.label or "Standard Rate",
                meal_plan=extract_original_meal_plan(rp),
                occupancy_code=extract_rate_plan_occupancy_code(rp),
                base_rate=rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0),
            )
            for rp in rt.rate_plans
        ]
        room_types_out.append(
            PublicRoomTypeOut(
                id=rt.id,
                name=rt.name,
                total_inventory=inv,
                rack_rate=rt.rack_rate or Decimal("0.00"),
                rate_plans=plans_out,
            )
        )

    return PublicHotelDetailOut(
        id=prop.id,
        name=prop.name,
        slug=prop.slug,
        category=prop.category,
        address_line1=prop.address_line1,
        city=prop.city,
        state=prop.state,
        postal_code=prop.postal_code,
        total_rooms=prop.total_rooms,
        room_types=room_types_out,
    )


@router.get("/availability", response_model=List[AvailableRoomOut])
def search_availability(
    property_id: int = Query(...),
    check_in: date = Query(...),
    check_out: date = Query(...),
    adults: int = Query(1, ge=1, le=20),
    children: int = Query(0, ge=0, le=20),
    meal_plan: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Search available rooms and exact occupancy-matched date-based pricing for a property."""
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

    requested_guests = adults + children
    if requested_guests > MAX_SUPPORTED_OCCUPANCY:
        return []

    meal_filter = meal_plan.strip().upper() if meal_plan and meal_plan.strip() else None
    nights = (check_out - check_in).days
    stay_dates = [check_in + timedelta(days=i) for i in range(nights)]

    results: List[AvailableRoomOut] = []
    for room in prop.room_types:
        room_max_guests = room.max_guests if room.max_guests is not None else 2
        if requested_guests > room_max_guests:
            continue

        min_avail = min(_get_room_inventory_for_date(db, room, d) for d in stay_dates)
        if min_avail <= 0:
            continue

        active_plans = sorted(
            (rp for rp in room.rate_plans if getattr(rp, "is_active", True) is not False),
            key=lambda p: (p.sort_order or 0, p.id),
        )
        has_occupancy_plans = any(
            extract_rate_plan_occupancy_guests(rp) is not None for rp in active_plans
        )

        plans_out: List[AvailableRatePlanOut] = []
        for rp in active_plans:
            rp_meal = extract_original_meal_plan(rp)
            if meal_filter and rp_meal != meal_filter:
                continue
            plan_occ = extract_rate_plan_occupancy_guests(rp)
            if has_occupancy_plans:
                if plan_occ != requested_guests:
                    continue
            elif plan_occ is not None:
                continue

            total_room_price = sum((_get_rate_for_date(db, rp, room, d) for d in stay_dates), Decimal("0.00"))
            avg_nightly = (total_room_price / nights).quantize(Decimal("0.01"))
            plans_out.append(
                AvailableRatePlanOut(
                    rate_plan_id=rp.id,
                    name=rp.name or rp.label or "Standard Rate",
                    meal_plan=rp_meal,
                    occupancy_code=extract_rate_plan_occupancy_code(rp)
                    or OCCUPANCY_CODES_BY_GUESTS.get(requested_guests),
                    avg_nightly_rate=avg_nightly,
                    total_room_price=total_room_price,
                )
            )

        if plans_out:
            results.append(
                AvailableRoomOut(
                    room_type_id=room.id,
                    name=room.name,
                    available_rooms=min_avail,
                    nights=nights,
                    rate_plans=plans_out,
                )
            )

    return results


@router.post("/bookings", response_model=PublicBookingOut, status_code=status.HTTP_201_CREATED)
def create_public_booking(payload: PublicBookingCreate, db: Session = Depends(get_db)):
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
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found")

        plan = (
            db.query(RatePlan)
            .filter(
                RatePlan.id == payload.rate_plan_id,
                RatePlan.room_type_id == room.id,
            )
            .first()
        )
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rate plan not found")
        if getattr(plan, "is_active", True) is False:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Selected rate plan is not active.",
            )

        requested_guests = payload.adults + payload.children
        room_max_guests = room.max_guests if room.max_guests is not None else 2
        effective_max = min(room_max_guests, MAX_SUPPORTED_OCCUPANCY)
        if requested_guests > effective_max:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Requested guest count ({requested_guests}) exceeds maximum occupancy ({effective_max}) for {room.name}.",
            )

        has_occupancy_plans = any(
            extract_rate_plan_occupancy_guests(rp) is not None
            for rp in room.rate_plans
            if getattr(rp, "is_active", True) is not False
        )
        plan_occ = extract_rate_plan_occupancy_guests(plan)
        if plan_occ is not None and plan_occ != requested_guests:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Selected rate plan occupancy ({plan_occ} guests) does not match requested guest count ({requested_guests}).",
            )
        if plan_occ is None and has_occupancy_plans:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"No matching occupancy rate plan configured for {requested_guests} guests.",
            )
        resolved_occ_code = (
            extract_rate_plan_occupancy_code(plan)
            or OCCUPANCY_CODES_BY_GUESTS.get(requested_guests, "")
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
                default_inv = room.total_inventory if room.total_inventory is not None else (room.total_rooms or 0)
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
            meal_plan=extract_original_meal_plan(plan),
            occupancy_code=resolved_occ_code,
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

        return PublicBookingOut(
            confirmation_token=booking.booking_id,
            property_id=prop.id,
            property_name=prop.name,
            room_type_id=room.id,
            room_name=room.name,
            rate_plan_id=plan.id,
            rate_plan_name=plan.name or plan.label or "Standard Rate",
            occupancy_code=resolved_occ_code or None,
            check_in=booking.checkin_date,
            check_out=booking.checkout_date,
            nights=nights,
            num_rooms=booking.num_rooms,
            pax=booking.pax,
            customer_name=booking.customer_name,
            customer_email=booking.customer_email,
            customer_phone=booking.customer_phone,
            amount_before_tax=booking.amount_before_tax,
            tax=booking.tax,
            total_price=booking.total_price,
            state=booking.state,
            payment_status=booking.payment_status,
            payment_mode=booking.payment_mode,
        )

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create booking",
        ) from exc


@router.get("/bookings/{confirmation_token}", response_model=PublicBookingOut)
def get_public_booking(confirmation_token: str, db: Session = Depends(get_db)):
    """Fetch booking confirmation details using the unguessable confirmation token."""
    booking = db.query(Booking).filter(Booking.booking_id == confirmation_token).first()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    nights = (booking.checkout_date - booking.checkin_date).days
    return PublicBookingOut(
        confirmation_token=booking.booking_id,
        property_id=booking.property_id,
        property_name=booking.property.name if booking.property else "",
        room_type_id=booking.room_type_id,
        room_name=booking.room_type.name if booking.room_type else "",
        rate_plan_id=booking.rate_plan_id,
        rate_plan_name=(
            booking.rate_plan.name or booking.rate_plan.label or "Standard Rate"
            if booking.rate_plan
            else "Standard Rate"
        ),
        occupancy_code=(
            booking.occupancy_code
            or (extract_rate_plan_occupancy_code(booking.rate_plan) if booking.rate_plan else None)
            or None
        ),
        check_in=booking.checkin_date,
        check_out=booking.checkout_date,
        nights=nights,
        num_rooms=booking.num_rooms,
        pax=booking.pax,
        customer_name=booking.customer_name,
        customer_email=booking.customer_email,
        customer_phone=booking.customer_phone,
        amount_before_tax=booking.amount_before_tax,
        tax=booking.tax,
        total_price=booking.total_price,
        state=booking.state,
        payment_status=booking.payment_status,
        payment_mode=booking.payment_mode,
    )
