"""API endpoints for the Update Rooms page."""

from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.bookings import expire_tentative_bookings
from app.security import (
    get_active_hotel_access_property_id,
    get_current_session,
    get_effective_permissions,
    resolve_hotel_context,
)
from app.services.aiosell import check_sandbox_property_guard, push_dated_inventory_updates
from app.models import AuthSession, DailyInventory, Property, RoomType, User
from app.schemas import (
    RoomInventoryTypeOut,
    RoomsInventoryResponse,
    SaveRoomsInventoryRequest,
    SaveRoomsInventoryResponse,
)

router = APIRouter(prefix="/api/rooms", tags=["Update Rooms"])


def _rt_code(rt: RoomType) -> str:
    return rt.code or rt.room_type_code or str(rt.id)


def _rt_total_rooms(rt: RoomType) -> int:
    if rt.total_rooms is not None:
        return rt.total_rooms
    if rt.total_inventory is not None:
        return rt.total_inventory
    return 0


def _get_primary_property(db: Session) -> Property:
    """Return the active property or raise 404 if database is unseeded."""
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No property configured in database. Run seed script first.",
        )
    return prop


def _resolve_property_for_user(
    db: Session,
    user: User,
    requested_property_id: int | None = None,
) -> Property:
    """Resolve property for Super Admin (selectable) or scoped PMS users."""
    from app.security import normalize_role

    if normalize_role(user.role) == "SUPER_ADMIN":
        target_id = requested_property_id if requested_property_id is not None else user.property_id
        if target_id is not None:
            prop = db.scalar(select(Property).where(Property.id == target_id))
            if prop is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Requested property not found.",
                )
            return prop
        return _get_primary_property(db)

    if user.property_id is not None:
        prop = db.scalar(select(Property).where(Property.id == user.property_id))
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assigned property not found.",
            )
        if requested_property_id is not None and requested_property_id != prop.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for requested property.",
            )
        return prop
    return _get_primary_property(db)


@router.get("/inventory", response_model=RoomsInventoryResponse)
def get_rooms_inventory(
    request: Request,
    start_date: date = Query(default_factory=date.today),
    days: int = Query(default=10, ge=1, le=60),
    property_id: int | None = Query(default=None, ge=1),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> RoomsInventoryResponse:
    """Fetch room types and daily available room counts for the Update Rooms window."""
    _user, session_row = session_ctx
    if "update_rooms" not in get_effective_permissions(_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    expire_tentative_bookings(db)
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, property_id, active_property_id=active_prop_id
    )
    end_date = start_date + timedelta(days=days - 1)
    dates = [start_date + timedelta(days=i) for i in range(days)]

    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    if not room_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No room types found for this property.",
        )

    room_ids = [rt.id for rt in room_types]
    inv_rows = db.scalars(
        select(DailyInventory).where(
            DailyInventory.room_type_id.in_(room_ids),
            DailyInventory.stay_date >= start_date,
            DailyInventory.stay_date <= end_date,
        )
    )
    inv_map = {(row.room_type_id, row.stay_date): row.available_rooms for row in inv_rows}

    flat_inventory: dict[str, int] = {}
    room_outputs: list[RoomInventoryTypeOut] = []

    total_rooms_sum = 0
    for rt in room_types:
        rt_code = _rt_code(rt)
        rt_total = _rt_total_rooms(rt)
        total_rooms_sum += rt_total
        room_outputs.append(
            RoomInventoryTypeOut(
                id=rt_code,
                name=rt.name,
                total_rooms=rt_total,
            )
        )
        for d in dates:
            raw_avail = inv_map.get((rt.id, d))
            effective_avail = rt_total if raw_avail is None else raw_avail
            avail = max(0, min(rt_total, effective_avail))
            flat_inventory[f"{rt_code}|{d.isoformat()}"] = avail

    return RoomsInventoryResponse(
        start_date=start_date,
        days=days,
        dates=dates,
        total_rooms=total_rooms_sum,
        room_types=room_outputs,
        inventory=flat_inventory,
    )


@router.put("/inventory", response_model=SaveRoomsInventoryResponse)
def save_rooms_inventory(
    payload: SaveRoomsInventoryRequest,
    request: Request,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> SaveRoomsInventoryResponse:
    """Validate and upsert available room counts into MySQL."""
    _user, session_row = session_ctx
    if "update_rooms" not in get_effective_permissions(_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, payload.property_id, active_property_id=active_prop_id
    )

    room_types = list(
        db.scalars(
            select(RoomType).where(RoomType.property_id == prop.id)
        )
    )
    rooms_by_code = {_rt_code(rt): rt for rt in room_types}

    deduped: dict[tuple[int, date], tuple[str, int]] = {}
    for item in payload.updates:
        rt = rooms_by_code.get(item.room_type_id)
        if rt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown room type '{item.room_type_id}'.",
            )
        rt_total = _rt_total_rooms(rt)
        if item.available_rooms > rt_total:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Available rooms for {rt.name} on {item.stay_date.isoformat()} "
                    f"cannot exceed total rooms ({rt_total})."
                ),
            )
        deduped[(rt.id, item.stay_date)] = (_rt_code(rt), item.available_rooms)

    upsert_values = [
        {"room_type_id": room_id, "stay_date": stay_date, "available_rooms": avail}
        for (room_id, stay_date), (_, avail) in deduped.items()
    ]

    try:
        stmt = mysql_insert(DailyInventory).values(upsert_values)
        stmt = stmt.on_duplicate_key_update(available_rooms=stmt.inserted.available_rooms)
        db.execute(stmt)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save room availability to MySQL.",
        ) from exc

    updates_by_date: dict[date, list[dict]] = {}
    for (_, stay_date), (room_code, avail) in deduped.items():
        updates_by_date.setdefault(stay_date, []).append(
            {"room_code": room_code, "available": avail}
        )
    sync_res = check_sandbox_property_guard(prop.id) or push_dated_inventory_updates(
        updates_by_date=updates_by_date,
        hotel_code=prop.external_hotel_id,
    )
    msg = "Availability updated successfully"
    if sync_res.get("pushed"):
        msg = f"Availability updated successfully. Aiosell: {sync_res.get('message', 'Synced.')}"
    elif sync_res.get("skipped"):
        msg = f"Availability saved to database. {sync_res.get('message', '')}".strip()
    else:
        msg = f"Availability saved to database, but Aiosell sync failed: {sync_res.get('message', 'Unknown error')}"

    return SaveRoomsInventoryResponse(
        message=msg,
        updated_count=len(upsert_values),
        updated_at=datetime.now(timezone.utc),
        aiosell_sync=sync_res,
    )
