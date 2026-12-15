"""Isolated authentication, RBAC permission resolution, and audit helpers for Dual Sub-Users."""

from datetime import datetime, timedelta, timezone
import re
import secrets
from typing import Any, Callable

from fastapi import Depends, HTTPException, Query, Request, Response, status
import jwt
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.models import (
    AuthSession,
    HotelAuthSession,
    HotelPermission,
    HotelRole,
    HotelRolePermission,
    HotelSubUser,
    HotelUserPermission,
    PlatformAuthSession,
    PlatformPermission,
    PlatformRole,
    PlatformRolePermission,
    PlatformSubUser,
    PlatformUserPermission,
    Property,
    SubUserAuditLog,
    User,
)
from app.security import (
    cookie_security_params,
    get_current_session,
    resolve_hotel_context,
)

PLATFORM_SESSION_COOKIE_NAME = "aihms_platform_session"
HOTEL_STAFF_SESSION_COOKIE_NAME = "aihms_hotel_staff_session"

PLATFORM_PERMISSION_CATALOG: list[tuple[str, str, str, str, str]] = [
    ("dashboard.view", "dashboard", "view", "View Platform Dashboard", "Access platform KPI overview"),
    ("hotels.view", "hotels", "view", "View Hotels", "View hotel list and details"),
    ("hotels.create", "hotels", "create", "Create Hotels", "Create new hotel records"),
    ("hotels.edit", "hotels", "edit", "Edit Hotels", "Update hotel metadata and rooms"),
    ("hotels.status", "hotels", "status", "Toggle Hotel Status", "Activate or deactivate hotels"),
    ("rooms.view", "rooms", "view", "View Rooms & Rate Plans", "View room types across hotels"),
    ("reservations.view", "reservations", "view", "View Reservations", "View multi-property reservations"),
    ("reservations.edit", "reservations", "edit", "Update Reservations", "Update reservation statuses"),
    ("logs.view", "logs", "view", "View Rate Publish Logs", "View channel manager publish logs"),
    ("settings.view", "settings", "view", "View Settings", "View property configuration"),
    ("settings.edit", "settings", "edit", "Edit Settings", "Modify property configuration"),
]

HOTEL_PERMISSION_CATALOG: list[tuple[str, str, str, str, str]] = [
    ("dashboard.view", "dashboard", "view", "View Staff Dashboard", "View property summary & metrics"),
    ("property.view", "property", "view", "View Property Info", "View assigned property details"),
    ("rooms.view", "rooms", "view", "View Rooms & Inventory", "View room categories and daily inventory"),
    ("rooms.edit", "rooms", "edit", "Update Rooms & Inventory", "Update room availability and inventory restrictions"),
    ("rates.view", "rates", "view", "View Rates & Calendar", "View rate plans, grid, and calendar"),
    ("rates.edit", "rates", "edit", "Edit Rates & Restrictions", "Bulk update rates and restrictions"),
    ("rates.publish", "rates", "publish", "Publish Rates", "Publish daily rates to channel manager"),
    ("reservations.view", "reservations", "view", "View Reservations", "View property reservations"),
    ("reservations.create", "reservations", "create", "Create Reservations", "Create new property reservations"),
    ("reservations.edit", "reservations", "edit", "Update Reservations", "Update booking status or mark no-show"),
    ("reservations.cancel", "reservations", "cancel", "Cancel Reservations", "Cancel existing reservations"),
    ("reservations.export", "reservations", "export", "Export Reservations", "Export property bookings CSV"),
    ("guests.view", "guests", "view", "View Guests", "View property guest directory"),
    ("reports.view", "reports", "view", "View Reports", "View property occupancy & revenue reports"),
    ("logs.view", "logs", "view", "View Rate Logs", "View property rate publish logs"),
]


def slugify_role_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return slug[:72] or "custom-role"


def ensure_platform_permissions_seeded(db: Session) -> dict[str, PlatformPermission]:
    existing = {p.code: p for p in db.scalars(select(PlatformPermission))}
    missing = [row for row in PLATFORM_PERMISSION_CATALOG if row[0] not in existing]
    if not missing:
        return existing
    for code, module, action, label, desc in missing:
        try:
            with db.begin_nested():
                perm = PlatformPermission(
                    code=code, module=module, action=action, label=label, description=desc
                )
                db.add(perm)
                db.flush()
                existing[code] = perm
        except IntegrityError:
            # Concurrent request already seeded this permission code
            pass
    return {p.code: p for p in db.scalars(select(PlatformPermission))}


def ensure_hotel_permissions_seeded(db: Session) -> dict[str, HotelPermission]:
    existing = {p.code: p for p in db.scalars(select(HotelPermission))}
    missing = [row for row in HOTEL_PERMISSION_CATALOG if row[0] not in existing]
    if not missing:
        return existing
    for code, module, action, label, desc in missing:
        try:
            with db.begin_nested():
                perm = HotelPermission(
                    code=code, module=module, action=action, label=label, description=desc
                )
                db.add(perm)
                db.flush()
                existing[code] = perm
        except IntegrityError:
            pass
    return {p.code: p for p in db.scalars(select(HotelPermission))}


