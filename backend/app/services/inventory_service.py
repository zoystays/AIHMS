"""Single-source-of-truth inventory calculation and RoomBlock service."""

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session, selectinload

from app.models import Booking, DailyInventory, Property, RoomBlock, RoomType, User

ALLOWED_BLOCK_REASONS = (
    "Maintenance",
    "Renovation",
    "Owner Use",
    "Temporary Closure",
    "Other",
)
NON_CONSUMING_STATES = {"cancelled", "void", "expired", "no_show", "noshow"}


def has_room_blocks_table(db: Session) -> bool:
    """Return True if room_blocks table exists in the connected database."""
    try:
        return bool(inspect(db.connection()).has_table("room_blocks"))
    except Exception:
        return False


def room_total_count(rt: RoomType) -> int:
    if rt.total_rooms is not None:
        return int(rt.total_rooms)
    if rt.total_inventory is not None:
        return int(rt.total_inventory)
    return 0


def is_booking_consuming_on_date(booking: Booking, stay_date: date, today: date | None = None) -> bool:
    """Return True if booking consumes room inventory on stay_date (checkout date excluded)."""
    if not (booking.checkin_date <= stay_date < booking.checkout_date):
        return False
    state_norm = (booking.state or "").strip().lower()
    if state_norm in NON_CONSUMING_STATES:
        return False
    if bool(booking.inventory_restored):
        return False
    # Checked-out bookings stop consuming inventory for today/subsequent dates.
    if state_norm == "checked_out":
        ref_today = today or date.today()
        if stay_date >= ref_today:
            return False
    # Pending/tentative bookings only consume inventory if inventory_deducted is True.
    if state_norm in ("tentative", "pending", "on_hold") and not bool(booking.inventory_deducted):
        return False
    if state_norm in ("new", "confirmed", "checked_in", "modify") or bool(booking.inventory_deducted):
        return True
    return False


def _resolve_booking_room_type_id(booking: Booking) -> int | None:
    """Resolve RoomType.id from booking.room_type_id or unambiguously via booking.rate_plan."""
    if booking.room_type_id is not None:
        return int(booking.room_type_id)
    rp = getattr(booking, "rate_plan", None)
    if rp is not None and rp.room_type_id is not None and int(rp.property_id) == int(booking.property_id):
        return int(rp.room_type_id)
    return None


def is_booking_engine_channel(booking: Booking) -> bool:
    return (booking.channel or "").strip().lower() == "booking engine"


