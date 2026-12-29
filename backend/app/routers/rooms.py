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
    require_permission,
    resolve_hotel_context,
)
from app.services.aiosell import check_sandbox_property_guard, push_dated_inventory_updates
from app.services.php_inventory_sync import sync_property_inventory_to_php
from app.services.inventory_service import (
    compute_room_inventory_metrics,
    create_room_block,
    has_room_blocks_table,
    release_room_block,
    sync_manual_inventory_blocks,
    unblock_room_quantity,
)
from app.models import AuthSession, DailyInventory, Property, RoomBlock, RoomType, User
from app.schemas import (
    RoomBlockCreateRequest,
    RoomBlockOut,
    RoomBlockUnblockDateOut,
    RoomBlockUnblockRequest,
    RoomBlockUnblockResponse,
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

    metrics = compute_room_inventory_metrics(db, prop.id, room_types, dates, inv_map)

    flat_inventory: dict[str, int] = {}
    room_outputs: list[RoomInventoryTypeOut] = []
    daily_summary: dict[str, dict[str, int]] = {}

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
            avail = metrics["available"].get((rt.id, d), rt_total)
            flat_inventory[f"{rt_code}|{d.isoformat()}"] = avail

    for d in dates:
        avail_sum = sum(metrics["available"].get((rt.id, d), _rt_total_rooms(rt)) for rt in room_types)
        sold_sum = sum(metrics["sold"].get((rt.id, d), 0) for rt in room_types)
        blocked_sum = sum(metrics["blocked"].get((rt.id, d), 0) for rt in room_types)
        sellable_sum = max(0, total_rooms_sum - blocked_sum)
        occ_pct = min(100, max(0, round((sold_sum / sellable_sum) * 100))) if sellable_sum > 0 else 0
        daily_summary[d.isoformat()] = {
            "total_available_rooms": avail_sum,
            "occupied_rooms": sold_sum,
            "blocked_rooms": blocked_sum,
            "sellable_rooms": sellable_sum,
            "occupancy_pct": occ_pct,
        }

    return RoomsInventoryResponse(
        start_date=start_date,
        days=days,
        dates=dates,
        total_rooms=total_rooms_sum,
        room_types=room_outputs,
        inventory=flat_inventory,
        daily_summary=daily_summary,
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

    update_dates = sorted({item.stay_date for item in payload.updates})
    metrics = compute_room_inventory_metrics(db, prop.id, room_types, update_dates, {})

    has_blocks_tbl = has_room_blocks_table(db)
    deduped: dict[tuple[int, date], tuple[str, int, int, int]] = {}
    for item in payload.updates:
        rt = rooms_by_code.get(item.room_type_id)
        if rt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown room type '{item.room_type_id}'.",
            )
        rt_total = _rt_total_rooms(rt)
        sold_cnt = metrics["sold"].get((rt.id, item.stay_date), 0)
        blocked_cnt = metrics["blocked"].get((rt.id, item.stay_date), 0)
        max_eligible = max(0, rt_total - sold_cnt) if has_blocks_tbl else max(0, rt_total - sold_cnt - blocked_cnt)
        if item.available_rooms > max_eligible:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Available rooms for {rt.name} on {item.stay_date.isoformat()} "
                    f"cannot exceed remaining eligible rooms ({max_eligible}; total {rt_total}, sold {sold_cnt})."
                ),
            )
        deduped[(rt.id, item.stay_date)] = (_rt_code(rt), item.available_rooms, rt_total, sold_cnt)

    upsert_values = [
        {"room_type_id": room_id, "stay_date": stay_date, "available_rooms": avail}
        for (room_id, stay_date), (_, avail, _, _) in deduped.items()
    ]

    try:
        dialect = (db.bind.dialect.name if db.bind is not None else "mysql").lower()
        if dialect in ("mysql", "mariadb"):
            stmt = mysql_insert(DailyInventory).values(upsert_values)
            stmt = stmt.on_duplicate_key_update(available_rooms=stmt.inserted.available_rooms)
            db.execute(stmt)
        else:
            for val in upsert_values:
                existing = db.scalar(
                    select(DailyInventory).where(
                        DailyInventory.room_type_id == val["room_type_id"],
                        DailyInventory.stay_date == val["stay_date"],
                    )
                )
                if existing is not None:
                    existing.available_rooms = val["available_rooms"]
                else:
                    db.add(DailyInventory(**val))
        if has_blocks_tbl:
            rooms_by_id = {rt.id: rt for rt in room_types}
            for (room_id, stay_date), (_, avail, rt_total, sold_cnt) in deduped.items():
                sync_manual_inventory_blocks(
                    db,
                    prop=prop,
                    room=rooms_by_id[room_id],
                    stay_date=stay_date,
                    target_available=avail,
                    user=_user,
                    total=rt_total,
                    sold=sold_cnt,
                )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save room availability to MySQL.",
        ) from exc

    updates_by_date: dict[date, list[dict]] = {}
    for (_, stay_date), (room_code, avail, _, _) in deduped.items():
        updates_by_date.setdefault(stay_date, []).append(
            {"room_code": room_code, "available": avail}
        )
    sync_res = check_sandbox_property_guard(prop.id) or push_dated_inventory_updates(
        updates_by_date=updates_by_date,
        hotel_code=prop.external_hotel_id,
    )
    touched_room_ids = {room_id for (room_id, _) in deduped.keys()}
    touched_rooms = [rt for rt in room_types if rt.id in touched_room_ids]
    php_res = sync_property_inventory_to_php(
        db,
        property_id=prop.id,
        room_types=touched_rooms,
        target_dates=update_dates,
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
        php_sync=php_res,
    )