def record_sub_user_audit(
    db: Session,
    *,
    system_scope: str,
    actor_type: str,
    actor_id: int,
    actor_identifier: str,
    action: str,
    target_type: str = "",
    target_id: int | None = None,
    property_id: int | None = None,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    ip = ""
    if request and request.client:
        ip = request.client.host or ""
    db.add(
        SubUserAuditLog(
            system_scope=system_scope,
            property_id=property_id,
            actor_type=actor_type,
            actor_id=actor_id,
            actor_identifier=actor_identifier,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details_json=details or {},
            ip_address=ip,
        )
    )


def compute_platform_effective_permissions(db: Session, sub_user_id: int, role_id: int) -> list[str]:
    role_codes = set(
        db.scalars(
            select(PlatformPermission.code)
            .join(PlatformRolePermission, PlatformRolePermission.permission_id == PlatformPermission.id)
            .where(PlatformRolePermission.role_id == role_id)
        )
    )
    overrides = db.execute(
        select(PlatformPermission.code, PlatformUserPermission.effect)
        .join(PlatformUserPermission, PlatformUserPermission.permission_id == PlatformPermission.id)
        .where(PlatformUserPermission.sub_user_id == sub_user_id)
    ).all()
    for code, effect in overrides:
        if effect == "grant":
            role_codes.add(code)
        elif effect == "revoke":
            role_codes.discard(code)
    return sorted(role_codes)


def compute_hotel_effective_permissions(db: Session, sub_user_id: int, role_id: int) -> list[str]:
    role_codes = set(
        db.scalars(
            select(HotelPermission.code)
            .join(HotelRolePermission, HotelRolePermission.permission_id == HotelPermission.id)
            .where(HotelRolePermission.role_id == role_id)
        )
    )
    overrides = db.execute(
        select(HotelPermission.code, HotelUserPermission.effect)
        .join(HotelUserPermission, HotelUserPermission.permission_id == HotelPermission.id)
        .where(HotelUserPermission.sub_user_id == sub_user_id)
    ).all()
    for code, effect in overrides:
        if effect == "grant":
            role_codes.add(code)
        elif effect == "revoke":
            role_codes.discard(code)
    return sorted(role_codes)


def _extract_scoped_token(request: Request, cookie_name: str) -> str | None:
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    return None


def set_scoped_session_cookie(
    response: Response, request: Request, cookie_name: str, token: str, max_age: int | None
) -> None:
    secure, samesite = cookie_security_params(request)
    response.set_cookie(
        key=cookie_name,
        value=token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=max_age,
        path="/",
    )


def clear_scoped_session_cookie(response: Response, request: Request, cookie_name: str) -> None:
    secure, samesite = cookie_security_params(request)
    response.delete_cookie(
        key=cookie_name,
        path="/",
        secure=secure,
        httponly=True,
        samesite=samesite,
    )


def create_platform_session(
    db: Session, sub_user: PlatformSubUser, remember_me: bool = False
) -> tuple[str, int | None]:
    jti = secrets.token_hex(24)
    now_utc = datetime.now(timezone.utc)
    if remember_me:
        delta = timedelta(days=settings.remember_me_expire_days)
        max_age: int | None = int(delta.total_seconds())
    else:
        delta = timedelta(minutes=settings.access_token_expire_minutes)
        max_age = None
    exp_utc = now_utc + delta
    payload = {
        "sub": str(sub_user.id),
        "jti": jti,
        "token_type": "platform_sub_user",
        "role_id": sub_user.role_id,
        "iat": int(now_utc.timestamp()),
        "exp": int(exp_utc.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    db.add(
        PlatformAuthSession(
            jti=jti,
            sub_user_id=sub_user.id,
            expires_at=exp_utc.replace(tzinfo=None),
        )
    )
    sub_user.last_login_at = now_utc.replace(tzinfo=None)
    db.commit()
    return token, max_age


def create_hotel_staff_session(
    db: Session, sub_user: HotelSubUser, remember_me: bool = False
) -> tuple[str, int | None]:
    jti = secrets.token_hex(24)
    now_utc = datetime.now(timezone.utc)
    if remember_me:
        delta = timedelta(days=settings.remember_me_expire_days)
        max_age: int | None = int(delta.total_seconds())
    else:
        delta = timedelta(minutes=settings.access_token_expire_minutes)
        max_age = None
    exp_utc = now_utc + delta
    payload = {
        "sub": str(sub_user.id),
        "jti": jti,
        "token_type": "hotel_sub_user",
        "property_id": sub_user.property_id,
        "role_id": sub_user.role_id,
        "iat": int(now_utc.timestamp()),
        "exp": int(exp_utc.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    db.add(
        HotelAuthSession(
            jti=jti,
            sub_user_id=sub_user.id,
            property_id=sub_user.property_id,
            expires_at=exp_utc.replace(tzinfo=None),
        )
    )
    sub_user.last_login_at = now_utc.replace(tzinfo=None)
    db.commit()
    return token, max_age


def decode_and_validate_platform_session(
    token: str, db: Session
) -> tuple[PlatformSubUser, PlatformRole, PlatformAuthSession, list[str]]:
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Platform authentication required or session expired.",
        ) from exc

    if payload.get("token_type") != "platform_sub_user":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type for Platform Sub-User portal.",
        )

    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    row = db.execute(
        select(PlatformAuthSession, PlatformSubUser, PlatformRole)
        .join(PlatformSubUser, PlatformSubUser.id == PlatformAuthSession.sub_user_id)
        .join(PlatformRole, PlatformRole.id == PlatformSubUser.role_id)
        .where(PlatformAuthSession.jti == jti)
    ).first()
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Platform session has expired or been logged out.",
        )
    session_row, sub_user, role = row
    if session_row.revoked_at is not None or session_row.expires_at <= now_naive:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Platform session has expired or been logged out.",
        )
    if str(sub_user.id) != str(sub):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )
    if sub_user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {sub_user.account_status}.",
        )
    if not role.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assigned role is inactive.",
        )
    perms = compute_platform_effective_permissions(db, sub_user.id, role.id)
    return sub_user, role, session_row, perms


