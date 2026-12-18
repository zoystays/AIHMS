"""API endpoints for property info, Update Rates grid, publishing rates, and Calendar View."""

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
    get_current_user,
    get_effective_permissions,
    require_permission,
    resolve_hotel_context,
)
from app.services.aiosell import check_sandbox_property_guard, push_dated_rates_updates
from app.services.php_inventory_sync import resolve_php_rateplan_code, sync_property_rates_to_php
from app.services.inventory_service import compute_room_inventory_metrics
from app.models import (
    AuthSession,
    DailyInventory,
    DailyRate,
    Property,
    RatePlan,
    RatePublishLog,
    RoomType,
    User,
)
from app.schemas import (
    CalendarDayOut,
    CalendarResponse,
    CalendarScopeOut,
    DateDetailInventoryOut,
    DateDetailRateOut,
    DateDetailsResponse,
    PropertyOut,
    PublishRatesRequest,
    PublishRatesResponse,
    RatePlanOut,
    RatesGridResponse,
    RoomDayInventoryOut,
    RoomTypeRatesOut,
)

router = APIRouter(prefix="/api", tags=["Rates & Inventory"])


def _rt_code(rt: RoomType) -> str:
    return rt.code or rt.room_type_code or str(rt.id)


def _rt_total_rooms(rt: RoomType) -> int:
    if rt.total_rooms is not None:
        return rt.total_rooms
    if rt.total_inventory is not None:
        return rt.total_inventory
    return 0


def _rp_code(rp: RatePlan) -> str:
    return rp.code or rp.rate_plan_code or str(rp.id)


def _calc_occupancy(available: int, total: int) -> int:
    """Return rounded occupancy percentage clamped to [0, 100]."""
    if total <= 0:
        return 0
    clamped = max(0, min(total, available))
    return round(((total - clamped) / total) * 100)


def _get_primary_property(db: Session) -> Property:
    """Return the active property or raise 404 if database is unseeded."""
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No property configured in database. Run seed script first.",
        )
    return prop


@router.get("/property", response_model=PropertyOut)
def get_property(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PropertyOut:
    """Return active property metadata for navbar and sidebar."""
    prop = _get_primary_property(db)
    return PropertyOut.model_validate(prop)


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


@router.get("/rates", response_model=RatesGridResponse)
def get_rates_grid(
    request: Request,
    start_date: date = Query(default_factory=date.today),
    days: int = Query(default=14, ge=1, le=60),
    property_id: int | None = Query(default=None, ge=1),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> RatesGridResponse:
    """Fetch room types, rate plans, daily availability, and daily rates for a date window."""
    _user, session_row = session_ctx
    if "update_rates" not in get_effective_permissions(_user):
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
            DailyInventory.stay_date >= start_date,
            DailyInventory.stay_date <= end_date,
        )
    )
    inv_map = {(row.room_type_id, row.stay_date): row.available_rooms for row in inv_rows}

    rate_map: dict[tuple[int, date], int] = {}
    if plan_ids:
        rate_rows = db.scalars(
            select(DailyRate).where(
                DailyRate.rate_plan_id.in_(plan_ids),
                DailyRate.stay_date >= start_date,
                DailyRate.stay_date <= end_date,
            )
        )
        rate_map = {(row.rate_plan_id, row.stay_date): row.rate for row in rate_rows}

    metrics = compute_room_inventory_metrics(db, prop.id, room_types, dates, inv_map)

    room_type_outputs: list[RoomTypeRatesOut] = []
    flat_rates: dict[str, int] = {}

    for rt in room_types:
        rt_code = _rt_code(rt)
        total_rooms = _rt_total_rooms(rt)
        sorted_plans = sorted(rt.rate_plans, key=lambda p: (p.sort_order or 0, p.id))
        availability: list[RoomDayInventoryOut] = []
        for d in dates:
            key = (rt.id, d)
            avail = metrics["available"].get(key, total_rooms)
            sold = metrics["sold"].get(key, 0)
            blocked = metrics["blocked"].get(key, 0)
            sellable = max(0, total_rooms - blocked)
            occ_pct = round((sold / sellable) * 100) if sellable > 0 else 0
            availability.append(
                RoomDayInventoryOut(
                    date=d,
                    available_rooms=avail,
                    occupancy_pct=min(100, max(0, occ_pct)),
                    sold_rooms=sold,
                    booking_rooms=metrics["booking_rooms"].get(key, 0),
                    booking_count=metrics["booking_counts"].get(key, 0),
                    blocked_rooms=blocked,
                    bookings=metrics["booking_details"].get(key, []),
                )
            )

        plan_outputs: list[RatePlanOut] = []
        for rp in sorted_plans:
            rp_code = _rp_code(rp)
            rp_label = rp.label or rp.name or rp_code
            rp_base = rp.base_rate if rp.base_rate is not None else 0
            plan_outputs.append(
                RatePlanOut(
                    id=rp_code,
                    label=rp_label,
                    bold=bool(rp.is_bold),
                    base=rp_base,
                )
            )
            for d in dates:
                cell_rate = rate_map.get((rp.id, d))
                effective_rate = cell_rate if cell_rate is not None else rp_base
                flat_rates[f"{rt_code}|{rp_code}|{d.isoformat()}"] = effective_rate
                flat_rates[f"{rp_code}|{d.isoformat()}"] = effective_rate

        room_type_outputs.append(
            RoomTypeRatesOut(
                id=rt_code,
                name=rt.name,
                total_rooms=total_rooms,
                rates=plan_outputs,
                availability=availability,
            )
        )

    return RatesGridResponse(
        property=PropertyOut.model_validate(prop),
        start_date=start_date,
        days=days,
        dates=dates,
        room_types=room_type_outputs,
        rates=flat_rates,
    )