@router.get("/blocks", response_model=list[RoomBlockOut])
def list_room_blocks(
    request: Request,
    property_id: int | None = Query(default=None, ge=1),
    status_filter: str = Query(default="active"),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> list[RoomBlockOut]:
    """List room blocks for the authenticated property."""
    _user, session_row = session_ctx
    if "update_rooms" not in get_effective_permissions(_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, property_id, active_property_id=active_prop_id
    )
    if not has_room_blocks_table(db):
        return []

    room_types = {
        rt.id: rt
        for rt in db.scalars(select(RoomType).where(RoomType.property_id == prop.id))
    }
    stmt = select(RoomBlock).where(RoomBlock.property_id == prop.id)
    if status_filter != "all":
        stmt = stmt.where(RoomBlock.status == status_filter)
    from app.models import PhysicalRoom

    blocks = list(db.scalars(stmt.order_by(RoomBlock.start_date.asc(), RoomBlock.id.desc())))
    pr_ids = {getattr(b, "physical_room_id", None) for b in blocks if getattr(b, "physical_room_id", None) is not None}
    pr_map = (
        {
            pr.id: pr.room_number
            for pr in db.scalars(
                select(PhysicalRoom).where(PhysicalRoom.property_id == prop.id, PhysicalRoom.id.in_(pr_ids))
            )
        }
        if pr_ids
        else {}
    )
    out: list[RoomBlockOut] = []
    for blk in blocks:
        rt = room_types.get(blk.room_type_id)
        pr_id = getattr(blk, "physical_room_id", None)
        out.append(
            RoomBlockOut(
                id=blk.id,
                property_id=blk.property_id,
                room_type_id=_rt_code(rt) if rt else str(blk.room_type_id),
                room_name=rt.name if rt else f"Room #{blk.room_type_id}",
                physical_room_id=pr_id,
                room_number=pr_map.get(pr_id) if pr_id is not None else None,
                quantity=blk.quantity,
                start_date=blk.start_date,
                end_date=blk.end_date,
                reason=blk.reason,
                notes=blk.notes,
                status=blk.status,
                created_by_user_id=blk.created_by_user_id,
                created_at=blk.created_at,
                released_at=blk.released_at,
            )
        )
    return out


@router.post("/blocks", response_model=RoomBlockOut, status_code=status.HTTP_201_CREATED)
def create_property_room_block(
    payload: RoomBlockCreateRequest,
    request: Request,
    _perm: User = Depends(require_permission("update_rooms")),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> RoomBlockOut:
    """Block rooms for a room category and date range within the authenticated property."""
    _user, session_row = session_ctx
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, payload.property_id, active_property_id=active_prop_id
    )
    room_types = list(db.scalars(select(RoomType).where(RoomType.property_id == prop.id)))
    rooms_by_code = {_rt_code(rt): rt for rt in room_types}
    physical_room_id = getattr(payload, "physical_room_id", None)
    if physical_room_id is not None:
        from app.models import PhysicalRoom

        pr = db.scalar(
            select(PhysicalRoom).where(
                PhysicalRoom.id == int(physical_room_id),
                PhysicalRoom.property_id == prop.id,
            )
        )
        if pr is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Physical room not found for this property.",
            )
        room = next((rt for rt in room_types if rt.id == pr.room_type_id), None)
        if room is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found.")
    else:
        room = rooms_by_code.get(payload.room_type_id)
        if room is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown room type '{payload.room_type_id}'.",
            )

    blk = create_room_block(
        db,
        prop=prop,
        room=room,
        user=_user,
        quantity=payload.quantity,
        start_date=payload.start_date,
        end_date=payload.end_date,
        reason=payload.reason,
        notes=payload.notes,
        physical_room_id=physical_room_id,
        request=request,
    )
    return RoomBlockOut(
        id=blk.id,
        property_id=blk.property_id,
        room_type_id=_rt_code(room),
        room_name=room.name,
        quantity=blk.quantity,
        start_date=blk.start_date,
        end_date=blk.end_date,
        reason=blk.reason,
        notes=blk.notes,
        status=blk.status,
        created_by_user_id=blk.created_by_user_id,
        created_at=blk.created_at,
        released_at=blk.released_at,
    )