def compute_room_inventory_metrics(
    db: Session,
    property_id: int,
    room_types: list[RoomType],
    dates: list[date],
    inv_map: dict[tuple[int, date], int],
) -> dict[str, Any]:
    """Compute real date-wise Sold, Booking, Blocked, and Available counts per room type."""
    if not room_types or not dates:
        return {
            "sold": {},
            "booking_rooms": {},
            "booking_counts": {},
            "booking_details": {},
            "blocked": {},
            "available": {},
        }

    start_date = min(dates)
    end_date = max(dates)
    room_ids = [rt.id for rt in room_types]
    today = date.today()

    bookings = list(
        db.scalars(
            select(Booking)
            .where(
                Booking.property_id == property_id,
                Booking.checkin_date <= end_date,
                Booking.checkout_date > start_date,
            )
            .options(selectinload(Booking.rate_plan))
        )
    )

    sold_map: dict[tuple[int, date], int] = {}
    booking_rooms_map: dict[tuple[int, date], int] = {}
    booking_counts_map: dict[tuple[int, date], int] = {}
    booking_details_map: dict[tuple[int, date], list[dict[str, Any]]] = {}
    room_id_set = set(room_ids)

    for b in bookings:
        resolved_rt_id = _resolve_booking_room_type_id(b)
        if resolved_rt_id is None or resolved_rt_id not in room_id_set:
            continue
        rooms_qty = max(1, int(b.num_rooms or 1))
        is_be = is_booking_engine_channel(b)
        for d in dates:
            if not is_booking_consuming_on_date(b, d, today=today):
                continue
            key = (resolved_rt_id, d)
            sold_map[key] = sold_map.get(key, 0) + rooms_qty
            if is_be:
                booking_rooms_map[key] = booking_rooms_map.get(key, 0) + rooms_qty
                booking_counts_map[key] = booking_counts_map.get(key, 0) + 1
                booking_details_map.setdefault(key, []).append(
                    {
                        "booking_id": b.booking_id,
                        "customer_name": b.customer_name,
                        "num_rooms": rooms_qty,
                        "state": b.state,
                        "checkin_date": b.checkin_date.isoformat(),
                        "checkout_date": b.checkout_date.isoformat(),
                    }
                )

    blocked_map: dict[tuple[int, date], int] = {}
    if has_room_blocks_table(db):
        blocks = list(
            db.scalars(
                select(RoomBlock).where(
                    RoomBlock.property_id == property_id,
                    RoomBlock.room_type_id.in_(room_ids),
                    RoomBlock.status == "active",
                    RoomBlock.start_date <= end_date,
                    RoomBlock.end_date >= start_date,
                )
            )
        )
        for blk in blocks:
            for d in dates:
                if blk.start_date <= d <= blk.end_date:
                    key = (blk.room_type_id, d)
                    blocked_map[key] = blocked_map.get(key, 0) + int(blk.quantity)

    avail_map: dict[tuple[int, date], int] = {}
    for rt in room_types:
        total = room_total_count(rt)
        for d in dates:
            key = (rt.id, d)
            sold = sold_map.get(key, 0)
            blocked = blocked_map.get(key, 0)
            formula_avail = max(0, total - sold - blocked)
            raw_inv = inv_map.get(key)
            if raw_inv is None:
                avail_map[key] = formula_avail
            else:
                avail_map[key] = max(0, min(formula_avail, int(raw_inv)))

    return {
        "sold": sold_map,
        "booking_rooms": booking_rooms_map,
        "booking_counts": booking_counts_map,
        "booking_details": booking_details_map,
        "blocked": blocked_map,
        "available": avail_map,
    }


def get_room_date_sold_and_blocked(
    db: Session, property_id: int, room_type_id: int, stay_date: date
) -> tuple[int, int]:
    """Compute real Sold and Blocked counts for one room type on one date."""
    metrics = compute_room_inventory_metrics(
        db,
        property_id,
        [db.get(RoomType, room_type_id)] if db.get(RoomType, room_type_id) else [],
        [stay_date],
        {},
    )
    key = (room_type_id, stay_date)
    return metrics["sold"].get(key, 0), metrics["blocked"].get(key, 0)