@router.put("/rates/publish", response_model=PublishRatesResponse)
def publish_rates(
    payload: PublishRatesRequest,
    request: Request,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> PublishRatesResponse:
    """Validate and upsert edited daily rates into MySQL."""
    _user, session_row = session_ctx
    if "update_rates" not in get_effective_permissions(_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, _user, session_row)
    prop = resolve_hotel_context(
        db, _user, session_row, payload.property_id, active_property_id=active_prop_id
    )

    plan_rows = list(
        db.scalars(
            select(RatePlan)
            .join(RoomType, RatePlan.room_type_id == RoomType.id)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RatePlan.room_type))
        )
    )
    plans_by_code = {_rp_code(rp): rp for rp in plan_rows}
    plans_by_room_and_code = {
        (_rt_code(rp.room_type), _rp_code(rp)): rp for rp in plan_rows if rp.room_type
    }

    deduped: dict[tuple[int, date], tuple[str, str, date, int]] = {}
    for item in payload.updates:
        plan = (
            plans_by_room_and_code.get((item.room_type_id, item.rate_plan_id))
            if item.room_type_id
            else plans_by_code.get(item.rate_plan_id)
        )
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown rate plan '{item.rate_plan_id}'.",
            )
        deduped[(plan.id, item.stay_date)] = (
            _rt_code(plan.room_type),
            item.rate_plan_id,
            item.stay_date,
            item.rate,
        )

    upsert_values = [
        {"rate_plan_id": plan_id, "stay_date": stay_date, "rate": rate}
        for (plan_id, stay_date), (_, _, _, rate) in deduped.items()
    ]
    log_payload = [
        {"rate_plan_id": code, "stay_date": stay_date.isoformat(), "rate": rate}
        for _, code, stay_date, rate in deduped.values()
    ]

    try:
        dialect = (db.bind.dialect.name if db.bind is not None else "mysql").lower()
        if dialect in ("mysql", "mariadb"):
            stmt = mysql_insert(DailyRate).values(upsert_values)
            stmt = stmt.on_duplicate_key_update(
                rate=stmt.inserted.rate,
                updated_at=datetime.now(timezone.utc),
            )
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
                    existing.updated_at = datetime.now(timezone.utc)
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
            detail="Failed to save rates to MySQL.",
        ) from exc

    updates_by_date: dict[date, list[dict]] = {}
    for room_code, plan_code, stay_date, rate in deduped.values():
        updates_by_date.setdefault(stay_date, []).append(
            {"room_code": room_code, "rateplan_code": plan_code, "rate": rate}
        )
    sync_res = check_sandbox_property_guard(prop.id) or push_dated_rates_updates(
        updates_by_date=updates_by_date,
        hotel_code=prop.external_hotel_id,
    )
    plans_by_id = {rp.id: rp for rp in plan_rows}
    php_rate_updates = [
        {
            "property_id": prop.id,
            "room_code": room_code,
            "rateplan_code": resolve_php_rateplan_code(plans_by_id[plan_id]),
            "stay_date": stay_date,
            "rate": rate,
        }
        for (plan_id, _), (room_code, _, stay_date, rate) in deduped.items()
        if plan_id in plans_by_id
    ]
    php_res = sync_property_rates_to_php(
        property_id=prop.id,
        rate_updates=php_rate_updates,
    )
    msg = "Rates published successfully"
    if sync_res.get("pushed"):
        msg = f"Rates published successfully. Aiosell: {sync_res.get('message', 'Synced.')}"
    elif sync_res.get("skipped"):
        msg = f"Rates saved to database. {sync_res.get('message', '')}".strip()
    else:
        msg = f"Rates saved to database, but Aiosell sync failed: {sync_res.get('message', 'Unknown error')}"

    return PublishRatesResponse(
        message=msg,
        updated_count=len(upsert_values),
        published_at=datetime.now(timezone.utc),
        aiosell_sync=sync_res,
        php_sync=php_res,
    )


