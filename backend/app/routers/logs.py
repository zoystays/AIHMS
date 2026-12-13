"""API endpoints for Rate Publish History Logs backed by MySQL rate_publish_logs."""

import json
import math
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Property, RatePublishLog, RoomType, User
from app.schemas import RatePublishLogEntryOut, RatePublishLogsResponse
from app.security import require_permission

router = APIRouter(prefix="/api/logs", tags=["Logs"])


def _get_primary_property(db: Session) -> Property:
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No property configured in database.",
        )
    return prop


@router.get("/rate-publishes", response_model=RatePublishLogsResponse)
def list_rate_publish_logs(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    status_filter: Literal["all", "success", "failed"] = Query(default="all", alias="status"),
    keyword: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(require_permission("settings")),
    db: Session = Depends(get_db),
) -> RatePublishLogsResponse:
    """Return real rate publish logs from MySQL rate_publish_logs with filtering and pagination."""
    if from_date and to_date and to_date < from_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="To Date cannot be earlier than From Date.",
        )

    prop = _get_primary_property(db)

    # rate_publish_logs only records committed successful publishes; failed attempts roll back.
    if status_filter == "failed":
        return RatePublishLogsResponse(
            total=0,
            page=1,
            page_size=page_size,
            total_pages=1,
            logs=[],
        )

    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
        )
    )
    plan_lookup: dict[str, tuple[str, str]] = {}
    for rt in room_types:
        for rp in rt.rate_plans:
            plan_lookup[rp.code] = (rt.name, rp.label)

    stmt = (
        select(RatePublishLog)
        .where(RatePublishLog.property_id == prop.id)
        .order_by(RatePublishLog.published_at.desc(), RatePublishLog.id.desc())
    )
    if from_date is not None:
        stmt = stmt.where(func.date(RatePublishLog.published_at) >= from_date)
    if to_date is not None:
        stmt = stmt.where(func.date(RatePublishLog.published_at) <= to_date)

    log_rows = list(db.scalars(stmt))

    expanded: list[RatePublishLogEntryOut] = []
    for log_row in log_rows:
        raw_items = log_row.payload_json
        if isinstance(raw_items, str):
            try:
                raw_items = json.loads(raw_items)
            except ValueError:
                raw_items = []
        if not isinstance(raw_items, list):
            raw_items = []

        details_text = (
            f"Publish #{log_row.id} ({log_row.updated_count} "
            f"cell{'s' if log_row.updated_count != 1 else ''} updated)"
        )

        for idx, item in enumerate(raw_items):
            if not isinstance(item, dict):
                continue
            code = str(item.get("rate_plan_id", ""))
            stay_date = str(item.get("stay_date", ""))
            try:
                rate_val = int(item.get("rate", 0))
            except (TypeError, ValueError):
                rate_val = 0

            room_name, plan_label = plan_lookup.get(code, ("-", code.upper() or "-"))
            expanded.append(
                RatePublishLogEntryOut(
                    entry_key=f"{log_row.id}-{idx}",
                    log_id=log_row.id,
                    published_at=log_row.published_at,
                    property_name=prop.name,
                    room_type=room_name,
                    rate_plan_code=code,
                    rate_plan=plan_label,
                    stay_date=stay_date,
                    rate=rate_val,
                    updated_count=log_row.updated_count,
                    status="Success",
                    details=details_text,
                )
            )

    needle = keyword.strip().lower()
    if needle:
        expanded = [
            entry
            for entry in expanded
            if needle
            in " ".join(
                [
                    entry.property_name,
                    entry.room_type,
                    entry.rate_plan,
                    entry.rate_plan_code,
                    entry.stay_date,
                    str(entry.rate),
                    entry.status,
                    entry.details,
                ]
            ).lower()
        ]

    total = len(expanded)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    safe_page = min(page, total_pages)
    start_idx = (safe_page - 1) * page_size
    page_items = expanded[start_idx : start_idx + page_size]

    return RatePublishLogsResponse(
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        logs=page_items,
    )
