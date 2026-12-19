"""API endpoints for the Bulk Update page."""

from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.routers.bookings import expire_tentative_bookings
from app.security import (
    get_active_hotel_access_property_id,
    get_current_session,
    get_effective_permissions,
    require_permission,
    resolve_hotel_context,
)
from app.models import (
    AuthSession,
    DailyInventory,
    DailyInventoryRestriction,
    DailyRate,
    DailyRestriction,
    Property,
    RatePlan,
    RatePublishLog,
    RoomType,
    User,
)
from app.schemas import (
    BulkInventoryRequest,
    BulkInventoryRestrictionsRequest,
    BulkRatePlanOptionOut,
    BulkRateRestrictionsRequest,
    BulkRatesRequest,
    BulkRestrictionsSaveResponse,
    BulkUpdateOptionsResponse,
    BulkUpdateResponse,
    DailyRestrictionOut,
    InventoryRestrictionOut,
    RestrictionLogsResponse,
    RoomInventoryTypeOut,
)
from app.services.aiosell import (
    get_aiosell_status,
    push_inventory_restrictions,
    push_inventory_update,
    push_rate_restrictions,
    push_rates_update,
)
from app.services.inventory_service import (
    compute_room_inventory_metrics,
    has_room_blocks_table,
    room_total_count,
    sync_manual_inventory_blocks,
)
from app.services.php_inventory_sync import (
    resolve_php_rateplan_code,
    sync_property_inventory_to_php,
    sync_property_rates_to_php,
)

router = APIRouter(prefix="/api/bulk-update", tags=["Bulk Update"])

WEEKDAY_NAME_TO_PYTHON = {
    "Mon": 0,
    "Tue": 1,
    "Wed": 2,
    "Thu": 3,
    "Fri": 4,
    "Sat": 5,
    "Sun": 6,
}


def _get_primary_property(db: Session) -> Property:
    """Return the active property or raise 404 if database is unseeded."""
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No property configured in database. Run seed script first.",
        )
    return prop


def _expand_date_range(from_date: date, to_date: date) -> list[date]:
    """Validate and expand an inclusive date range (max 366 days)."""
    if to_date < from_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="To Date cannot be earlier than From Date.",
        )
    span = (to_date - from_date).days + 1
    if span > 366:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date range cannot exceed 366 days.",
        )
    return [from_date + timedelta(days=offset) for offset in range(span)]


