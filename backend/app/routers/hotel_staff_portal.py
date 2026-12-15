"""Permission-gated, strictly property-scoped APIs for Hotel Sub-Users (/api/hotel-staff/*)."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import HotelRole, HotelSubUser, Property, User
from app.routers import hotel_admin as ha_router
from app.routers import rates as rates_router
from app.routers import rooms as rooms_router
from app.schemas import PublishRatesRequest, SaveRoomsInventoryRequest
from app.services.sub_users import require_hotel_staff_permission

router = APIRouter(prefix="/api/hotel-staff", tags=["Hotel Sub-User Portal"])


def _shadow_owner_ctx(sub_user: HotelSubUser, prop: Property, requested_property_id: int | None) -> tuple[User, Property]:
    if requested_property_id is not None and requested_property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for requested property.",
        )
    shadow_user = User(
        id=sub_user.id,
        property_id=prop.id,
        full_name=sub_user.full_name,
        username=sub_user.username,
        email=sub_user.email,
        phone_number=sub_user.phone_number,
        password_hash="",
        role="hotel_admin",
        account_status="active",
    )
    return shadow_user, prop


@router.get("/dashboard")
def staff_dashboard(
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("dashboard.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_dashboard(
        property_id=property_id, ctx=_shadow_owner_ctx(sub_user, prop, property_id), db=db
    )


@router.get("/property")
def staff_property(
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("property.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_property_details(
        property_id=property_id, ctx=_shadow_owner_ctx(sub_user, prop, property_id), db=db
    )


@router.get("/rooms")
def staff_rooms(
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("rooms.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_rooms(
        property_id=property_id, ctx=_shadow_owner_ctx(sub_user, prop, property_id), db=db
    )


@router.get("/rooms/inventory")
def staff_get_rooms_inventory(
    start_date: date | None = Query(default=None),
    days: int = Query(default=7, ge=1, le=31),
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("rooms.view")
    ),
    db: Session = Depends(get_db),
) -> Any:
    sub_user, _role, prop, _perms = ctx
    shadow_user, scoped_prop = _shadow_owner_ctx(sub_user, prop, property_id)
    return rooms_router.get_rooms_inventory(
        start_date=start_date,
        days=days,
        property_id=scoped_prop.id,
        prop=scoped_prop,
        _user=shadow_user,
        db=db,
    )


@router.put("/rooms/inventory")
def staff_save_rooms_inventory(
    payload: SaveRoomsInventoryRequest,
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("rooms.edit")
    ),
    db: Session = Depends(get_db),
) -> Any:
    sub_user, _role, prop, _perms = ctx
    shadow_user, scoped_prop = _shadow_owner_ctx(sub_user, prop, property_id)
    return rooms_router.save_rooms_inventory(
        payload=payload,
        property_id=scoped_prop.id,
        prop=scoped_prop,
        _user=shadow_user,
        db=db,
    )


@router.get("/rates")
def staff_get_rates(
    start_date: date | None = Query(default=None),
    days: int = Query(default=7, ge=1, le=31),
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("rates.view")
    ),
    db: Session = Depends(get_db),
) -> Any:
    sub_user, _role, prop, _perms = ctx
    shadow_user, scoped_prop = _shadow_owner_ctx(sub_user, prop, property_id)
    return rates_router.get_rates_grid(
        start_date=start_date,
        days=days,
        property_id=scoped_prop.id,
        prop=scoped_prop,
        _user=shadow_user,
        db=db,
    )


@router.put("/rates/publish")
def staff_publish_rates(
    payload: PublishRatesRequest,
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("rates.publish")
    ),
    db: Session = Depends(get_db),
) -> Any:
    sub_user, _role, prop, _perms = ctx
    shadow_user, scoped_prop = _shadow_owner_ctx(sub_user, prop, property_id)
    return rates_router.publish_rates(
        payload=payload,
        property_id=scoped_prop.id,
        prop=scoped_prop,
        _user=shadow_user,
        db=db,
    )


@router.get("/bookings")
def staff_bookings(
    property_id: int | None = Query(default=None),
    status_filter: str = Query(default="all"),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("reservations.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_bookings(
        property_id=property_id,
        status_filter=status_filter,
        ctx=_shadow_owner_ctx(sub_user, prop, property_id),
        db=db,
    )


@router.patch("/bookings/{booking_id}/status")
def staff_update_booking_status(
    booking_id: str,
    payload: ha_router.OwnerBookingStatusRequest,
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("reservations.edit")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_update_booking_status(
        booking_id=booking_id,
        payload=payload,
        ctx=_shadow_owner_ctx(sub_user, prop, property_id),
        db=db,
    )


@router.get("/guests")
def staff_guests(
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("guests.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_guests(
        property_id=property_id, ctx=_shadow_owner_ctx(sub_user, prop, property_id), db=db
    )


@router.get("/reports")
def staff_reports(
    property_id: int | None = Query(default=None),
    ctx: tuple[HotelSubUser, HotelRole, Property, list[str]] = Depends(
        require_hotel_staff_permission("reports.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sub_user, _role, prop, _perms = ctx
    return ha_router.owner_reports(
        property_id=property_id, ctx=_shadow_owner_ctx(sub_user, prop, property_id), db=db
    )