@router.post("/blocks/unblock", response_model=RoomBlockUnblockResponse)
def unblock_property_rooms(
    payload: RoomBlockUnblockRequest,
    request: Request,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> RoomBlockUnblockResponse:
    """Unblock a specific quantity of blocked rooms for a room category and date range."""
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
    room_types = list(db.scalars(select(RoomType).where(RoomType.property_id == prop.id)))
    rooms_by_code = {_rt_code(rt): rt for rt in room_types}
    room = rooms_by_code.get(payload.room_type_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown room type '{payload.room_type_id}'.",
        )

    date_results = unblock_room_quantity(
        db,
        prop=prop,
        room=room,
        user=_user,
        quantity=payload.quantity,
        start_date=payload.start_date,
        end_date=payload.end_date,
        request=request,
    )
    return RoomBlockUnblockResponse(
        message=f"Unblocked {payload.quantity} room(s) for {room.name}.",
        room_type_id=_rt_code(room),
        unblocked_quantity=payload.quantity,
        dates=[RoomBlockUnblockDateOut(**row) for row in date_results],
    )


@router.delete("/blocks/{block_id}", response_model=RoomBlockOut)
@router.post("/blocks/{block_id}/release", response_model=RoomBlockOut)
def release_property_room_block(
    block_id: int,
    request: Request,
    property_id: int | None = Query(default=None, ge=1),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    _perm_user: User = Depends(require_permission("update_rooms")),
    db: Session = Depends(get_db),
) -> RoomBlockOut:
    """Release an active room block and restore eligible inventory."""
    _user, session_row = session_ctx
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, property_id, active_property_id=active_prop_id
    )
    blk = release_room_block(db, prop=prop, block_id=block_id, user=_user, request=request)
    rt = db.get(RoomType, blk.room_type_id)
    return RoomBlockOut(
        id=blk.id,
        property_id=blk.property_id,
        room_type_id=_rt_code(rt) if rt else str(blk.room_type_id),
        room_name=rt.name if rt else f"Room #{blk.room_type_id}",
        quantity=blk.quantity,
        start_date=blk.start_date,
        end_date=blk.end_date,
        reason=blk.reason,
        notes=blk.notes,
        status=blk.status,
        created_by_user_id=blk.created_by_user_id,
        created_at=blk.created_at,
        released_at=blk.released_at,
    )