@router.get("/options", response_model=BulkUpdateOptionsResponse)
def get_bulk_update_options(
    stay_date: date = Query(default_factory=date.today),
    _user: User = Depends(require_permission("bulk_update")),
    db: Session = Depends(get_db),
) -> BulkUpdateOptionsResponse:
    """Return MySQL room types, rate plans, and current values for the given stay_date."""
    expire_tentative_bookings(db)
    prop = _get_primary_property(db)

    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    if not room_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No room types found for this property.",
        )

    room_ids = [rt.id for rt in room_types]
    plan_ids = [rp.id for rt in room_types for rp in rt.rate_plans]

    inv_rows = db.scalars(
        select(DailyInventory).where(
            DailyInventory.room_type_id.in_(room_ids),
            DailyInventory.stay_date == stay_date,
        )
    )
    inv_map = {row.room_type_id: row.available_rooms for row in inv_rows}

    rate_map: dict[int, int] = {}
    rate_restr_map: dict[int, DailyRestriction] = {}
    if plan_ids:
        rate_rows = db.scalars(
            select(DailyRate).where(
                DailyRate.rate_plan_id.in_(plan_ids),
                DailyRate.stay_date == stay_date,
            )
        )
        rate_map = {row.rate_plan_id: row.rate for row in rate_rows}

        restr_rows = db.scalars(
            select(DailyRestriction).where(
                DailyRestriction.rate_plan_id.in_(plan_ids),
                DailyRestriction.stay_date == stay_date,
            )
        )
        rate_restr_map = {row.rate_plan_id: row for row in restr_rows}

    inv_restr_rows = db.scalars(
        select(DailyInventoryRestriction).where(
            DailyInventoryRestriction.room_type_id.in_(room_ids),
            DailyInventoryRestriction.stay_date == stay_date,
        )
    )
    inv_restr_map = {row.room_type_id: row for row in inv_restr_rows}

    room_outputs: list[RoomInventoryTypeOut] = []
    plan_outputs: list[BulkRatePlanOptionOut] = []
    current_inventory: dict[str, int] = {}
    current_rates: dict[str, int] = {}
    current_rate_restrictions: dict[str, dict] = {}
    current_inventory_restrictions: dict[str, dict] = {}

    for rt in room_types:
        room_outputs.append(
            RoomInventoryTypeOut(id=rt.code, name=rt.name, total_rooms=rt.total_rooms)
        )
        raw_avail = inv_map.get(rt.id, rt.total_rooms)
        current_inventory[rt.code] = max(0, min(rt.total_rooms, raw_avail))

        inv_r = inv_restr_map.get(rt.id)
        current_inventory_restrictions[rt.code] = {
            "stop_sell": bool(inv_r.stop_sell) if inv_r else False,
            "close_on_arrival": bool(inv_r.closed_to_arrival) if inv_r else False,
            "close_on_departure": bool(inv_r.closed_to_departure) if inv_r else False,
            "min_stay": inv_r.min_stay if inv_r else None,
            "max_stay": inv_r.max_stay if inv_r else None,
        }

        sorted_plans = sorted(rt.rate_plans, key=lambda p: (p.sort_order, p.id))
        for rp in sorted_plans:
            plan_outputs.append(
                BulkRatePlanOptionOut(
                    id=rp.code,
                    room_id=rt.code,
                    label=rp.label,
                    bold=rp.is_bold,
                    base=rp.base_rate,
                )
            )
            current_rates[rp.code] = rate_map.get(rp.id, rp.base_rate)
            r_row = rate_restr_map.get(rp.id)
            current_rate_restrictions[rp.code] = {
                "stop_sell": bool(r_row.stop_sell) if r_row else False,
                "close_on_arrival": bool(r_row.closed_to_arrival) if r_row else False,
                "close_on_departure": bool(r_row.closed_to_departure) if r_row else False,
                "min_stay": r_row.min_stay if r_row else 1,
                "min_stay_arrival": r_row.min_stay_arrival if r_row else None,
                "max_stay": r_row.max_stay if r_row else None,
                "max_stay_arrival": r_row.max_stay_arrival if r_row else None,
                "exact_stay_arrival": r_row.exact_stay_arrival if r_row else None,
                "min_advance_reservation": r_row.min_advance_reservation if r_row else None,
                "max_advance_reservation": r_row.max_advance_reservation if r_row else None,
            }

    aiosell_info = get_aiosell_status()
    return BulkUpdateOptionsResponse(
        room_types=room_outputs,
        rate_plans=plan_outputs,
        current_inventory=current_inventory,
        current_rates=current_rates,
        channels=aiosell_info["channels"],
        aiosell_configured=aiosell_info["configured"],
        aiosell_missing_fields=aiosell_info["missing_fields"],
        current_rate_restrictions=current_rate_restrictions,
        current_inventory_restrictions=current_inventory_restrictions,
    )


