"""Public Booking Engine router using MySQL only for slug resolution and delegating all other operations to booking_engine_service."""

from datetime import date
from decimal import Decimal
import re
from typing import List, Optional

from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Property
from app.services import booking_engine_service

router = APIRouter(prefix="/api/booking-engine", tags=["Booking Engine"])


class PublicAddonOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    price: float
    pricing_type: str


class PublicGalleryImageOut(BaseModel):
    id: int
    url: str
    title: Optional[str] = None
    sort_order: int = 0
    is_primary: bool = False


class PublicRatePlanOut(BaseModel):
    id: int
    name: str
    meal_plan: str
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
    tax_rate: Optional[float] = None
    star_rating: Optional[float] = None
    check_in_time: Optional[str] = None
    check_out_time: Optional[str] = None
    gallery_images: List[PublicGalleryImageOut] = []
    addons: List[PublicAddonOut] = []


class PublicHotelDetailOut(PublicHotelSummaryOut):
    room_types: List[PublicRoomTypeOut] = []


class AvailableRatePlanOut(BaseModel):
    rate_plan_id: int
    name: str
    meal_plan: str
    avg_nightly_rate: Decimal
    total_room_price: Decimal


class AvailableRoomOut(BaseModel):
    room_type_id: int
    name: str
    available_rooms: int
    nights: int
    rate_plans: List[AvailableRatePlanOut]


class BookingAddonIn(BaseModel):
    addon_id: int
    quantity: int = Field(1, ge=1, le=20)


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
    addons: List[BookingAddonIn] = []

    @field_validator("customer_email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        cleaned = v.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cleaned):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates(self):
        if self.check_in < date.today():
            raise ValueError("check_in cannot be in the past")
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self


class PublicBookingOut(BaseModel):
    confirmation_token: str
    tax_rate: Optional[float] = None
    tax_amount: Optional[Decimal] = None
    property_id: int
    property_name: str
    room_type_id: int
    room_name: str
    rate_plan_id: int
    rate_plan_name: str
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
    """Resolve hotel slug to property_id, then fetch hotel details via service."""
    property_id = booking_engine_service.resolve_hotel_slug(db, slug)
    return booking_engine_service.get_hotel_details(db, property_id)


@router.get("/hotels/{property_id}", response_model=PublicHotelDetailOut)
def get_public_hotel_details(property_id: int, db: Session = Depends(get_db)):
    """Fetch public hotel details, room types, and rate plans."""
    return booking_engine_service.get_hotel_details(db, property_id)


@router.get("/availability", response_model=List[AvailableRoomOut])
def search_availability(
    property_id: int = Query(...),
    check_in: date = Query(...),
    check_out: date = Query(...),
    adults: int = Query(1, ge=1, le=20),
    children: int = Query(0, ge=0, le=20),
    num_rooms: int = Query(1, ge=1, le=10),
    child_ages: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Search available rooms and date-based pricing for a property."""
    raw_ages = (child_ages or "").strip()
    if children == 0:
        if raw_ages:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="child_ages must be empty when children is 0",
            )
    else:
        if not raw_ages:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="child_ages is required when children > 0",
            )
        parts = [p.strip() for p in raw_ages.split(",")]
        if len(parts) != children:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Expected {children} child age(s), got {len(parts)}",
            )
        for p in parts:
            if not re.fullmatch(r"\d+", p):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Each child age must be an integer between 0 and 12",
                )
            age = int(p)
            if age < 0 or age > 12:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Each child age must be an integer between 0 and 12",
                )

    return booking_engine_service.search_room_availability(
        db,
        property_id,
        check_in,
        check_out,
        adults=adults,
        children=children,
        num_rooms=num_rooms,
    )


@router.post("/bookings", response_model=PublicBookingOut, status_code=status.HTTP_201_CREATED)
def create_public_booking(payload: PublicBookingCreate, db: Session = Depends(get_db)):
    """Create a public customer reservation with transactional inventory locking."""
    return booking_engine_service.create_booking(db, payload)


@router.get("/bookings/{confirmation_token:path}", response_model=PublicBookingOut)
def get_public_booking(confirmation_token: str, db: Session = Depends(get_db)):
    """Fetch booking confirmation details using the unguessable confirmation token."""
    return booking_engine_service.get_booking_by_token(db, confirmation_token)


@router.get("/gallery/{image_id}/file")
def serve_gallery_image_file(image_id: int, db: Session = Depends(get_db)):
    """Serve a stored hotel gallery image from local backend storage."""
    from app.models import PropertyGalleryImage

    row = db.query(PropertyGalleryImage).filter(PropertyGalleryImage.id == image_id).first()
    if not row or not row.public_id:
        raise HTTPException(status_code=404, detail="Gallery image not found")

    storage_root = (Path(__file__).resolve().parents[2] / "storage" / "gallery").resolve()
    file_path = (storage_root / row.public_id).resolve()
    if not str(file_path).startswith(str(storage_root)) or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Gallery image file not found")
    return FileResponse(file_path)


class OtpSendRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)


class OtpVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    otp: str = Field(..., min_length=6, max_length=6)


@router.post("/otp/send")
def send_booking_otp(payload: OtpSendRequest, db: Session = Depends(get_db)):
    """Send a 6-digit email verification OTP."""
    return booking_engine_service.send_email_otp(db, payload.email)


@router.post("/otp/verify")
def verify_booking_otp(payload: OtpVerifyRequest, db: Session = Depends(get_db)):
    """Verify a 6-digit email verification OTP."""
    return booking_engine_service.verify_email_otp(db, payload.email, payload.otp)
