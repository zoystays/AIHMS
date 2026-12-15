"""Permission-gated delegated APIs for Platform Sub-Users (/api/platform/*)."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PlatformRole, PlatformSubUser
from app.routers import super_admin as sa_router
from app.services.sub_users import require_platform_permission

router = APIRouter(prefix="/api/platform", tags=["Platform Sub-User Portal"])


@router.get("/dashboard")
def platform_dashboard(
    property_id: int | None = Query(default=None),
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("dashboard.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.get_dashboard(property_id=property_id, db=db)


@router.get("/hotels")
def platform_list_hotels(
    search: str = Query(default=""),
    status_filter: Literal["all", "active", "inactive"] = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("hotels.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.list_hotels(
        search=search, status_filter=status_filter, page=page, page_size=page_size, db=db
    )


@router.get("/hotels/{property_id}")
def platform_get_hotel_details(
    property_id: int,
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("hotels.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.get_hotel_details(property_id=property_id, db=db)


@router.patch("/hotels/{property_id}/status")
def platform_update_hotel_status(
    property_id: int,
    payload: sa_router.HotelStatusUpdateRequest,
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("hotels.status")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.update_hotel_status(property_id=property_id, payload=payload, db=db)


@router.get("/rooms")
def platform_list_rooms(
    search: str = Query(default=""),
    property_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("rooms.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.list_rooms_and_rate_plans(
        search=search, property_id=property_id, page=page, page_size=page_size, db=db
    )


@router.get("/bookings")
def platform_list_bookings(
    property_id: int | None = Query(default=None),
    status_filter: str = Query(default="all"),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("reservations.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.list_all_bookings(
        property_id=property_id,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
        db=db,
    )


@router.patch("/bookings/{booking_id}/status")
def platform_update_booking_status(
    booking_id: str,
    payload: sa_router.SuperAdminBookingStatusRequest,
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("reservations.edit")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.update_booking_status(booking_id=booking_id, payload=payload, db=db)


@router.get("/logs")
def platform_list_logs(
    property_id: int | None = Query(default=None),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _ctx: tuple[PlatformSubUser, PlatformRole, list[str]] = Depends(
        require_platform_permission("logs.view")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return sa_router.list_audit_logs(
        property_id=property_id, search=search, page=page, page_size=page_size, db=db
    )