@router.post("/inventory", response_model=BulkUpdateResponse)
def bulk_update_inventory(
    payload: BulkInventoryRequest,
    request: Request,
    property_id: int | None = Query(default=None, ge=1),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> BulkUpdateResponse:
    """Apply room availability counts across the selected date range in MySQL."""
    _user, session_row = session_ctx
    if "bulk_update" not in get_effective_permissions(_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, property_id, active_property_id=active_prop_id
    )
    target_dates = _expand_date_range(payload.from_date, payload.to_date)

    room_types = list(
        db.scalars(select(RoomType).where(RoomType.property_id == prop.id))
    )
    rooms_by_code = {rt.code: rt for rt in room_types}
    metrics = compute_room_inventory_metrics(db, prop.id, room_types, target_dates, {})
    has_blocks_tbl = has_room_blocks_table(db)

    deduped_items: dict[int, int] = {}
    for item in payload.items:
        rt = rooms_by_code.get(item.room_type_id)
        if rt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown room type '{item.room_type_id}'.",
            )
        rt_total = room_total_count(rt)
        for d in target_dates:
            sold_cnt = metrics["sold"].get((rt.id, d), 0)
            blocked_cnt = metrics["blocked"].get((rt.id, d), 0)
            max_eligible = max(0, rt_total - sold_cnt) if has_blocks_tbl else max(0, rt_total - sold_cnt - blocked_cnt)
            if item.count > max_eligible:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Inventory for {rt.name} on {d.isoformat()} cannot exceed remaining eligible rooms "
                        f"({max_eligible}; total {rt_total}, sold {sold_cnt})."
                    ),
                )
        deduped_items[rt.id] = item.count

    upsert_values = [
        {"room_type_id": room_id, "stay_date": stay_date, "available_rooms": count}
        for room_id, count in deduped_items.items()
        for stay_date in target_dates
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
            for room_id, count in deduped_items.items():
                rt = rooms_by_id[room_id]
                rt_total = room_total_count(rt)
                for d in target_dates:
                    sold_cnt = metrics["sold"].get((room_id, d), 0)
                    sync_manual_inventory_blocks(
                        db,
                        prop=prop,
                        room=rt,
                        stay_date=d,
                        target_available=count,
                        user=_user,
                        total=rt_total,
                        sold=sold_cnt,
                    )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save bulk inventory update to MySQL.",
        ) from exc

    rooms_by_id = {rt.id: rt.code for rt in room_types}
    aiosell_room_items = [
        {"room_code": rooms_by_id[room_id], "available": count}
        for room_id, count in deduped_items.items()
    ]
    sync_res = push_inventory_update(target_dates=target_dates, room_items=aiosell_room_items)
    touched_rooms = [rt for rt in room_types if rt.id in deduped_items]
    sync_property_inventory_to_php(
        db,
        property_id=prop.id,
        room_types=touched_rooms,
        target_dates=target_dates,
    )
    msg = "Bulk Update Successful."
    if sync_res.get("pushed"):
        msg = f"Bulk Update Successful. Aiosell: {sync_res.get('message', 'Synced.')}"
    elif sync_res.get("skipped"):
        msg = f"Saved to database. {sync_res.get('message', '')}".strip()
    else:
        msg = f"Saved to database, but Aiosell inventory sync failed: {sync_res.get('message', 'Unknown error')}"

    return BulkUpdateResponse(
        message=msg,
        updated_count=len(upsert_values),
        updated_at=datetime.now(timezone.utc),
        aiosell_sync=sync_res,
    )