def create_room_block(
    db: Session,
    *,
    prop: Property,
    room: RoomType,
    user: User,
    quantity: int,
    start_date: date,
    end_date: date,
    reason: str,
    notes: str = "",
    physical_room_id: int | None = None,
    request: Request | None = None,
) -> RoomBlock:
    """Create an active RoomBlock for [start_date..end_date] and deduct DailyInventory."""
    if not has_room_blocks_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Room blocking table is not available in the current database.",
        )
    if physical_room_id is not None:
        overlap = db.scalar(
            select(RoomBlock).where(
                RoomBlock.property_id == prop.id,
                RoomBlock.physical_room_id == physical_room_id,
                RoomBlock.status == "active",
                RoomBlock.start_date < end_date,
                RoomBlock.end_date > start_date,
            )
        )
        if overlap is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This physical room already has an active block overlapping the selected dates.",
            )

    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date must be on or after start_date.",
        )
    if (end_date - start_date).days > 90:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Block date range cannot exceed 90 days.",
        )
    if quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Block quantity must be at least 1.",
        )
    reason_clean = reason.strip() if reason else "Maintenance"
    if not reason_clean:
        reason_clean = "Maintenance"

    # Lock room type row to serialize concurrent block/booking requests
    db.scalars(select(RoomType).where(RoomType.id == room.id).with_for_update()).first()
    dates = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]
    inv_rows = list(
        db.scalars(
            select(DailyInventory)
            .where(
                DailyInventory.room_type_id == room.id,
                DailyInventory.stay_date.in_(dates),
            )
            .with_for_update()
        )
    )
    inv_by_date = {row.stay_date: row for row in inv_rows}
    inv_map = {(room.id, row.stay_date): row.available_rooms for row in inv_rows}

    metrics = compute_room_inventory_metrics(db, prop.id, [room], dates, inv_map)
    total = room_total_count(room)

    for d in dates:
        avail = metrics["available"].get((room.id, d), 0)
        if quantity > avail:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot block {quantity} room(s) for {room.name} on {d.isoformat()}: "
                    f"only {avail} eligible room(s) available."
                ),
            )

    for d in dates:
        row = inv_by_date.get(d)
        cur_avail = metrics["available"].get((room.id, d), 0)
        if row is None:
            row = DailyInventory(
                room_type_id=room.id,
                stay_date=d,
                available_rooms=max(0, min(total, cur_avail - quantity)),
            )
            db.add(row)
        else:
            row.available_rooms = max(0, min(total, cur_avail - quantity))

    blk = RoomBlock(
        property_id=prop.id,
        room_type_id=room.id,
        physical_room_id=physical_room_id,
        quantity=quantity,
        start_date=start_date,
        end_date=end_date,
        reason=reason_clean,
        notes=(notes or "").strip()[:255],
        status="active",
        created_by_user_id=user.id,
    )
    db.add(blk)
    db.flush()

    from app.services.sub_users import record_sub_user_audit

    if inspect(db.connection()).has_table("sub_user_audit_logs"):
        record_sub_user_audit(
            db,
            system_scope="hotel",
            property_id=prop.id,
            actor_type="user",
            actor_id=user.id,
            actor_identifier=user.email,
            action="room_block.create",
            target_type="room_block",
            target_id=blk.id,
            details={
                "room_type_id": room.id,
                "quantity": quantity,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "reason": reason_clean,
            },
            request=request,
        )

    db.commit()
    db.refresh(blk)
    from app.services.php_inventory_sync import sync_property_inventory_to_php

    sync_property_inventory_to_php(
        db,
        property_id=prop.id,
        room_types=[room],
        target_dates=dates,
    )
    return blk


def release_room_block(
    db: Session,
    *,
    prop: Property,
    block_id: int,
    user: User,
    request: Request | None = None,
) -> RoomBlock:
    """Release an active RoomBlock and restore eligible DailyInventory."""
    if not has_room_blocks_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Room blocking table is not available in the current database.",
        )

    blk = db.scalar(
        select(RoomBlock)
        .where(RoomBlock.id == block_id, RoomBlock.property_id == prop.id)
        .with_for_update()
    )
    if blk is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room block not found.")
    if blk.status != "active":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Room block is already released.",
        )

    room = db.scalar(select(RoomType).where(RoomType.id == blk.room_type_id).with_for_update())
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found.")

    dates = [blk.start_date + timedelta(days=i) for i in range((blk.end_date - blk.start_date).days + 1)]
    inv_rows = list(
        db.scalars(
            select(DailyInventory)
            .where(
                DailyInventory.room_type_id == room.id,
                DailyInventory.stay_date.in_(dates),
            )
            .with_for_update()
        )
    )
    inv_by_date = {row.stay_date: row for row in inv_rows}

    blk.status = "released"
    blk.released_by_user_id = user.id
    blk.released_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.flush()

    metrics = compute_room_inventory_metrics(db, prop.id, [room], dates, {})
    total = room_total_count(room)
    for d in dates:
        max_eligible = max(
            0,
            total - metrics["sold"].get((room.id, d), 0) - metrics["blocked"].get((room.id, d), 0),
        )
        row = inv_by_date.get(d)
        if row is not None:
            row.available_rooms = min(max_eligible, max(0, int(row.available_rooms)) + int(blk.quantity))

    from app.services.sub_users import record_sub_user_audit

    if inspect(db.connection()).has_table("sub_user_audit_logs"):
        record_sub_user_audit(
            db,
            system_scope="hotel",
            property_id=prop.id,
            actor_type="user",
            actor_id=user.id,
            actor_identifier=user.email,
            action="room_block.release",
            target_type="room_block",
            target_id=blk.id,
            details={"room_type_id": room.id, "quantity": blk.quantity},
            request=request,
        )

    db.commit()
    db.refresh(blk)
    from app.services.php_inventory_sync import sync_property_inventory_to_php

    sync_property_inventory_to_php(
        db,
        property_id=prop.id,
        room_types=[room],
        target_dates=dates,
    )
    return blk


