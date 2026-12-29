"""Hotel subscription lifecycle, date calculation, and enforcement service."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import HotelSubscription, HotelSubscriptionAuditLog

try:
    BUSINESS_TZ = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    BUSINESS_TZ = timezone(timedelta(hours=5, minutes=30))
HOTEL_ROLES = {"HOTEL_OWNER", "HOTEL_ADMIN_USER", "HOTEL_USER"}


def get_business_today() -> date:
    """Return current calendar date in Asia/Kolkata."""
    return datetime.now(BUSINESS_TZ).date()


def add_calendar_months(base_date: date, months: int = 1) -> date:
    """Add calendar months safely, clamping month-end dates (e.g. Jan 31 + 1m -> Feb 28/29)."""
    total_months = (base_date.month - 1) + months
    target_year = base_date.year + total_months // 12
    target_month = (total_months % 12) + 1
    last_day = calendar.monthrange(target_year, target_month)[1]
    return date(target_year, target_month, min(base_date.day, last_day))


def has_subscription_tables(db: Session) -> bool:
    """Return True when hotel_subscriptions table exists in the connected database."""
    try:
        return bool(inspect(db.connection()).has_table("hotel_subscriptions"))
    except Exception:
        return False


def evaluate_subscription_summary(sub: HotelSubscription | None, today: date | None = None) -> dict:
    """Compute effective subscription status dict from a HotelSubscription row."""
    if sub is None:
        return {
            "status": "inactive",
            "start_date": None,
            "expiry_date": None,
            "is_active": False,
            "days_remaining": 0,
        }
    today = today or get_business_today()
    raw_status = (sub.status or "inactive").lower()
    if raw_status == "active" and today > sub.expiry_date:
        effective_status = "expired"
    else:
        effective_status = raw_status
    is_active = effective_status == "active" and today <= sub.expiry_date
    days_remaining = max(0, (sub.expiry_date - today).days) if is_active else 0
    return {
        "status": effective_status,
        "start_date": sub.start_date.isoformat() if sub.start_date else None,
        "expiry_date": sub.expiry_date.isoformat() if sub.expiry_date else None,
        "is_active": is_active,
        "days_remaining": days_remaining,
    }


def ensure_initial_hotel_subscription(
    db: Session,
    property_id: int,
    actor_user_id: int | None = None,
    actor_identifier: str | None = None,
) -> HotelSubscription | None:
    """Idempotently create a 1-month subscription on a hotel's first successful login."""
    if not has_subscription_tables(db):
        return None
    existing = db.scalar(select(HotelSubscription).where(HotelSubscription.property_id == property_id))
    if existing is not None:
        return existing

    today = get_business_today()
    expiry = add_calendar_months(today, 1)
    sub = HotelSubscription(
        property_id=property_id,
        start_date=today,
        expiry_date=expiry,
        status="active",
        created_by_user_id=actor_user_id,
        updated_by_user_id=actor_user_id,
    )
    try:
        with db.begin_nested():
            db.add(sub)
            db.flush()
            db.add(
                HotelSubscriptionAuditLog(
                    subscription_id=sub.id,
                    property_id=property_id,
                    action="auto_created",
                    previous_expiry_date=None,
                    new_expiry_date=expiry,
                    previous_status=None,
                    new_status="active",
                    reason="Initial 1-month subscription on first hotel login",
                    changed_by_user_id=actor_user_id,
                    changed_by_identifier=actor_identifier,
                )
            )
            db.flush()
        db.commit()
        db.refresh(sub)
        return sub
    except IntegrityError:
        return db.scalar(select(HotelSubscription).where(HotelSubscription.property_id == property_id))


def get_hotel_subscription_summary(db: Session, property_id: int | None) -> dict:
    """Fetch and evaluate subscription summary for a property."""
    if not property_id or not has_subscription_tables(db):
        return evaluate_subscription_summary(None)
    sub = db.scalar(select(HotelSubscription).where(HotelSubscription.property_id == property_id))
    return evaluate_subscription_summary(sub)


def ensure_active_hotel_subscription(db: Session, user, property_id: int) -> None:
    """Block protected hotel APIs with HTTP 403 when a hotel role's subscription is not active."""
    role = (getattr(user, "role", None) or "").upper()
    if role not in HOTEL_ROLES:
        return
    if not has_subscription_tables(db):
        return
    summary = get_hotel_subscription_summary(db, property_id)
    if not summary["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="SUBSCRIPTION_INACTIVE",
        )


def activate_or_extend_subscription(
    db: Session,
    *,
    property_id: int,
    months: int,
    action: str,
    reason: str,
    actor_user_id: int | None,
    actor_identifier: str | None,
) -> HotelSubscription:
    """Activate or extend a hotel subscription, preserving start_date and writing an audit log."""
    today = get_business_today()
    sub = db.scalar(select(HotelSubscription).where(HotelSubscription.property_id == property_id))
    if sub is None:
        new_expiry = add_calendar_months(today, months)
        sub = HotelSubscription(
            property_id=property_id,
            start_date=today,
            expiry_date=new_expiry,
            status="active",
            created_by_user_id=actor_user_id,
            updated_by_user_id=actor_user_id,
        )
        db.add(sub)
        db.flush()
        db.add(
            HotelSubscriptionAuditLog(
                subscription_id=sub.id,
                property_id=property_id,
                action=action,
                previous_expiry_date=None,
                new_expiry_date=new_expiry,
                previous_status=None,
                new_status="active",
                reason=reason or f"{action.title()} (+{months}m)",
                changed_by_user_id=actor_user_id,
                changed_by_identifier=actor_identifier,
            )
        )
        db.commit()
        db.refresh(sub)
        return sub

    prev_expiry = sub.expiry_date
    prev_status = sub.status
    base_date = prev_expiry if prev_expiry >= today else today
    new_expiry = add_calendar_months(base_date, months)
    sub.expiry_date = new_expiry
    sub.status = "active"
    sub.updated_by_user_id = actor_user_id
    db.flush()
    db.add(
        HotelSubscriptionAuditLog(
            subscription_id=sub.id,
            property_id=property_id,
            action=action,
            previous_expiry_date=prev_expiry,
            new_expiry_date=new_expiry,
            previous_status=prev_status,
            new_status="active",
            reason=reason or f"{action.title()} (+{months}m)",
            changed_by_user_id=actor_user_id,
            changed_by_identifier=actor_identifier,
        )
    )
    db.commit()
    db.refresh(sub)
    return sub