@router.post("/restrictions-rates", response_model=BulkRestrictionsSaveResponse)
def bulk_update_rate_restrictions(
    payload: BulkRateRestrictionsRequest,
    _user: User = Depends(require_permission("bulk_update")),
    db: Session = Depends(get_db),
) -> BulkRestrictionsSaveResponse:
    """Persist Bulk Update -> Restrictions (Rates) in TiDB Cloud and sync to Aiosell if configured."""
    prop = _get_primary_property(db)
    all_dates = _expand_date_range(payload.from_date, payload.to_date)

    allowed_weekdays = {WEEKDAY_NAME_TO_PYTHON[day] for day in payload.weekdays}
    target_dates = [d for d in all_dates if d.weekday() in allowed_weekdays]
    if not target_dates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No dates in the selected range match the chosen weekdays.",
        )

    plan_rows = list(
        db.scalars(
            select(RatePlan)
            .join(RoomType, RatePlan.room_type_id == RoomType.id)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RatePlan.room_type))
        )
    )
    plans_by_code = {rp.code: rp for rp in plan_rows}

    enabled_cols = set(payload.enabled_columns or [])
    all_rate_cols = {
        "stop_sell",
        "close_on_arrival",
        "close_on_departure",
        "min_stay",
        "min_stay_arrival",
        "max_stay",
        "max_stay_arrival",
        "exact_stay_arrival",
        "min_advance_reservation",
        "max_advance_reservation",
    }
    active_cols = enabled_cols & all_rate_cols if enabled_cols else all_rate_cols
    if not active_cols:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enable at least one restriction column to update.",
        )

    deduped_items: dict[int, tuple[RatePlan, dict]] = {}
    for item in payload.items:
        rp = plans_by_code.get(item.rate_plan_id)
        if rp is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown rate plan '{item.rate_plan_id}'.",
            )
        if item.min_stay is not None and item.max_stay is not None and item.max_stay < item.min_stay:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Maximum Stay cannot be less than Minimum Stay for {rp.label}.",
            )
        if (
            item.min_stay_arrival is not None
            and item.max_stay_arrival is not None
            and item.max_stay_arrival < item.min_stay_arrival
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Maximum Stay Arrival cannot be less than Minimum Stay Arrival for {rp.label}.",
            )
        if (
            item.min_advance_reservation is not None
            and item.max_advance_reservation is not None
            and item.max_advance_reservation < item.min_advance_reservation
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Maximum Advance Reservation cannot be less than Minimum Advance Reservation for {rp.label}.",
            )
        deduped_items[rp.id] = (rp, item.model_dump())

    upsert_values = []
    for plan_id, (_, data) in deduped_items.items():
        for stay_date in target_dates:
            upsert_values.append(
                {
                    "rate_plan_id": plan_id,
                    "stay_date": stay_date,
                    "stop_sell": data["stop_sell"],
                    "closed_to_arrival": data["close_on_arrival"],
                    "closed_to_departure": data["close_on_departure"],
                    "min_stay": data["min_stay"],
                    "min_stay_arrival": data["min_stay_arrival"],
                    "max_stay": data["max_stay"],
                    "max_stay_arrival": data["max_stay_arrival"],
                    "exact_stay_arrival": data["exact_stay_arrival"],
                    "min_advance_reservation": data["min_advance_reservation"],
                    "max_advance_reservation": data["max_advance_reservation"],
                }
            )

    try:
        stmt = mysql_insert(DailyRestriction).values(upsert_values)
        col_map = {
            "stop_sell": ("stop_sell", stmt.inserted.stop_sell),
            "close_on_arrival": ("closed_to_arrival", stmt.inserted.closed_to_arrival),
            "close_on_departure": ("closed_to_departure", stmt.inserted.closed_to_departure),
            "min_stay": ("min_stay", stmt.inserted.min_stay),
            "min_stay_arrival": ("min_stay_arrival", stmt.inserted.min_stay_arrival),
            "max_stay": ("max_stay", stmt.inserted.max_stay),
            "max_stay_arrival": ("max_stay_arrival", stmt.inserted.max_stay_arrival),
            "exact_stay_arrival": ("exact_stay_arrival", stmt.inserted.exact_stay_arrival),
            "min_advance_reservation": (
                "min_advance_reservation",
                stmt.inserted.min_advance_reservation,
            ),
            "max_advance_reservation": (
                "max_advance_reservation",
                stmt.inserted.max_advance_reservation,
            ),
        }
        update_cols = {
            db_col: inserted_col
            for req_col, (db_col, inserted_col) in col_map.items()
            if req_col in active_cols
        }
        stmt = stmt.on_duplicate_key_update(**update_cols)
        db.execute(stmt)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save rate restrictions to database.",
        ) from exc

    aiosell_items = []
    for _, (rp, data) in deduped_items.items():
        restrictions_obj: dict[str, object] = {}
        if "stop_sell" in active_cols:
            restrictions_obj["stopSell"] = data["stop_sell"]
        if "close_on_arrival" in active_cols:
            restrictions_obj["closeOnArrival"] = data["close_on_arrival"]
        if "close_on_departure" in active_cols:
            restrictions_obj["closeOnDeparture"] = data["close_on_departure"]
        if "min_stay" in active_cols:
            restrictions_obj["minimumStay"] = data["min_stay"]
        if "min_stay_arrival" in active_cols:
            restrictions_obj["minimumStayArrival"] = data["min_stay_arrival"]
        if "max_stay" in active_cols:
            restrictions_obj["maximumStay"] = data["max_stay"]
        if "max_stay_arrival" in active_cols:
            restrictions_obj["maximumStayArrival"] = data["max_stay_arrival"]
        if "exact_stay_arrival" in active_cols:
            restrictions_obj["exactStayArrival"] = data["exact_stay_arrival"]
        if "min_advance_reservation" in active_cols:
            restrictions_obj["minimumAdvanceReservation"] = data["min_advance_reservation"]
        if "max_advance_reservation" in active_cols:
            restrictions_obj["maximumAdvanceReservation"] = data["max_advance_reservation"]
        aiosell_items.append(
            {
                "room_code": rp.room_type.code,
                "rateplan_code": rp.code,
                "restrictions": restrictions_obj,
            }
        )

    sync_res = push_rate_restrictions(
        to_channels=payload.channels,
        target_dates=target_dates,
        rate_items=aiosell_items,
    )

    msg = "Restrictions (Rates) saved successfully."
    if sync_res.get("pushed"):
        msg = f"Restrictions (Rates) saved. Aiosell: {sync_res.get('message', 'Synced.')}"
    elif sync_res.get("skipped"):
        msg = f"Restrictions (Rates) saved to database. {sync_res.get('message', '')}".strip()
    else:
        msg = f"Restrictions (Rates) saved to database, but Aiosell sync failed: {sync_res.get('message', 'Unknown error')}"

    return BulkRestrictionsSaveResponse(
        message=msg,
        updated_count=len(upsert_values),
        dates_count=len(target_dates),
        updated_at=datetime.now(timezone.utc),
        aiosell_sync=sync_res,
    )


