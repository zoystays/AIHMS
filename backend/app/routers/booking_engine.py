"""Public Booking Engine router using MySQL only for slug resolution and delegating all other operations to booking_engine_service."""

from datetime import date
from decimal import Decimal
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Property
from app.services import booking_engine_service

router = APIRouter(prefix="/api/booking-engine", tags=["Booking Engine"])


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
    cms: Optional[dict[str, Any]] = None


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
        if self.check_in < date.today():
            raise ValueError("check_in cannot be in the past")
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


@router.get("/hotels", response_model=List[PublicHotelSummaryOut])
def list_public_hotels(db: Session = Depends(get_db)):
    """List all active hotels available for public booking."""
    return booking_engine_service.list_active_hotels(db)


@router.get("/hotels/by-slug/{slug}", response_model=PublicHotelDetailOut)
def get_public_hotel_by_slug(slug: str, db: Session = Depends(get_db)):
    """Resolve hotel slug to property_id via MySQL, then fetch hotel details via service."""
    prop = (
        db.query(Property)
        .filter(Property.slug == slug, Property.is_active.is_(True))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    return PublicHotelDetailOut(**booking_engine_service.get_hotel_details(db, prop.id))


@router.get("/hotels/{property_id}", response_model=PublicHotelDetailOut)
def get_public_hotel_details(property_id: int, db: Session = Depends(get_db)):
    """Fetch public hotel details, room types, and rate plans."""
    return PublicHotelDetailOut(**booking_engine_service.get_hotel_details(db, property_id))


@router.get("/availability", response_model=List[AvailableRoomOut])
def search_availability(
    property_id: int = Query(...),
    check_in: date = Query(...),
    check_out: date = Query(...),
    adults: int = Query(1, ge=1, le=20),
    children: int = Query(0, ge=0, le=20),
    num_rooms: int = Query(1, ge=1, le=10),
    meal_plan: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Search available rooms and exact occupancy-matched date-based pricing for a property."""
    rooms_count = num_rooms if isinstance(num_rooms, int) else 1
    meal_filter = meal_plan if (meal_plan is None or isinstance(meal_plan, str)) else None
    rows = booking_engine_service.search_room_availability(
        db,
        property_id,
        check_in,
        check_out,
        adults=adults,
        children=children,
        num_rooms=rooms_count,
        meal_plan=meal_filter,
    )
    return [AvailableRoomOut(**row) for row in rows]


@router.post("/bookings", response_model=PublicBookingOut, status_code=status.HTTP_201_CREATED)
def create_public_booking(payload: PublicBookingCreate, db: Session = Depends(get_db)):
    """Create a public customer reservation with transactional inventory locking."""
    return PublicBookingOut(**booking_engine_service.create_booking(db, payload))


@router.get("/bookings/{confirmation_token:path}", response_model=PublicBookingOut)
def get_public_booking(confirmation_token: str, db: Session = Depends(get_db)):
    """Fetch booking confirmation details using the unguessable confirmation token."""
    return PublicBookingOut(**booking_engine_service.get_booking_by_token(db, confirmation_token))


@router.get("/media/{property_id}/{filename}")
def get_booking_engine_media(property_id: int, filename: str):
    """Serve uploaded Booking Engine property images safely."""
    from app.services.booking_engine_cms import resolve_property_media_path

    file_path = resolve_property_media_path(property_id, filename)
    return FileResponse(file_path)