def decode_and_validate_hotel_staff_session(
    token: str, db: Session
) -> tuple[HotelSubUser, HotelRole, Property, HotelAuthSession, list[str]]:
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel Staff authentication required or session expired.",
        ) from exc

    if payload.get("token_type") != "hotel_sub_user":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type for Hotel Sub-User portal.",
        )

    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    row = db.execute(
        select(HotelAuthSession, HotelSubUser, HotelRole, Property)
        .join(HotelSubUser, HotelSubUser.id == HotelAuthSession.sub_user_id)
        .join(HotelRole, HotelRole.id == HotelSubUser.role_id)
        .join(Property, Property.id == HotelSubUser.property_id)
        .where(HotelAuthSession.jti == jti)
    ).first()
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel Staff session has expired or been logged out.",
        )
    session_row, sub_user, role, prop = row
    if session_row.revoked_at is not None or session_row.expires_at <= now_naive:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel Staff session has expired or been logged out.",
        )
    if str(sub_user.id) != str(sub) or session_row.property_id != sub_user.property_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )
    if payload.get("property_id") != sub_user.property_id or role.property_id != sub_user.property_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Property scope mismatch.",
        )
    if sub_user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {sub_user.account_status}.",
        )
    if not role.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assigned role is inactive.",
        )
    perms = compute_hotel_effective_permissions(db, sub_user.id, role.id)
    return sub_user, role, prop, session_row, perms


def get_current_platform_context(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[PlatformSubUser, PlatformRole, PlatformAuthSession, list[str]]:
    token = _extract_scoped_token(request, PLATFORM_SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Platform Sub-User authentication required.",
        )
    return decode_and_validate_platform_session(token, db)


def get_current_hotel_staff_context(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[HotelSubUser, HotelRole, Property, HotelAuthSession, list[str]]:
    token = _extract_scoped_token(request, HOTEL_STAFF_SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel Sub-User authentication required.",
        )
    return decode_and_validate_hotel_staff_session(token, db)


def require_platform_permission(permission: str) -> Callable:
    def _dep(
        ctx: tuple[PlatformSubUser, PlatformRole, PlatformAuthSession, list[str]] = Depends(
            get_current_platform_context
        ),
    ) -> tuple[PlatformSubUser, PlatformRole, list[str]]:
        sub_user, role, _sess, perms = ctx
        if permission not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required platform permission: {permission}",
            )
        return sub_user, role, perms

    return _dep


def require_hotel_staff_permission(permission: str) -> Callable:
    def _dep(
        ctx: tuple[HotelSubUser, HotelRole, Property, HotelAuthSession, list[str]] = Depends(
            get_current_hotel_staff_context
        ),
    ) -> tuple[HotelSubUser, HotelRole, Property, list[str]]:
        sub_user, role, prop, _sess, perms = ctx
        if permission not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required hotel permission: {permission}",
            )
        return sub_user, role, prop, perms

    return _dep


def get_strict_hotel_owner_property(
    property_id: int | None = Query(default=None),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> tuple[User, Property]:
    """Allow ONLY the respective Hotel Owner (never Super Admin Hotel Access Mode or staff)."""
    user, session_row = session_ctx
    if user.role != "hotel_owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Hotel Owner can manage hotel staff and roles.",
        )
    prop = resolve_hotel_context(db, user, session_row, property_id, active_property_id=None)
    return user, prop
