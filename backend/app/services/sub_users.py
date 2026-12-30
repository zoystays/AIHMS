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
from app.database import get_db, get_schema_capabilities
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
    UserPermissionOverride,
)
from app.security import (
    ROLE_DEFAULT_PERMISSIONS,
    cookie_security_params,
    get_hotel_owner_session,
    normalize_role,
    resolve_hotel_context,
)

PLATFORM_SESSION_COOKIE_NAME = "aihms_platform_session"
PLATFORM_REFRESH_COOKIE_NAME = "aihms_platform_refresh"
HOTEL_STAFF_SESSION_COOKIE_NAME = "aihms_hotel_staff_session"
HOTEL_STAFF_REFRESH_COOKIE_NAME = "aihms_hotel_staff_refresh"

PLATFORM_PERMISSION_CATALOG: list[tuple[str, str, str, str, str]] = [
    ("dashboard.view", "dashboard", "view", "View Platform Dashboard", "Access platform KPI overview"),
    ("hotels.view", "hotels", "view", "View Hotels", "View hotel list and details"),
    ("hotels.create", "hotels", "create", "Create Hotels", "Create new hotel records"),
    ("hotels.edit", "hotels", "edit", "Edit Hotels", "Update hotel metadata and rooms"),
    ("hotels.status", "hotels", "status", "Toggle Hotel Status", "Activate or deactivate hotels"),
    ("hotels.approve", "hotels", "approve", "Approve Hotels", "Approve or reject onboarded hotels"),
    ("hotels.access", "hotels", "access", "Hotel Access Mode", "Enter hotel owner portal mode for a property"),
    ("subscriptions.view", "subscriptions", "view", "View Subscriptions", "View hotel subscription details and audit history"),
    ("subscriptions.manage", "subscriptions", "manage", "Manage Subscriptions", "Activate and extend hotel subscriptions"),
    ("rooms.view", "rooms", "view", "View Rooms & Rate Plans", "View room types across hotels"),
    ("rooms.edit", "rooms", "edit", "Edit Rooms & Rates", "Modify room types and rates"),
    ("bookings.view", "bookings", "view", "View Live Bookings", "View live bookings"),
    ("reservations.view", "reservations", "view", "View Reservations", "View multi-property reservations"),
    ("reservations.edit", "reservations", "edit", "Update Reservations", "Update reservation statuses"),
    ("booking_engine.view", "booking_engine", "view", "View Booking Engine", "View booking engine configuration"),
    ("booking_engine.edit", "booking_engine", "edit", "Edit Booking Engine", "Modify booking engine configuration"),
    ("master.rate_plans.view", "master", "view", "View Master Rate Plans", "View centralized master rate plans"),
    ("users.view", "users", "view", "View Users", "View platform users"),
    ("sub_users.manage", "sub_users", "manage", "Manage System Users", "Create, edit, delete, and assign privileges to System Users"),
    ("logs.view", "logs", "view", "View Rate Publish Logs", "View channel manager publish logs"),
    ("settings.view", "settings", "view", "View Settings", "View property configuration"),
    ("settings.edit", "settings", "edit", "Edit Settings", "Modify property configuration"),
    ("settings.manage", "settings", "manage", "Manage Settings", "Manage platform settings"),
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


def compute_central_platform_effective_permissions(
    db: Session, user_id: int, platform_role_id: int | None
) -> list[str]:
    role_codes: set[str] = set()
    if platform_role_id is not None:
        role_codes = set(
            db.scalars(
                select(PlatformPermission.code)
                .join(PlatformRolePermission, PlatformRolePermission.permission_id == PlatformPermission.id)
                .where(PlatformRolePermission.role_id == platform_role_id)
            )
        )
    overrides = db.execute(
        select(UserPermissionOverride.permission_code, UserPermissionOverride.effect).where(
            UserPermissionOverride.user_id == user_id,
            UserPermissionOverride.system_scope == "platform",
        )
    ).all()
    for code, effect in overrides:
        if effect == "grant":
            role_codes.add(code)
        elif effect == "revoke":
            role_codes.discard(code)
    return sorted(role_codes)


def compute_central_hotel_effective_permissions(
    db: Session, user_id: int, hotel_role_id: int | None
) -> list[str]:
    if hotel_role_id is not None:
        role_codes = set(
            db.scalars(
                select(HotelPermission.code)
                .join(HotelRolePermission, HotelRolePermission.permission_id == HotelPermission.id)
                .where(HotelRolePermission.role_id == hotel_role_id)
            )
        )
    else:
        role_codes = {"dashboard.view", "property.view", "rooms.view", "rooms.edit", "reservations.view", "reservations.create"}
    overrides = db.execute(
        select(UserPermissionOverride.permission_code, UserPermissionOverride.effect).where(
            UserPermissionOverride.user_id == user_id,
            UserPermissionOverride.system_scope == "hotel",
        )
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


def _scoped_session_ttls(remember_me: bool) -> tuple[datetime, datetime, datetime, int, int]:
    """Return (now_utc, access_exp_utc, refresh_exp_utc, access_max_age, refresh_max_age)."""
    now_utc = datetime.now(timezone.utc)
    access_delta = timedelta(minutes=settings.access_token_expire_minutes)
    refresh_delta = (
        timedelta(days=settings.remember_me_expire_days)
        if remember_me
        else timedelta(hours=settings.refresh_token_expire_hours)
    )
    return (
        now_utc,
        now_utc + access_delta,
        now_utc + refresh_delta,
        int(access_delta.total_seconds()),
        int(refresh_delta.total_seconds()),
    )


def _encode_scoped_refresh_jwt(
    *,
    subject_id: int,
    jti: str,
    token_type: str,
    central_user: bool,
    remember_me: bool,
    now_utc: datetime,
    exp_utc: datetime,
    property_id: int | None = None,
) -> str:
    payload: dict[str, Any] = {
        "sub": str(subject_id),
        "jti": jti,
        "purpose": "refresh_token",
        "token_type": token_type,
        "central_user": bool(central_user),
        "remember_me": bool(remember_me),
        "iat": int(now_utc.timestamp()),
        "exp": int(exp_utc.timestamp()),
    }
    if property_id is not None:
        payload["property_id"] = property_id
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_platform_session_pair(
    db: Session, sub_user: PlatformSubUser, remember_me: bool = False
) -> tuple[str, int, str, int]:
    jti = secrets.token_hex(24)
    now_utc, access_exp, refresh_exp, access_max_age, refresh_max_age = _scoped_session_ttls(remember_me)
    payload = {
        "sub": str(sub_user.id),
        "jti": jti,
        "token_type": "platform_sub_user",
        "role_id": sub_user.role_id,
        "iat": int(now_utc.timestamp()),
        "exp": int(access_exp.timestamp()),
    }
    access_token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    refresh_token = _encode_scoped_refresh_jwt(
        subject_id=sub_user.id,
        jti=jti,
        token_type="platform_sub_user",
        central_user=False,
        remember_me=remember_me,
        now_utc=now_utc,
        exp_utc=refresh_exp,
    )
    db.add(
        PlatformAuthSession(
            jti=jti,
            sub_user_id=sub_user.id,
            expires_at=refresh_exp.replace(tzinfo=None),
        )
    )
    sub_user.last_login_at = now_utc.replace(tzinfo=None)
    db.commit()
    return access_token, access_max_age, refresh_token, refresh_max_age


def create_platform_session(
    db: Session, sub_user: PlatformSubUser, remember_me: bool = False
) -> tuple[str, int | None]:
    access_token, access_max_age, _refresh, _rmax = create_platform_session_pair(
        db, sub_user, remember_me=remember_me
    )
    return access_token, access_max_age


def create_hotel_staff_session_pair(
    db: Session, sub_user: HotelSubUser, remember_me: bool = False
) -> tuple[str, int, str, int]:
    jti = secrets.token_hex(24)
    now_utc, access_exp, refresh_exp, access_max_age, refresh_max_age = _scoped_session_ttls(remember_me)
    payload = {
        "sub": str(sub_user.id),
        "jti": jti,
        "token_type": "hotel_sub_user",
        "property_id": sub_user.property_id,
        "role_id": sub_user.role_id,
        "iat": int(now_utc.timestamp()),
        "exp": int(access_exp.timestamp()),
    }
    access_token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    refresh_token = _encode_scoped_refresh_jwt(
        subject_id=sub_user.id,
        jti=jti,
        token_type="hotel_sub_user",
        central_user=False,
        remember_me=remember_me,
        now_utc=now_utc,
        exp_utc=refresh_exp,
        property_id=sub_user.property_id,
    )
    db.add(
        HotelAuthSession(
            jti=jti,
            sub_user_id=sub_user.id,
            property_id=sub_user.property_id,
            expires_at=refresh_exp.replace(tzinfo=None),
        )
    )
    sub_user.last_login_at = now_utc.replace(tzinfo=None)
    db.commit()
    return access_token, access_max_age, refresh_token, refresh_max_age


def create_hotel_staff_session(
    db: Session, sub_user: HotelSubUser, remember_me: bool = False
) -> tuple[str, int | None]:
    access_token, access_max_age, _refresh, _rmax = create_hotel_staff_session_pair(
        db, sub_user, remember_me=remember_me
    )
    return access_token, access_max_age


def create_central_platform_session_pair(
    db: Session, user: User, remember_me: bool = False
) -> tuple[str, int, str, int]:
    from app.models import SuperAdminUser

    if isinstance(user, SuperAdminUser):
        from app.security import create_session_pair

        at, max_age, rt, rmax, _jti = create_session_pair(db, user, remember_me=remember_me)
        return at, max_age, rt, rmax

    jti = secrets.token_hex(24)
    now_utc, access_exp, refresh_exp, access_max_age, refresh_max_age = _scoped_session_ttls(remember_me)
    from app.models import SuperAdminUser

    is_super_admin_user = isinstance(user, SuperAdminUser)
    payload = {
        "sub": str(user.id),
        "jti": jti,
        "token_type": "access" if is_super_admin_user else "platform_sub_user",
        "role_id": getattr(user, "platform_role_id", None) or 0,
        "role": getattr(user, "role", None),
        "user_source": "super_admin_users" if is_super_admin_user else "users",
        "central_user": True,
        "iat": int(now_utc.timestamp()),
        "exp": int(access_exp.timestamp()),
    }
    access_token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    refresh_token = _encode_scoped_refresh_jwt(
        subject_id=user.id,
        jti=jti,
        token_type="refresh" if is_super_admin_user else "platform_sub_user",
        central_user=True,
        remember_me=remember_me,
        now_utc=now_utc,
        exp_utc=refresh_exp,
    )
    db.add(
        AuthSession(
            jti=jti,
            user_id=getattr(user, "legacy_user_id", None) if is_super_admin_user else user.id,
            super_admin_user_id=user.id if is_super_admin_user else None,
            user_source="super_admin_users" if is_super_admin_user else "users",
            session_scope="core" if is_super_admin_user else "platform_sub_user",
            property_id=None,
            expires_at=refresh_exp.replace(tzinfo=None),
        )
    )
    if hasattr(user, "last_login_at"):
        user.last_login_at = now_utc.replace(tzinfo=None)
    db.commit()
    return access_token, access_max_age, refresh_token, refresh_max_age


def create_central_platform_session(
    db: Session, user: User, remember_me: bool = False
) -> tuple[str, int | None]:
    access_token, access_max_age, _refresh, _rmax = create_central_platform_session_pair(
        db, user, remember_me=remember_me
    )
    return access_token, access_max_age


def create_central_hotel_staff_session_pair(
    db: Session, user: User, property_id: int, remember_me: bool = False
) -> tuple[str, int, str, int]:
    jti = secrets.token_hex(24)
    now_utc, access_exp, refresh_exp, access_max_age, refresh_max_age = _scoped_session_ttls(remember_me)
    payload = {
        "sub": str(user.id),
        "jti": jti,
        "token_type": "hotel_sub_user",
        "property_id": property_id,
        "role_id": user.hotel_role_id or 0,
        "central_user": True,
        "iat": int(now_utc.timestamp()),
        "exp": int(access_exp.timestamp()),
    }
    access_token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    refresh_token = _encode_scoped_refresh_jwt(
        subject_id=user.id,
        jti=jti,
        token_type="hotel_sub_user",
        central_user=True,
        remember_me=remember_me,
        now_utc=now_utc,
        exp_utc=refresh_exp,
        property_id=property_id,
    )
    db.add(
        AuthSession(
            jti=jti,
            user_id=user.id,
            session_scope="hotel_sub_user",
            property_id=property_id,
            expires_at=refresh_exp.replace(tzinfo=None),
        )
    )
    user.last_login_at = now_utc.replace(tzinfo=None)
    db.commit()
    return access_token, access_max_age, refresh_token, refresh_max_age


def create_central_hotel_staff_session(
    db: Session, user: User, property_id: int, remember_me: bool = False
) -> tuple[str, int | None]:
    access_token, access_max_age, _refresh, _rmax = create_central_hotel_staff_session_pair(
        db, user, property_id, remember_me=remember_me
    )
    return access_token, access_max_age


def rotate_platform_session_refresh(
    db: Session, refresh_token: str
) -> tuple[str, int, str, int]:
    """Validate and atomically rotate a Platform Sub-User refresh token (legacy or central)."""
    try:
        payload = jwt.decode(refresh_token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Platform refresh token is invalid or expired.",
        ) from exc

    if payload.get("purpose") != "refresh_token" or payload.get("token_type") != "platform_sub_user":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    old_jti = payload.get("jti")
    sub = payload.get("sub")
    if not old_jti or not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    now_utc = datetime.now(timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)
    remember_me = bool(payload.get("remember_me", False))
    access_delta = timedelta(minutes=settings.access_token_expire_minutes)

    if payload.get("central_user"):
        row = db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.jti == old_jti, AuthSession.session_scope == "platform_sub_user")
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Platform session expired.")
        old_sess, user = row
        if old_sess.revoked_at is not None or old_sess.expires_at <= now_naive or str(user.id) != str(sub):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Platform session expired.")
        if user.account_status != "active" or normalize_role(user.role) != "ADMIN":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive.")
        role = db.get(PlatformRole, user.platform_role_id) if user.platform_role_id is not None else None
        if role is None or not role.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assigned role is inactive.")

        from sqlalchemy import text as sa_text
        res = db.execute(
            sa_text("UPDATE auth_sessions SET revoked_at = :now WHERE jti = :jti AND revoked_at IS NULL"),
            {"now": now_naive, "jti": old_jti},
        )
        if res.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token already used.")

        new_jti = secrets.token_hex(24)
        refresh_exp = old_sess.expires_at.replace(tzinfo=timezone.utc)
        access_exp = min(now_utc + access_delta, refresh_exp)
        access_max_age = max(1, int((access_exp - now_utc).total_seconds()))
        refresh_max_age = max(1, int((refresh_exp - now_utc).total_seconds()))
        access_token = jwt.encode(
            {
                "sub": str(user.id),
                "jti": new_jti,
                "token_type": "platform_sub_user",
                "role_id": user.platform_role_id or 0,
                "central_user": True,
                "iat": int(now_utc.timestamp()),
                "exp": int(access_exp.timestamp()),
            },
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        new_refresh = _encode_scoped_refresh_jwt(
            subject_id=user.id,
            jti=new_jti,
            token_type="platform_sub_user",
            central_user=True,
            remember_me=remember_me,
            now_utc=now_utc,
            exp_utc=refresh_exp,
        )
        db.add(
            AuthSession(
                jti=new_jti,
                user_id=user.id,
                session_scope="platform_sub_user",
                property_id=None,
                expires_at=old_sess.expires_at,
            )
        )
        db.commit()
        return access_token, access_max_age, new_refresh, refresh_max_age

    row = db.execute(
        select(PlatformAuthSession, PlatformSubUser, PlatformRole)
        .join(PlatformSubUser, PlatformSubUser.id == PlatformAuthSession.sub_user_id)
        .join(PlatformRole, PlatformRole.id == PlatformSubUser.role_id)
        .where(PlatformAuthSession.jti == old_jti)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Platform session expired.")
    old_sess, sub_user, role = row
    if old_sess.revoked_at is not None or old_sess.expires_at <= now_naive or str(sub_user.id) != str(sub):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Platform session expired.")
    if sub_user.account_status != "active" or not role.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account or role is inactive.")

    from sqlalchemy import text as sa_text
    res = db.execute(
        sa_text("UPDATE platform_auth_sessions SET revoked_at = :now WHERE jti = :jti AND revoked_at IS NULL"),
        {"now": now_naive, "jti": old_jti},
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token already used.")

    new_jti = secrets.token_hex(24)
    refresh_exp = old_sess.expires_at.replace(tzinfo=timezone.utc)
    access_exp = min(now_utc + access_delta, refresh_exp)
    access_max_age = max(1, int((access_exp - now_utc).total_seconds()))
    refresh_max_age = max(1, int((refresh_exp - now_utc).total_seconds()))
    access_token = jwt.encode(
        {
            "sub": str(sub_user.id),
            "jti": new_jti,
            "token_type": "platform_sub_user",
            "role_id": sub_user.role_id,
            "iat": int(now_utc.timestamp()),
            "exp": int(access_exp.timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    new_refresh = _encode_scoped_refresh_jwt(
        subject_id=sub_user.id,
        jti=new_jti,
        token_type="platform_sub_user",
        central_user=False,
        remember_me=remember_me,
        now_utc=now_utc,
        exp_utc=refresh_exp,
    )
    db.add(
        PlatformAuthSession(
            jti=new_jti,
            sub_user_id=sub_user.id,
            expires_at=old_sess.expires_at,
        )
    )
    db.commit()
    return access_token, access_max_age, new_refresh, refresh_max_age


def rotate_hotel_staff_session_refresh(
    db: Session, refresh_token: str
) -> tuple[str, int, str, int]:
    """Validate and atomically rotate a Hotel Staff refresh token (legacy or central)."""
    try:
        payload = jwt.decode(refresh_token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel Staff refresh token is invalid or expired.",
        ) from exc

    if payload.get("purpose") != "refresh_token" or payload.get("token_type") != "hotel_sub_user":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    old_jti = payload.get("jti")
    sub = payload.get("sub")
    if not old_jti or not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    now_utc = datetime.now(timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)
    remember_me = bool(payload.get("remember_me", False))
    access_delta = timedelta(minutes=settings.access_token_expire_minutes)

    if payload.get("central_user"):
        row = db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.jti == old_jti, AuthSession.session_scope == "hotel_sub_user")
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Hotel Staff session expired.")
        old_sess, user = row
        if old_sess.revoked_at is not None or old_sess.expires_at <= now_naive or str(user.id) != str(sub):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Hotel Staff session expired.")
        if user.account_status != "active" or normalize_role(user.role) != "HOTEL_USER":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive.")
        prop_id = user.property_id
        if prop_id is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Property assignment missing.")

        from sqlalchemy import text as sa_text
        res = db.execute(
            sa_text("UPDATE auth_sessions SET revoked_at = :now WHERE jti = :jti AND revoked_at IS NULL"),
            {"now": now_naive, "jti": old_jti},
        )
        if res.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token already used.")

        new_jti = secrets.token_hex(24)
        refresh_exp = old_sess.expires_at.replace(tzinfo=timezone.utc)
        access_exp = min(now_utc + access_delta, refresh_exp)
        access_max_age = max(1, int((access_exp - now_utc).total_seconds()))
        refresh_max_age = max(1, int((refresh_exp - now_utc).total_seconds()))
        access_token = jwt.encode(
            {
                "sub": str(user.id),
                "jti": new_jti,
                "token_type": "hotel_sub_user",
                "property_id": prop_id,
                "role_id": user.hotel_role_id or 0,
                "central_user": True,
                "iat": int(now_utc.timestamp()),
                "exp": int(access_exp.timestamp()),
            },
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        new_refresh = _encode_scoped_refresh_jwt(
            subject_id=user.id,
            jti=new_jti,
            token_type="hotel_sub_user",
            central_user=True,
            remember_me=remember_me,
            now_utc=now_utc,
            exp_utc=refresh_exp,
            property_id=prop_id,
        )
        db.add(
            AuthSession(
                jti=new_jti,
                user_id=user.id,
                session_scope="hotel_sub_user",
                property_id=prop_id,
                expires_at=old_sess.expires_at,
            )
        )
        db.commit()
        return access_token, access_max_age, new_refresh, refresh_max_age

    row = db.execute(
        select(HotelAuthSession, HotelSubUser, HotelRole)
        .join(HotelSubUser, HotelSubUser.id == HotelAuthSession.sub_user_id)
        .join(HotelRole, HotelRole.id == HotelSubUser.role_id)
        .where(HotelAuthSession.jti == old_jti)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Hotel Staff session expired.")
    old_sess, sub_user, role = row
    if old_sess.revoked_at is not None or old_sess.expires_at <= now_naive or str(sub_user.id) != str(sub):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Hotel Staff session expired.")
    if sub_user.account_status != "active" or not role.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account or role is inactive.")

    from sqlalchemy import text as sa_text
    res = db.execute(
        sa_text("UPDATE hotel_auth_sessions SET revoked_at = :now WHERE jti = :jti AND revoked_at IS NULL"),
        {"now": now_naive, "jti": old_jti},
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token already used.")

    new_jti = secrets.token_hex(24)
    refresh_exp = old_sess.expires_at.replace(tzinfo=timezone.utc)
    access_exp = min(now_utc + access_delta, refresh_exp)
    access_max_age = max(1, int((access_exp - now_utc).total_seconds()))
    refresh_max_age = max(1, int((refresh_exp - now_utc).total_seconds()))
    access_token = jwt.encode(
        {
            "sub": str(sub_user.id),
            "jti": new_jti,
            "token_type": "hotel_sub_user",
            "property_id": sub_user.property_id,
            "role_id": sub_user.role_id,
            "iat": int(now_utc.timestamp()),
            "exp": int(access_exp.timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    new_refresh = _encode_scoped_refresh_jwt(
        subject_id=sub_user.id,
        jti=new_jti,
        token_type="hotel_sub_user",
        central_user=False,
        remember_me=remember_me,
        now_utc=now_utc,
        exp_utc=refresh_exp,
        property_id=sub_user.property_id,
    )
    db.add(
        HotelAuthSession(
            jti=new_jti,
            sub_user_id=sub_user.id,
            property_id=sub_user.property_id,
            expires_at=old_sess.expires_at,
        )
    )
    db.commit()
    return access_token, access_max_age, new_refresh, refresh_max_age


def decode_and_validate_platform_session(
    token: str, db: Session
) -> tuple[PlatformSubUser | User, PlatformRole, PlatformAuthSession | AuthSession, list[str]]:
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

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    central_row = None
    if get_schema_capabilities(db).has_session_scope:
        central_row = db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.jti == jti, AuthSession.session_scope == "platform_sub_user")
        ).first()
    if central_row is not None:
        session_row, user = central_row
        if session_row.revoked_at is not None or session_row.expires_at <= now_naive:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Platform session has expired or been logged out.",
            )
        if str(user.id) != str(sub) or normalize_role(user.role) != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            )
        if user.account_status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account is {user.account_status}.",
            )
        role = (
            db.get(PlatformRole, user.platform_role_id)
            if user.platform_role_id is not None
            else None
        )
        if role is None or not role.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Assigned role is inactive.",
            )
        perms = compute_central_platform_effective_permissions(db, user.id, role.id)
        return user, role, session_row, perms

    row = db.execute(
        select(PlatformAuthSession, PlatformSubUser, PlatformRole)
        .join(PlatformSubUser, PlatformSubUser.id == PlatformAuthSession.sub_user_id)
        .join(PlatformRole, PlatformRole.id == PlatformSubUser.role_id)
        .where(PlatformAuthSession.jti == jti)
    ).first()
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
) -> tuple[HotelSubUser | User, HotelRole, Property, HotelAuthSession | AuthSession, list[str]]:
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

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    central_row = None
    if get_schema_capabilities(db).has_session_scope:
        central_row = db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.jti == jti, AuthSession.session_scope == "hotel_sub_user")
        ).first()
    if central_row is not None:
        session_row, user = central_row
        if session_row.revoked_at is not None or session_row.expires_at <= now_naive:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Hotel Staff session has expired or been logged out.",
            )
        if str(user.id) != str(sub) or normalize_role(user.role) != "HOTEL_USER":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            )
        if bool(getattr(user, "needs_property_assignment", False)) or user.property_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account requires a valid property assignment.",
            )
        if session_row.property_id != user.property_id or payload.get("property_id") != user.property_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Property scope mismatch.",
            )
        if user.account_status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account is {user.account_status}.",
            )
        prop = db.get(Property, user.property_id)
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Assigned property is unavailable.",
            )
        if user.hotel_role_id is not None:
            role = db.get(HotelRole, user.hotel_role_id)
            if role is None or not role.is_active or role.property_id != prop.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Assigned role is inactive.",
                )
        else:
            role = HotelRole(
                id=0,
                property_id=prop.id,
                name="Hotel Staff",
                slug="hotel-staff",
                is_active=True,
                created_by_user_id=user.id,
            )
        perms = compute_central_hotel_effective_permissions(db, user.id, user.hotel_role_id)
        return user, role, prop, session_row, perms

    row = db.execute(
        select(HotelAuthSession, HotelSubUser, HotelRole, Property)
        .join(HotelSubUser, HotelSubUser.id == HotelAuthSession.sub_user_id)
        .join(HotelRole, HotelRole.id == HotelSubUser.role_id)
        .join(Property, Property.id == HotelSubUser.property_id)
        .where(HotelAuthSession.jti == jti)
    ).first()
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
    request: Request,
    property_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> tuple[User | SuperAdminUser, Property]:
    """Allow the respective Hotel Owner OR an active SUPER_ADMIN in Hotel Access mode."""
    from app.security import get_active_hotel_access_property_id, get_current_session, get_effective_permissions

    try:
        user, session_row = get_hotel_owner_session(request=request, db=db)
        if normalize_role(user.role) != "HOTEL_OWNER":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the Hotel Owner can manage hotel staff and roles.",
            )
        prop = resolve_hotel_context(db, user, session_row, property_id, active_property_id=None)
        return user, prop
    except HTTPException as owner_exc:
        if owner_exc.status_code != status.HTTP_401_UNAUTHORIZED:
            raise

    user, session_row = get_current_session(request=request, db=db)
    user_status = getattr(user, "account_status", None) or getattr(user, "status", None)
    role_val = normalize_role(user.role)
    is_authorized_admin = role_val == "ADMIN" and "hotels.access" in set(get_effective_permissions(user))
    if (role_val != "SUPER_ADMIN" and not is_authorized_admin) or user_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Hotel Owner, Super Admin, or authorized Admin in Hotel Access mode can manage hotel staff and roles.",
        )
    active_prop_id = get_active_hotel_access_property_id(request, user, session_row)
    if active_prop_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active Hotel Access property context is required.",
        )
    if property_id is not None and int(property_id) != int(active_prop_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-property access is denied.",
        )
    prop = db.get(Property, int(active_prop_id))
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return user, prop


