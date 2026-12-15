"""External Hotel and Room Registration APIs protected by API token authentication."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Booking, HotelSetting, Property, RatePlan, RoomType
from app.security import require_external_api_token

router = APIRouter(
    prefix="/api/hotels",
    tags=["Hotels"],
    dependencies=[Depends(require_external_api_token)],
)


class HotelRoomIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=100)
    total_rooms: int = Field(..., ge=0, le=5000)
    sort_order: int = 0


class HotelSettingsIn(BaseModel):
    address: str = ""
    state: str = ""
    country_code: str = "IN"
    pin_code: str = ""
    currency: str = "INR"
    timezone: str = "Asia/Kolkata"
    phone: str = ""
    email: str = ""
    website: str = ""


class HotelCreateRequest(BaseModel):
    external_hotel_id: str | None = Field(default=None, min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=120)
    city: str = Field(..., min_length=1, max_length=80)
    user_initial: str = Field(default="H", min_length=1, max_length=2)
    settings: HotelSettingsIn = Field(default_factory=HotelSettingsIn)
    rooms: list[HotelRoomIn] = Field(default_factory=list)


class HotelUpdateRequest(BaseModel):
    external_hotel_id: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=1, max_length=80)
    user_initial: str | None = Field(default=None, min_length=1, max_length=2)
    is_active: bool | None = None
    settings: HotelSettingsIn | None = None
    rooms: list[HotelRoomIn] | None = None


def _serialize_hotel(prop: Property, hs: HotelSetting | None) -> dict[str, Any]:
    return {
        "hotel_id": prop.id,
        "external_hotel_id": prop.external_hotel_id,
        "name": prop.name,
        "city": prop.city,
        "user_initial": prop.user_initial,
        "is_active": bool(prop.is_active),
        "created_at": prop.created_at.isoformat() if isinstance(prop.created_at, datetime) else str(prop.created_at),
        "settings": {
            "address": hs.address if hs else "",
            "state": hs.state if hs else "",
            "country_code": hs.country_code if hs else "IN",
            "pin_code": hs.pin_code if hs else "",
            "currency": hs.currency if hs else "INR",
            "timezone": hs.timezone if hs else "Asia/Kolkata",
            "phone": hs.phone if hs else "",
            "email": hs.email if hs else "",
            "website": hs.website if hs else "",
        },
        "rooms": [
            {
                "id": rt.id,
                "code": rt.code,
                "name": rt.name,
                "total_rooms": rt.total_rooms,
                "sort_order": rt.sort_order,
            }
            for rt in sorted(prop.room_types, key=lambda r: (r.sort_order, r.id))
        ],
    }


@router.get("")
def list_hotels(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve all registered hotels with settings and room details."""
    stmt = select(Property).options(selectinload(Property.room_types)).order_by(Property.id.asc())
    if not include_inactive:
        stmt = stmt.where(Property.is_active.is_(True))
    props = list(db.scalars(stmt))
    prop_ids = [p.id for p in props]
    settings_map: dict[int, HotelSetting] = {}
    if prop_ids:
        for hs in db.scalars(select(HotelSetting).where(HotelSetting.property_id.in_(prop_ids))):
            settings_map[hs.property_id] = hs
    return {
        "total": len(props),
        "hotels": [_serialize_hotel(p, settings_map.get(p.id)) for p in props],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_hotel(
    payload: HotelCreateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Register a new hotel and its rooms, enforcing external_hotel_id uniqueness."""
    ext_id = payload.external_hotel_id.strip() if payload.external_hotel_id else None
    if ext_id:
        existing = db.scalar(select(Property).where(Property.external_hotel_id == ext_id))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Hotel with external_hotel_id '{ext_id}' already exists (hotel_id={existing.id}).",
            )

    prop = Property(
        name=payload.name.strip(),
        city=payload.city.strip(),
        user_initial=payload.user_initial.strip().upper()[:2] or "H",
        external_hotel_id=ext_id,
        is_active=True,
    )
    db.add(prop)
    db.flush()

    s_in = payload.settings
    hs = HotelSetting(
        property_id=prop.id,
        address=s_in.address.strip(),
        state=s_in.state.strip(),
        country_code=s_in.country_code.strip() or "IN",
        pin_code=s_in.pin_code.strip(),
        currency=s_in.currency.strip() or "INR",
        timezone=s_in.timezone.strip() or "Asia/Kolkata",
        phone=s_in.phone.strip(),
        email=s_in.email.strip(),
        website=s_in.website.strip(),
    )
    db.add(hs)

    seen_codes: set[str] = set()
    for idx, r_in in enumerate(payload.rooms):
        code = r_in.code.strip()
        if code in seen_codes:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate room code '{code}' in request.",
            )
        seen_codes.add(code)
        db.add(
            RoomType(
                property_id=prop.id,
                code=code,
                name=r_in.name.strip(),
                total_rooms=r_in.total_rooms,
                sort_order=r_in.sort_order or (idx + 1),
            )
        )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hotel or room code already exists.",
        ) from exc

    db.refresh(prop)
    return {
        "message": "Hotel registered successfully.",
        "hotel_id": prop.id,
        "hotel": _serialize_hotel(prop, hs),
    }


@router.put("/{hotel_id}")
def update_hotel(
    hotel_id: int,
    payload: HotelUpdateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update hotel details and rooms safely without deleting rooms linked to bookings."""
    prop = db.scalar(
        select(Property).where(Property.id == hotel_id).options(selectinload(Property.room_types))
    )
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found.")

    if payload.external_hotel_id is not None:
        ext_id = payload.external_hotel_id.strip()
        dup = db.scalar(
            select(Property).where(Property.external_hotel_id == ext_id, Property.id != hotel_id)
        )
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Another hotel already uses external_hotel_id '{ext_id}'.",
            )
        prop.external_hotel_id = ext_id

    if payload.name is not None:
        prop.name = payload.name.strip()
    if payload.city is not None:
        prop.city = payload.city.strip()
    if payload.user_initial is not None:
        prop.user_initial = payload.user_initial.strip().upper()[:2] or prop.user_initial
    if payload.is_active is not None:
        prop.is_active = payload.is_active

    hs = db.scalar(select(HotelSetting).where(HotelSetting.property_id == prop.id))
    if payload.settings is not None:
        s_in = payload.settings
        if hs is None:
            hs = HotelSetting(property_id=prop.id)
            db.add(hs)
        hs.address = s_in.address.strip()
        hs.state = s_in.state.strip()
        hs.country_code = s_in.country_code.strip() or "IN"
        hs.pin_code = s_in.pin_code.strip()
        hs.currency = s_in.currency.strip() or "INR"
        hs.timezone = s_in.timezone.strip() or "Asia/Kolkata"
        hs.phone = s_in.phone.strip()
        hs.email = s_in.email.strip()
        hs.website = s_in.website.strip()

    if payload.rooms is not None:
        existing_by_code = {rt.code: rt for rt in prop.room_types}
        incoming_codes: set[str] = set()
        for idx, r_in in enumerate(payload.rooms):
            code = r_in.code.strip()
            if code in incoming_codes:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Duplicate room code '{code}' in request.",
                )
            incoming_codes.add(code)
            existing_rt = existing_by_code.get(code)
            if existing_rt is not None:
                existing_rt.name = r_in.name.strip()
                existing_rt.total_rooms = r_in.total_rooms
                existing_rt.sort_order = r_in.sort_order or (idx + 1)
            else:
                db.add(
                    RoomType(
                        property_id=prop.id,
                        code=code,
                        name=r_in.name.strip(),
                        total_rooms=r_in.total_rooms,
                        sort_order=r_in.sort_order or (idx + 1),
                    )
                )

        # Only delete removed rooms if they have zero bookings; never cascade-delete booked rooms
        removed_rooms = [(code, rt) for code, rt in existing_by_code.items() if code not in incoming_codes]
        if removed_rooms:
            removed_ids = [rt.id for _, rt in removed_rooms]
            booked_counts = dict(
                db.execute(
                    select(Booking.room_type_id, func.count(Booking.id))
                    .where(Booking.room_type_id.in_(removed_ids))
                    .group_by(Booking.room_type_id)
                ).all()
            )
            for code, rt in removed_rooms:
                if (booked_counts.get(rt.id) or 0) > 0:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Cannot remove room '{code}' because it has existing bookings.",
                    )
                db.delete(rt)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hotel update conflicts with existing unique constraints.",
        ) from exc

    db.refresh(prop)
    return {"message": "Hotel updated successfully.", "hotel": _serialize_hotel(prop, hs)}


@router.delete("/{hotel_id}")
def delete_hotel(
    hotel_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Soft-deactivate a hotel (is_active = False) so existing bookings are never deleted."""
    prop = db.scalar(select(Property).where(Property.id == hotel_id))
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found.")

    prop.is_active = False
    db.commit()
    return {
        "message": "Hotel deactivated safely.",
        "hotel_id": prop.id,
        "is_active": False,
    }