def sync_manual_inventory_blocks(
    db: Session,
    *,
    prop: Property,
    room: RoomType,
    stay_date: date,
    target_available: int,
    user: User,
    total: int,
    sold: int,
) -> None:
    """Adjust RoomBlock rows for (room, stay_date) so Blocked = max(0, total - sold - target_available)."""
    if not has_room_blocks_table(db):
        return

    desired_blocked = max(0, total - sold - target_available)
    active_blocks = list(
        db.scalars(
            select(RoomBlock)
            .where(
                RoomBlock.property_id == prop.id,
                RoomBlock.room_type_id == room.id,
                RoomBlock.status == "active",
                RoomBlock.start_date <= stay_date,
                RoomBlock.end_date >= stay_date,
            )
            .with_for_update()
        )
    )
    current_blocked = sum(int(b.quantity) for b in active_blocks)
    if desired_blocked == current_blocked:
        return

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    if desired_blocked > current_blocked:
        delta = desired_blocked - current_blocked
        manual_single = next(
            (
                b
                for b in active_blocks
                if b.start_date == stay_date
                and b.end_date == stay_date
                and b.reason == "Manual Adjustment"
            ),
            None,
        )
        if manual_single is not None:
            manual_single.quantity = int(manual_single.quantity) + delta
        else:
            db.add(
                RoomBlock(
                    property_id=prop.id,
                    room_type_id=room.id,
                    quantity=delta,
                    start_date=stay_date,
                    end_date=stay_date,
                    reason="Manual Adjustment",
                    notes="Adjusted via Manage Rates & Inventory",
                    status="active",
                    created_by_user_id=user.id,
                )
            )
        return

    to_release = current_blocked - desired_blocked
    # Prioritize releasing single-day manual adjustments, then other single-day blocks, then multi-day blocks.
    ordered_blocks = sorted(
        active_blocks,
        key=lambda b: (
            0 if (b.start_date == stay_date and b.end_date == stay_date and b.reason == "Manual Adjustment")
            else 1 if (b.start_date == stay_date and b.end_date == stay_date)
            else 2,
            b.id,
        ),
    )

    for blk in ordered_blocks:
        if to_release <= 0:
            break
        qty = int(blk.quantity)
        if qty <= 0:
            continue
        release_here = min(qty, to_release)
        to_release -= release_here

        if blk.start_date == stay_date and blk.end_date == stay_date:
            if release_here >= qty:
                blk.status = "released"
                blk.released_by_user_id = user.id
                blk.released_at = now_utc
            else:
                blk.quantity = qty - release_here
            continue

        # Split multi-day block around stay_date so other dates keep their original blocked count.
        orig_start = blk.start_date
        orig_end = blk.end_date
        orig_reason = blk.reason
        orig_notes = blk.notes
        orig_creator = blk.created_by_user_id

        if orig_start < stay_date:
            blk.end_date = stay_date - timedelta(days=1)
        elif orig_end > stay_date:
            blk.start_date = stay_date + timedelta(days=1)

        if orig_start < stay_date and orig_end > stay_date:
            db.add(
                RoomBlock(
                    property_id=prop.id,
                    room_type_id=room.id,
                    quantity=qty,
                    start_date=stay_date + timedelta(days=1),
                    end_date=orig_end,
                    reason=orig_reason,
                    notes=orig_notes,
                    status="active",
                    created_by_user_id=orig_creator,
                )
            )

        remaining_on_day = qty - release_here
        if remaining_on_day > 0:
            db.add(
                RoomBlock(
                    property_id=prop.id,
                    room_type_id=room.id,
                    quantity=remaining_on_day,
                    start_date=stay_date,
                    end_date=stay_date,
                    reason=orig_reason,
                    notes=orig_notes,
                    status="active",
                    created_by_user_id=orig_creator,
                )
            )