@router.get("/calendar", response_model=CalendarResponse)
def get_calendar_view(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    scope: str = Query(default="overall", min_length=1, max_length=50),
    _user: User = Depends(require_permission("update_rates")),
    db: Session = Depends(get_db),
) -> CalendarResponse:
    """Return a 42-day monthly calendar grid computed dynamically from MySQL room types."""
    expire_tentative_bookings(db)
    prop = _get_primary_property(db)

    all_room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    if not all_room_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No room types found for this property.",
        )

    scopes = [CalendarScopeOut(id="overall", label="Overall")] + [
        CalendarScopeOut(id=rt.code, label=rt.name) for rt in all_room_types
    ]

    if scope == "overall":
        target_rooms = all_room_types
    else:
        target_rooms = [rt for rt in all_room_types if rt.code == scope]
        if not target_rooms:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown calendar scope '{scope}'.",
            )

    first_of_month = date(year, month, 1)
    # Convert Python Monday=0..Sunday=6 into Sunday=0..Saturday=6
    sunday_offset = (first_of_month.weekday() + 1) % 7
    grid_start = first_of_month - timedelta(days=sunday_offset)
    grid_dates = [grid_start + timedelta(days=i) for i in range(42)]
    grid_end = grid_dates[-1]

    room_ids = [rt.id for rt in target_rooms]
    inv_rows = db.scalars(
        select(DailyInventory).where(
            DailyInventory.room_type_id.in_(room_ids),
            DailyInventory.stay_date >= grid_start,
            DailyInventory.stay_date <= grid_end,
        )
    )
    inv_map = {(row.room_type_id, row.stay_date): row.available_rooms for row in inv_rows}

    primary_plans: list[RatePlan] = []
    for rt in target_rooms:
        if rt.rate_plans:
            sorted_plans = sorted(
                rt.rate_plans, key=lambda p: (not p.is_bold, p.sort_order, p.id)
            )
            primary_plans.append(sorted_plans[0])

    rate_map: dict[tuple[int, date], int] = {}
    if primary_plans:
        primary_ids = [p.id for p in primary_plans]
        rate_rows = db.scalars(
            select(DailyRate).where(
                DailyRate.rate_plan_id.in_(primary_ids),
                DailyRate.stay_date >= grid_start,
                DailyRate.stay_date <= grid_end,
            )
        )
        rate_map = {(row.rate_plan_id, row.stay_date): row.rate for row in rate_rows}

    today = date.today()
    total_rooms = sum(rt.total_rooms for rt in target_rooms)
    day_outputs: list[CalendarDayOut] = []

    for d in grid_dates:
        avail_sum = sum(
            max(0, min(rt.total_rooms, inv_map.get((rt.id, d), rt.total_rooms)))
            for rt in target_rooms
        )
        occ = _calc_occupancy(avail_sum, total_rooms)

        if primary_plans:
            day_rate = min(rate_map.get((p.id, d), p.base_rate) for p in primary_plans)
        else:
            day_rate = 0

        if d == today:
            tone = "today"
        elif d > today:
            if occ >= 80:
                tone = "pink"
            elif occ >= 50:
                tone = "yellow"
            else:
                tone = "none"
        else:
            tone = "none"

        day_outputs.append(
            CalendarDayOut(
                date=d,
                rate=day_rate,
                rooms=avail_sum,
                occ=occ,
                tone=tone,
            )
        )

    return CalendarResponse(
        year=year,
        month=month,
        scope=scope,
        today=today,
        scopes=scopes,
        days=day_outputs,
    )