@router.post("/restrictions-inventory", response_model=BulkRestrictionsSaveResponse)
def bulk_update_inventory_restrictions(
    payload: BulkInventoryRestrictionsRequest,
    _user: User = Depends(require_permission("bulk_update")),
    db: Session = Depends(get_db),
) -> BulkRestrictionsSaveResponse:
    """Persist Bulk Update -> Restrictions (Inventory) in TiDB Cloud and sync to Aiosell if configured."""
    prop = _get_primary_property(db)
    all_dates = _expand_date_range(payload.from_date, payload.to_date)

    allowed_weekdays = {WEEKDAY_NAME_TO_PYTHON[day] for day in payload.weekdays}
    target_dates = [d for d in all_dates if d.weekday() in allowed_weekdays]
    if not target_dates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No dates in the selected range match the chosen weekdays.",
        )

    room_types = list(db.scalars(select(RoomType).where(RoomType.property_id == prop.id)))
    rooms_by_code = {rt.code: rt for rt in room_types}

    enabled_cols = set(payload.enabled_columns or [])
    all_inv_cols = {
        "stop_sell",
        "close_on_arrival",
        "close_on_departure",
        "min_stay",
        "max_stay",
    }
    active_cols = enabled_cols & all_inv_cols if enabled_cols else all_inv_cols
    if not active_cols:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enable at least one restriction column to update.",
        )

    deduped_items: dict[int, tuple[RoomType, dict]] = {}
    for item in payload.items:
        rt = rooms_by_code.get(item.room_type_id)
        if rt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown room type '{item.room_type_id}'.",
            )
        if item.min_stay is not None and item.max_stay is not None and item.max_stay < item.min_stay:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Maximum Stay cannot be less than Minimum Stay for {rt.name}.",
            )
        deduped_items[rt.id] = (rt, item.model_dump())

    upsert_values = []
    for room_id, (_, data) in deduped_items.items():
        for stay_date in target_dates:
            upsert_values.append(
                {
                    "room_type_id": room_id,
                    "stay_date": stay_date,
                    "stop_sell": data["stop_sell"],
                    "closed_to_arrival": data["close_on_arrival"],
                    "closed_to_departure": data["close_on_departure"],
                    "min_stay": data["min_stay"],
                    "max_stay": data["max_stay"],
                }
            )

    try:
        stmt = mysql_insert(DailyInventoryRestriction).values(upsert_values)
        col_map = {
            "stop_sell": ("stop_sell", stmt.inserted.stop_sell),
            "close_on_arrival": ("closed_to_arrival", stmt.inserted.closed_to_arrival),
            "close_on_departure": ("closed_to_departure", stmt.inserted.closed_to_departure),
            "min_stay": ("min_stay", stmt.inserted.min_stay),
            "max_stay": ("max_stay", stmt.inserted.max_stay),
        }
        update_cols = {
            db_col: inserted_col
            for req_col, (db_col, inserted_col) in col_map.items()
            if req_col in active_cols
        }
        stmt = stmt.on_duplicate_key_update(**update_cols)
        db.execute(stmt)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save inventory restrictions to database.",
        ) from exc

    aiosell_items = []
    for _, (rt, data) in deduped_items.items():
        restrictions_obj: dict[str, object] = {}
        if "stop_sell" in active_cols:
            restrictions_obj["stopSell"] = data["stop_sell"]
        if "close_on_arrival" in active_cols:
            restrictions_obj["closeOnArrival"] = data["close_on_arrival"]
        if "close_on_departure" in active_cols:
            restrictions_obj["closeOnDeparture"] = data["close_on_departure"]
        if "min_stay" in active_cols:
            restrictions_obj["minimumStay"] = data["min_stay"]
        if "max_stay" in active_cols:
            restrictions_obj["maximumStay"] = data["max_stay"]
        aiosell_items.append({"room_code": rt.code, "restrictions": restrictions_obj})

    sync_res = push_inventory_restrictions(
        to_channels=payload.channels,
        target_dates=target_dates,
        room_items=aiosell_items,
    )

    msg = "Restrictions (Inventory) saved successfully."
    if sync_res.get("pushed"):
        msg = f"Restrictions (Inventory) saved. Aiosell: {sync_res.get('message', 'Synced.')}"
    elif sync_res.get("skipped"):
        msg = f"Restrictions (Inventory) saved to database. {sync_res.get('message', '')}".strip()
    else:
        msg = f"Restrictions (Inventory) saved to database, but Aiosell sync failed: {sync_res.get('message', 'Unknown error')}"

    return BulkRestrictionsSaveResponse(
        message=msg,
        updated_count=len(upsert_values),
        dates_count=len(target_dates),
        updated_at=datetime.now(timezone.utc),
        aiosell_sync=sync_res,
    )