def unblock_room_quantity(
    db: Session,
    *,
    prop: Property,
    room: RoomType,
    user: User,
    quantity: int,
    start_date: date,
    end_date: date | None = None,
    request: Request | None = None,
) -> list[dict[str, Any]]:
    """Transactionally unblock a requested quantity of rooms across [start_date..end_date].

    Rejects the entire request without modifying the database if any date has fewer
    blocked rooms than requested.
    """
    if not has_room_blocks_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Room blocking table is not available in the current database.",
        )

    resolved_end = end_date if end_date is not None else start_date
    if start_date > resolved_end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date must be on or after start_date.",
        )
    if (resolved_end - start_date).days > 90:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unblock date range cannot exceed 90 days.",
        )
    if quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unblock quantity must be at least 1.",
        )

    # Lock room type row to serialize concurrent block/unblock/booking operations
    db.scalars(select(RoomType).where(RoomType.id == room.id).with_for_update()).first()
    dates = [start_date + timedelta(days=i) for i in range((resolved_end - start_date).days + 1)]
    inv_rows = list(
        db.scalars(
            select(DailyInventory)
            .where(
                DailyInventory.room_type_id == room.id,
                DailyInventory.stay_date.in_(dates),
            )
            .with_for_update()
        )
    )
    inv_by_date = {row.stay_date: row for row in inv_rows}

    active_blocks = list(
        db.scalars(
            select(RoomBlock)
            .where(
                RoomBlock.property_id == prop.id,
                RoomBlock.room_type_id == room.id,
                RoomBlock.status == "active",
                RoomBlock.start_date <= resolved_end,
                RoomBlock.end_date >= start_date,
            )
            .with_for_update()
        )
    )

    blocked_by_date: dict[date, int] = {d: 0 for d in dates}
    for blk in active_blocks:
        for d in dates:
            if blk.start_date <= d <= blk.end_date:
                blocked_by_date[d] += int(blk.quantity)

    for d in dates:
        cur_blocked = blocked_by_date[d]
        if quantity > cur_blocked:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Cannot unblock {quantity} room(s) for {room.name} on {d.isoformat()}: "
                    f"only {cur_blocked} room(s) currently blocked."
                ),
            )

    total = room_total_count(room)
    try:
        before_metrics = compute_room_inventory_metrics(db, prop.id, [room], dates, {})
        for d in dates:
            sold_cnt = before_metrics["sold"].get((room.id, d), 0)
            new_blocked = max(0, blocked_by_date[d] - quantity)
            target_avail = max(0, total - sold_cnt - new_blocked)
            sync_manual_inventory_blocks(
                db,
                prop=prop,
                room=room,
                stay_date=d,
                target_available=target_avail,
                user=user,
                total=total,
                sold=sold_cnt,
            )
        db.flush()

        after_metrics = compute_room_inventory_metrics(db, prop.id, [room], dates, {})
        results: list[dict[str, Any]] = []
        for d in dates:
            sold_cnt = after_metrics["sold"].get((room.id, d), 0)
            blocked_cnt = after_metrics["blocked"].get((room.id, d), 0)
            avail_cnt = max(0, total - sold_cnt - blocked_cnt)
            row = inv_by_date.get(d)
            if row is None:
                db.add(DailyInventory(room_type_id=room.id, stay_date=d, available_rooms=avail_cnt))
            else:
                row.available_rooms = avail_cnt
            results.append(
                {
                    "stay_date": d,
                    "total_rooms": total,
                    "sold_rooms": sold_cnt,
                    "blocked_rooms": blocked_cnt,
                    "available_rooms": avail_cnt,
                }
            )

        from app.services.sub_users import record_sub_user_audit

        if inspect(db.connection()).has_table("sub_user_audit_logs"):
            record_sub_user_audit(
                db,
                system_scope="hotel",
                property_id=prop.id,
                actor_type="user",
                actor_id=user.id,
                actor_identifier=user.email,
                action="room_block.unblock",
                target_type="room_block",
                target_id=room.id,
                details={
                    "room_type_id": room.id,
                    "quantity": quantity,
                    "start_date": start_date.isoformat(),
                    "end_date": resolved_end.isoformat(),
                },
                request=request,
            )

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    from app.services.php_inventory_sync import sync_property_inventory_to_php

    sync_property_inventory_to_php(
        db,
        property_id=prop.id,
        room_types=[room],
        target_dates=dates,
    )
    return results