def _parse_mealplan_and_occupancy(label: str, room_name: str, code: str) -> tuple[str, str]:
    """Extract mealplan and occupancy tokens from a rate plan label or code."""
    suffix = label
    if suffix.upper().startswith(room_name.upper()):
        suffix = suffix[len(room_name):].strip()
    if "," in suffix:
        mealplan, occupancy = suffix.split(",", 1)
        return mealplan.strip() or code.upper(), occupancy.strip() or "-"
    parts = code.split("-")
    if len(parts) == 2:
        return parts[0].upper(), parts[1].upper()
    return suffix or code.upper(), "-"


@router.get("/calendar/date-details", response_model=DateDetailsResponse)
def get_calendar_date_details(
    stay_date: date = Query(...),
    _user: User = Depends(require_permission("update_rates")),
    db: Session = Depends(get_db),
) -> DateDetailsResponse:
    """Return Dynamic Rates and Inventory Reallocation details for a selected calendar date."""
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

    inv_rows = list(
        db.scalars(
            select(DailyInventory).where(
                DailyInventory.room_type_id.in_(room_ids),
                DailyInventory.stay_date == stay_date,
            )
        )
    )
    inv_map = {row.room_type_id: row.available_rooms for row in inv_rows}

    rate_rows: list[DailyRate] = []
    if plan_ids:
        rate_rows = list(
            db.scalars(
                select(DailyRate).where(
                    DailyRate.rate_plan_id.in_(plan_ids),
                    DailyRate.stay_date == stay_date,
                )
            )
        )
    rate_map = {row.rate_plan_id: row.rate for row in rate_rows}

    rate_outputs: list[DateDetailRateOut] = []
    inventory_outputs: list[DateDetailInventoryOut] = []

    for rt in room_types:
        avail = max(0, min(rt.total_rooms, inv_map.get(rt.id, rt.total_rooms)))
        inventory_outputs.append(
            DateDetailInventoryOut(room=rt.name, inventory=avail)
        )
        sorted_plans = sorted(rt.rate_plans, key=lambda p: (p.sort_order, p.id))
        for rp in sorted_plans:
            mealplan, occupancy = _parse_mealplan_and_occupancy(rp.label, rt.name, rp.code)
            rate_outputs.append(
                DateDetailRateOut(
                    room=rt.name,
                    mealplan=mealplan,
                    occupancy=occupancy,
                    rate=rate_map.get(rp.id, rp.base_rate),
                )
            )

    return DateDetailsResponse(
        stay_date=stay_date,
        dynamic_rates_on=len(rate_rows) == 0,
        inventory_reallocation_on=True,
        rates=rate_outputs,
        inventory=inventory_outputs,
    )