@router.get("/restriction-logs", response_model=RestrictionLogsResponse)
def get_bulk_restriction_logs(
    from_date: date = Query(default_factory=date.today),
    to_date: date | None = Query(default=None),
    _user: User = Depends(require_permission("bulk_update")),
    db: Session = Depends(get_db),
) -> RestrictionLogsResponse:
    """Return saved rate and inventory restrictions from TiDB Cloud for calendar & log modals."""
    effective_to = to_date or (from_date + timedelta(days=30))
    if effective_to < from_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="To Date cannot be earlier than From Date.",
        )
    prop = _get_primary_property(db)
    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
        )
    )
    rooms_by_id = {rt.id: rt for rt in room_types}
    plans_by_id = {
        rp.id: (rp.code, rp.label, rt.name)
        for rt in room_types
        for rp in rt.rate_plans
    }

    rate_outputs: list[DailyRestrictionOut] = []
    if plans_by_id:
        rate_rows = db.scalars(
            select(DailyRestriction)
            .where(
                DailyRestriction.rate_plan_id.in_(list(plans_by_id.keys())),
                DailyRestriction.stay_date >= from_date,
                DailyRestriction.stay_date <= effective_to,
            )
            .order_by(DailyRestriction.stay_date.asc(), DailyRestriction.rate_plan_id.asc())
        )
        for row in rate_rows:
            code, label, room_name = plans_by_id[row.rate_plan_id]
            rate_outputs.append(
                DailyRestrictionOut(
                    rate_plan_id=code,
                    rate_plan_label=label,
                    room_name=room_name,
                    stay_date=row.stay_date,
                    stop_sell=bool(row.stop_sell),
                    min_stay=row.min_stay,
                    min_stay_arrival=row.min_stay_arrival,
                    max_stay=row.max_stay,
                    max_stay_arrival=row.max_stay_arrival,
                    exact_stay_arrival=row.exact_stay_arrival,
                    min_advance_reservation=row.min_advance_reservation,
                    max_advance_reservation=row.max_advance_reservation,
                    closed_to_arrival=bool(row.closed_to_arrival),
                    closed_to_departure=bool(row.closed_to_departure),
                )
            )

    inv_outputs: list[InventoryRestrictionOut] = []
    if rooms_by_id:
        inv_rows = db.scalars(
            select(DailyInventoryRestriction)
            .where(
                DailyInventoryRestriction.room_type_id.in_(list(rooms_by_id.keys())),
                DailyInventoryRestriction.stay_date >= from_date,
                DailyInventoryRestriction.stay_date <= effective_to,
            )
            .order_by(DailyInventoryRestriction.stay_date.asc(), DailyInventoryRestriction.room_type_id.asc())
        )
        for row in inv_rows:
            rt = rooms_by_id[row.room_type_id]
            inv_outputs.append(
                InventoryRestrictionOut(
                    room_type_id=rt.code,
                    room_name=rt.name,
                    stay_date=row.stay_date,
                    stop_sell=bool(row.stop_sell),
                    close_on_arrival=bool(row.closed_to_arrival),
                    close_on_departure=bool(row.closed_to_departure),
                    min_stay=row.min_stay,
                    max_stay=row.max_stay,
                    updated_at=row.updated_at,
                )
            )

    return RestrictionLogsResponse(
        rate_restrictions=rate_outputs,
        inventory_restrictions=inv_outputs,
    )


@router.post("/rates", response_model=BulkUpdateResponse)
def bulk_update_rates(
    payload: BulkRatesRequest,
    request: Request,
    property_id: int | None = Query(default=None, ge=1),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> BulkUpdateResponse:
    """Apply rates across matching weekdays in the selected date range in MySQL."""
    _user, session_row = session_ctx
    if "bulk_update" not in get_effective_permissions(_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, property_id, active_property_id=active_prop_id
    )
    all_dates = _expand_date_range(payload.from_date, payload.to_date)

    allowed_weekdays = {WEEKDAY_NAME_TO_PYTHON[day] for day in payload.weekdays}
    target_dates = [d for d in all_dates if d.weekday() in allowed_weekdays]
    if not target_dates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No dates in the selected range match the chosen weekdays.",
        )

    plan_rows = list(
        db.scalars(
            select(RatePlan)
            .join(RoomType, RatePlan.room_type_id == RoomType.id)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RatePlan.room_type))
        )
    )
    plans_by_code = {rp.code: rp for rp in plan_rows}

    deduped_plans: dict[int, tuple[str, str, int]] = {}
    for item in payload.items:
        rp = plans_by_code.get(item.rate_plan_id)
        if rp is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown rate plan '{item.rate_plan_id}'.",
            )
        deduped_plans[rp.id] = (rp.room_type.code, rp.code, resolve_php_rateplan_code(rp), item.rate)

    upsert_values = [
        {"rate_plan_id": plan_id, "stay_date": stay_date, "rate": rate}
        for plan_id, (_, _, _, rate) in deduped_plans.items()
        for stay_date in target_dates
    ]
    log_payload = [
        {"rate_plan_id": code, "stay_date": stay_date.isoformat(), "rate": rate}
        for _, (_, code, _, rate) in deduped_plans.items()
        for stay_date in target_dates
    ]

    try:
        dialect = (db.bind.dialect.name if db.bind is not None else "mysql").lower()
        if dialect in ("mysql", "mariadb"):
            stmt = mysql_insert(DailyRate).values(upsert_values)
            stmt = stmt.on_duplicate_key_update(rate=stmt.inserted.rate)
            db.execute(stmt)
        else:
            for val in upsert_values:
                existing = db.scalar(
                    select(DailyRate).where(
                        DailyRate.rate_plan_id == val["rate_plan_id"],
                        DailyRate.stay_date == val["stay_date"],
                    )
                )
                if existing is not None:
                    existing.rate = val["rate"]
                else:
                    db.add(DailyRate(**val))
        db.add(
            RatePublishLog(
                property_id=prop.id,
                updated_count=len(upsert_values),
                payload_json=log_payload,
            )
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save bulk rate update to MySQL.",
        ) from exc

    aiosell_rate_items = [
        {"room_code": room_code, "rate": rate, "rateplan_code": plan_code}
        for _, (room_code, plan_code, _, rate) in deduped_plans.items()
    ]
    sync_res = push_rates_update(target_dates=target_dates, rate_items=aiosell_rate_items)
    php_rate_updates = [
        {
            "property_id": prop.id,
            "room_code": room_code,
            "rateplan_code": full_plan_code,
            "stay_date": stay_date,
            "rate": rate,
        }
        for _, (room_code, _, full_plan_code, rate) in deduped_plans.items()
        for stay_date in target_dates
    ]
    sync_property_rates_to_php(
        property_id=prop.id,
        rate_updates=php_rate_updates,
    )
    msg = "Bulk Update Successful."
    if sync_res.get("pushed"):
        msg = f"Bulk Update Successful. Aiosell: {sync_res.get('message', 'Synced.')}"
    elif sync_res.get("skipped"):
        msg = f"Saved to database. {sync_res.get('message', '')}".strip()
    else:
        msg = f"Saved to database, but Aiosell rate sync failed: {sync_res.get('message', 'Unknown error')}"

    return BulkUpdateResponse(
        message=msg,
        updated_count=len(upsert_values),
        updated_at=datetime.now(timezone.utc),
        aiosell_sync=sync_res,
    )