def get_or_create_default_platform_role(
    db: Session, created_by_user_id: int | None = None
) -> PlatformRole:
    """Return an existing active full-access PlatformRole, or create one if none exists."""
    catalog = ensure_platform_permissions_seeded(db)
    all_codes = set(catalog.keys())
    existing_roles = list(
        db.scalars(
            select(PlatformRole)
            .where(PlatformRole.is_active.is_(True))
            .options(selectinload(PlatformRole.role_permissions).selectinload(PlatformRolePermission.permission))
            .order_by(PlatformRole.id.asc())
        )
    )
    for role in existing_roles:
        role_codes = {
            rp.permission.code for rp in (role.role_permissions or []) if rp.permission is not None
        }
        if all_codes.issubset(role_codes):
            return role

    slug = "super-admin-access"
    existing_by_slug = db.scalar(select(PlatformRole).where(PlatformRole.slug == slug))
    if existing_by_slug is not None:
        existing_by_slug.is_active = True
        existing_codes = {
            rp.permission_id
            for rp in db.scalars(
                select(PlatformRolePermission).where(PlatformRolePermission.role_id == existing_by_slug.id)
            )
        }
        for perm in catalog.values():
            if perm.id not in existing_codes:
                db.add(PlatformRolePermission(role_id=existing_by_slug.id, permission_id=perm.id))
        db.flush()
        return existing_by_slug

    creator_id = created_by_user_id
    if creator_id is None:
        creator_id = db.scalar(
            select(User.id).where(User.role.in_(("SUPER_ADMIN", "super_admin"))).order_by(User.id.asc()).limit(1)
        )
    role = PlatformRole(
        name="Super Admin Access",
        slug=slug,
        description="Default full Super Admin access for system users",
        is_active=True,
        created_by_user_id=creator_id or 1,
    )
    db.add(role)
    db.flush()
    for perm in catalog.values():
        db.add(PlatformRolePermission(role_id=role.id, permission_id=perm.id))
    db.flush()
    return role


def require_super_admin_or_admin(
    request: Request,
    db: Session = Depends(get_db),
) -> Any:
    """Allow active SUPER_ADMIN (core session) or active ADMIN / platform_sub_user (platform session)."""
    from app.security import SESSION_COOKIE_NAME, decode_and_validate_session

    tab_scope = (request.headers.get("X-AIHMS-Admin-Session") or "").strip().lower()
    if tab_scope not in ("core", "platform"):
        tab_scope = ""

    core_token = request.cookies.get(SESSION_COOKIE_NAME)
    if core_token and tab_scope in ("", "core"):
        try:
            user, sess = decode_and_validate_session(core_token, db)
            scope_ok = (not get_schema_capabilities(db).has_session_scope) or (sess.session_scope == "core")
            if (
                scope_ok
                and normalize_role(user.role) in ("SUPER_ADMIN", "ADMIN")
                and (
                    getattr(user, "account_status", None)
                    or getattr(user, "status", None)
                ) == "active"
            ):
                return user
        except HTTPException:
            if tab_scope == "core":
                raise

    platform_token = request.cookies.get(PLATFORM_SESSION_COOKIE_NAME)
    if platform_token and tab_scope in ("", "platform"):
        sub_user, role, _sess, _perms = decode_and_validate_platform_session(platform_token, db)
        if getattr(sub_user, "account_status", None) == "active" and role and role.is_active:
            return sub_user

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )
