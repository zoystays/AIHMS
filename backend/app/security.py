"""Security helpers: Argon2 password hashing, JWT + session validation, rate limiting, and RBAC."""

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from threading import Lock
from typing import Callable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
import jwt
from jwt import InvalidTokenError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, get_schema_capabilities
from app.services.subscription_service import ensure_active_hotel_subscription
from app.models import AuthSession, HotelOwnership, Property, User

SESSION_COOKIE_NAME = "aihms_session"
REFRESH_COOKIE_NAME = "aihms_refresh"
HOTEL_OWNER_SESSION_COOKIE_NAME = "aihms_hotel_session"
HOTEL_OWNER_REFRESH_COOKIE_NAME = "aihms_hotel_refresh"
HOTEL_ACCESS_COOKIE_NAME = "aihms_hotel_access"
ONBOARD_ENTRY_COOKIE_NAME = "aihms_onboard_entry"
ONBOARD_ENTRY_TTL_SECONDS = 30 * 60
_ONBOARD_ENTRY_NONCES: dict[str, tuple[int, int, float]] = {}
_ONBOARD_ENTRY_LOCK = Lock()

CANONICAL_ROLES = (
    "SUPER_ADMIN",
    "ADMIN",
    "HOTEL_OWNER",
    "HOTEL_ADMIN_USER",
    "HOTEL_USER",
)

ROLE_ALIASES: dict[str, str] = {
    "super_admin": "SUPER_ADMIN",
    "SUPER_ADMIN": "SUPER_ADMIN",
    "ADMIN": "ADMIN",
    "hotel_owner": "HOTEL_OWNER",
    "HOTEL_OWNER": "HOTEL_OWNER",
    "hotel_admin": "HOTEL_ADMIN_USER",
    "HOTEL_ADMIN_USER": "HOTEL_ADMIN_USER",
    "staff": "HOTEL_USER",
    "HOTEL_USER": "HOTEL_USER",
}


def normalize_role(role: str | None) -> str:
    """Normalize a known legacy or canonical role; preserve unknown/unresolved roles unchanged."""
    cleaned = (role or "").strip()
    if cleaned in ROLE_ALIASES:
        return ROLE_ALIASES[cleaned]
    return cleaned


ALL_PERMISSIONS = (
    "update_rates",
    "update_rooms",
    "bulk_update",
    "live_bookings",
    "create_reservation",
    "settings",
    "onboard_property",
    "manage_users",
)

_HOTEL_ADMIN_PERMS = [
    "update_rates",
    "update_rooms",
    "bulk_update",
    "live_bookings",
    "create_reservation",
    "settings",
]
_HOTEL_USER_PERMS = [
    "update_rooms",
    "live_bookings",
    "create_reservation",
]

ROLE_DEFAULT_PERMISSIONS: dict[str, list[str]] = {
    "SUPER_ADMIN": list(ALL_PERMISSIONS),
    "ADMIN": [],
    "HOTEL_OWNER": list(_HOTEL_ADMIN_PERMS),
    "HOTEL_ADMIN_USER": list(_HOTEL_ADMIN_PERMS),
    "HOTEL_USER": list(_HOTEL_USER_PERMS),
    # Legacy lowercase aliases kept for backward compatibility
    "super_admin": list(ALL_PERMISSIONS),
    "hotel_admin": list(_HOTEL_ADMIN_PERMS),
    "hotel_owner": list(_HOTEL_ADMIN_PERMS),
    "staff": list(_HOTEL_USER_PERMS),
}

_ph = PasswordHasher()

# Thread-safe sliding window rate limiter for login attempts
_LOGIN_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()
MAX_LOGIN_ATTEMPTS = 5
RATE_WINDOW_SECONDS = 300.0


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _ph.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    if not stored_hash or not stored_hash.startswith("$argon2"):
        return False
    try:
        return _ph.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> str | None:
    """Return an error string if password does not meet complexity requirements."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password cannot exceed 128 characters."
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one digit."
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must contain at least one special character."
    return None


def hash_reset_token(raw_token: str) -> str:
    """Hash a password-reset token with SHA-256 before storing or querying in MySQL."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_effective_permissions(user: User) -> list[str]:
    """Compute effective permission list for a user based on canonical role and overrides."""
    role_norm = normalize_role(user.role)
    if role_norm == "SUPER_ADMIN":
        return list(ALL_PERMISSIONS)
    if role_norm in ("HOTEL_ADMIN_USER", "HOTEL_OWNER"):
        return list(ROLE_DEFAULT_PERMISSIONS[role_norm])
    from app.models import SuperAdminUser
    if isinstance(user, SuperAdminUser):
        if str(user.role or "").upper() == "SUPER_ADMIN":
            return sorted(ALL_PERMISSIONS)
        raw_p = getattr(user, "permissions_json", None)
        if isinstance(raw_p, list):
            return [str(p).strip() for p in raw_p if str(p).strip()]
        if isinstance(raw_p, str) and raw_p.strip():
            try:
                import json
                parsed = json.loads(raw_p)
                if isinstance(parsed, list):
                    return [str(p).strip() for p in parsed if str(p).strip()]
            except (ValueError, TypeError):
                return []
        return []

    perms_json = getattr(user, "permissions_json", None)
    if isinstance(perms_json, list):
        allowed = set(ROLE_DEFAULT_PERMISSIONS["HOTEL_ADMIN_USER"])
        return [p for p in user.permissions_json if p in allowed]
    return list(ROLE_DEFAULT_PERMISSIONS["HOTEL_USER"])


def _rate_key(request: Request, identifier: str) -> str:
    client_host = request.client.host if request.client else "unknown"
    return f"{client_host}:{identifier.strip().lower()}"


def check_login_rate_limit(request: Request, identifier: str) -> None:
    """Raise 429 Too Many Requests if failed attempts exceed threshold in window."""
    key = _rate_key(request, identifier)
    now = datetime.now(timezone.utc).timestamp()
    with _RATE_LOCK:
        bucket = _LOGIN_ATTEMPTS[key]
        while bucket and (now - bucket[0]) > RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= MAX_LOGIN_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please try again in 5 minutes.",
            )


def record_failed_login(request: Request, identifier: str) -> None:
    """Record a failed login timestamp for rate limiting."""
    key = _rate_key(request, identifier)
    now = datetime.now(timezone.utc).timestamp()
    with _RATE_LOCK:
        bucket = _LOGIN_ATTEMPTS[key]
        while bucket and (now - bucket[0]) > RATE_WINDOW_SECONDS:
            bucket.popleft()
        bucket.append(now)


def clear_login_attempts(request: Request, identifier: str) -> None:
    """Clear failed login counter after a successful login."""
    key = _rate_key(request, identifier)
    with _RATE_LOCK:
        _LOGIN_ATTEMPTS.pop(key, None)


def require_super_admin_permission(permission_code: str):
    """Enforce explicit permission for SuperAdminUser ADMIN accounts; SUPER_ADMIN is unrestricted."""
    def _dep(user: Any = Depends(get_current_user)) -> Any:
        from app.models import SuperAdminUser
        if isinstance(user, SuperAdminUser) and str(user.role or "").upper() != "SUPER_ADMIN":
            granted = set(get_effective_permissions(user))
            if permission_code not in granted:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Missing required permission: {permission_code}",
                )
        return user
    return _dep


def _persist_auth_session_row(
    db: Session,
    *,
    jti: str,
    user_id: int | None,
    session_scope: str,
    expires_at_naive: datetime,
    property_id: int | None = None,
    user_source: str = "users",
    super_admin_user_id: int | None = None,
) -> AuthSession | None:
    """Persist an AuthSession row while staying compatible with unmigrated schemas."""
    caps = get_schema_capabilities(db)
    if caps.has_session_scope:
        row = AuthSession(
            jti=jti,
            user_id=user_id,
            user_source=user_source,
            super_admin_user_id=super_admin_user_id,
            session_scope=session_scope,
            property_id=property_id,
            expires_at=expires_at_naive,
        )
        db.add(row)
        return row
    db.execute(
        text(
            "INSERT INTO auth_sessions (jti, user_id, expires_at) "
            "VALUES (:jti, :user_id, :expires_at)"
        ),
        {"jti": jti, "user_id": user_id, "expires_at": expires_at_naive},
    )
    return None


def _encode_access_jwt(
    user: User,
    jti: str,
    scope: str,
    now_utc: datetime,
    exp_utc: datetime,
) -> str:
    payload = {
        "sub": str(user.id),
        "jti": jti,
        "role": user.role,
        "scope": scope,
        "iat": int(now_utc.timestamp()),
        "exp": int(exp_utc.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def _encode_refresh_jwt(
    user: User,
    jti: str,
    scope: str,
    now_utc: datetime,
    exp_utc: datetime,
    remember_me: bool,
) -> str:
    payload = {
        "sub": str(user.id),
        "jti": jti,
        "purpose": "refresh_token",
        "scope": scope,
        "remember_me": bool(remember_me),
        "iat": int(now_utc.timestamp()),
        "exp": int(exp_utc.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_session_pair(
    db: Session,
    user: User,
    remember_me: bool = False,
    session_scope: str = "core",
    property_id: int | None = None,
) -> tuple[str, int, str, int, str]:
    """Issue access + refresh JWTs and persist server-side AuthSession with persistent max_age."""
    jti = secrets.token_hex(24)
    now_utc = datetime.now(timezone.utc)
    access_delta = timedelta(minutes=settings.access_token_expire_minutes)
    refresh_delta = (
        timedelta(days=settings.remember_me_expire_days)
        if remember_me
        else timedelta(hours=settings.refresh_token_expire_hours)
    )
    access_exp_utc = now_utc + access_delta
    refresh_exp_utc = now_utc + refresh_delta
    access_max_age = int(access_delta.total_seconds())
    refresh_max_age = int(refresh_delta.total_seconds())

    access_token = _encode_access_jwt(user, jti, session_scope, now_utc, access_exp_utc)
    refresh_token = _encode_refresh_jwt(
        user, jti, session_scope, now_utc, refresh_exp_utc, remember_me
    )
    from app.models import SuperAdminUser

    is_sa_user = isinstance(user, SuperAdminUser)
    _persist_auth_session_row(
        db,
        jti=jti,
        user_id=getattr(user, "legacy_user_id", None) if is_sa_user else user.id,
        user_source="super_admin_users" if is_sa_user else "users",
        super_admin_user_id=user.id if is_sa_user else None,
        session_scope=session_scope,
        property_id=property_id,
        expires_at_naive=refresh_exp_utc.replace(tzinfo=None),
    )
    db.commit()
    return access_token, access_max_age, refresh_token, refresh_max_age, jti


def create_access_session(
    db: Session,
    user: User,
    remember_me: bool = False,
    session_scope: str = "core",
) -> tuple[str, int | None]:
    """Issue a signed JWT and persist its session ID in auth_sessions for revocation support."""
    access_token, access_max_age, _refresh_token, _refresh_max_age, _jti = create_session_pair(
        db, user, remember_me=remember_me, session_scope=session_scope
    )
    return access_token, access_max_age


def rotate_auth_session_refresh(
    db: Session,
    refresh_token: str,
    expected_scope: str,
) -> tuple[User, AuthSession, str, int, str, int, str]:
    """Validate refresh JWT, atomically revoke old session, and issue rotated access + refresh pair."""
    try:
        payload = jwt.decode(
            refresh_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is invalid or expired.",
        ) from exc

    if payload.get("purpose") != "refresh_token" or payload.get("scope") != expected_scope:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token scope.",
        )

    old_jti = payload.get("jti")
    sub = payload.get("sub")
    if not old_jti or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    row = db.execute(
        select(AuthSession, User)
        .outerjoin(User, User.id == AuthSession.user_id)
        .where(AuthSession.jti == old_jti)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or been logged out.",
        )
    old_session, user = row
    if get_schema_capabilities(db).has_session_scope and old_session.session_scope != expected_scope:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session scope for this portal.",
        )
    now_utc = datetime.now(timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)
    if old_session.revoked_at is not None or old_session.expires_at <= now_naive:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or been logged out.",
        )
    if getattr(old_session, "user_source", "users") == "super_admin_users":
        from app.services.super_admin_users_service import resolve_super_admin_session_user

        sa_user = resolve_super_admin_session_user(db, old_session)
        if sa_user is not None:
            user = sa_user

    if user is None or str(user.id) != str(sub):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )
    acc_status = getattr(user, "account_status", None) or getattr(user, "status", "active")
    if acc_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {user.account_status}.",
        )

    # Atomic single-use revocation to prevent concurrent replay of the same refresh token.
    res = db.execute(
        text(
            "UPDATE auth_sessions SET revoked_at = :now "
            "WHERE jti = :jti AND revoked_at IS NULL"
        ),
        {"now": now_naive, "jti": old_jti},
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has already been used or revoked.",
        )

    new_jti = secrets.token_hex(24)
    refresh_exp_utc = old_session.expires_at.replace(tzinfo=timezone.utc)
    access_delta = timedelta(minutes=settings.access_token_expire_minutes)
    access_exp_utc = min(now_utc + access_delta, refresh_exp_utc)
    access_max_age = max(1, int((access_exp_utc - now_utc).total_seconds()))
    refresh_max_age = max(1, int((refresh_exp_utc - now_utc).total_seconds()))
    remember_me = bool(payload.get("remember_me", False))

    access_token = _encode_access_jwt(user, new_jti, expected_scope, now_utc, access_exp_utc)
    new_refresh_token = _encode_refresh_jwt(
        user, new_jti, expected_scope, now_utc, refresh_exp_utc, remember_me
    )
    is_sa_user = getattr(old_session, "user_source", "users") == "super_admin_users"
    new_row = _persist_auth_session_row(
        db,
        jti=new_jti,
        user_id=getattr(user, "legacy_user_id", None) if is_sa_user else user.id,
        user_source="super_admin_users" if is_sa_user else "users",
        super_admin_user_id=user.id if is_sa_user else None,
        session_scope=expected_scope,
        property_id=getattr(old_session, "property_id", None)
        if get_schema_capabilities(db).has_session_scope
        else None,
        expires_at_naive=old_session.expires_at,
    )
    db.commit()
    if new_row is None:
        new_row = db.scalar(select(AuthSession).where(AuthSession.jti == new_jti))
    assert new_row is not None
    return user, new_row, access_token, access_max_age, new_refresh_token, refresh_max_age, old_jti


def extract_token_from_request(
    request: Request,
    cookie_name: str = SESSION_COOKIE_NAME,
) -> str | None:
    """Read JWT from the requested HttpOnly cookie first, or Authorization Bearer header."""
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip() or None
    return None


def decode_and_validate_session(
    token: str,
    db: Session,
    allowed_scopes: tuple[str, ...] = ("core",),
) -> tuple[User, AuthSession]:
    """Verify JWT signature, expiry, active server-side session, and active user status."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required or session expired.",
        ) from exc

    if payload.get("purpose") == "refresh_token":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token cannot be used for API access.",
        )
    token_scope = payload.get("scope", "core")
    if token_scope not in allowed_scopes:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session scope for this portal.",
        )

    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    row = db.execute(
        select(AuthSession, User)
        .outerjoin(User, User.id == AuthSession.user_id)
        .where(AuthSession.jti == jti)
    ).first()
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or been logged out.",
        )
    session_row, user = row
    if get_schema_capabilities(db).has_session_scope and session_row.session_scope not in allowed_scopes:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session scope for this portal.",
        )
    if (
        session_row.revoked_at is not None
        or session_row.expires_at <= now_naive
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or been logged out.",
        )

    if getattr(session_row, "user_source", "users") == "super_admin_users":
        from app.services.super_admin_users_service import resolve_super_admin_session_user

        sa_user = resolve_super_admin_session_user(db, session_row)
        if sa_user is not None:
            user = sa_user

    if str(user.id) != str(sub):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )
    if user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {user.account_status}.",
        )
    return user, session_row


def get_core_session(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, AuthSession]:
    """Authenticate ONLY Super Admin core sessions (aihms_session / Bearer)."""
    token = extract_token_from_request(request, SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return decode_and_validate_session(token, db, allowed_scopes=("core",))


def get_hotel_owner_session(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, AuthSession]:
    """Authenticate ONLY Hotel Owner / Hotel Admin sessions (aihms_hotel_session / Bearer)."""
    token = extract_token_from_request(request, HOTEL_OWNER_SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel authentication required.",
        )
    return decode_and_validate_session(token, db, allowed_scopes=("hotel_owner",))


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, AuthSession]:
    """FastAPI dependency returning (authenticated active User, AuthSession) for core or hotel_owner."""
    portal_hint = (request.headers.get("X-AIHMS-Portal") or "").strip().lower()
    if portal_hint == "hotel_owner":
        return get_hotel_owner_session(request, db)
    if portal_hint == "super_admin":
        return get_core_session(request, db)

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        bearer = auth_header[7:].strip() or None
        if bearer:
            return decode_and_validate_session(bearer, db, allowed_scopes=("core", "hotel_owner"))

    core_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    hotel_cookie = request.cookies.get(HOTEL_OWNER_SESSION_COOKIE_NAME)
    if core_cookie and not hotel_cookie:
        return decode_and_validate_session(core_cookie, db, allowed_scopes=("core",))
    if hotel_cookie and not core_cookie:
        return decode_and_validate_session(hotel_cookie, db, allowed_scopes=("hotel_owner",))
    if core_cookie and hotel_cookie:
        if request.cookies.get(HOTEL_ACCESS_COOKIE_NAME):
            return decode_and_validate_session(core_cookie, db, allowed_scopes=("core",))
        return decode_and_validate_session(hotel_cookie, db, allowed_scopes=("hotel_owner",))

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )


def get_current_user(
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
) -> User:
    """FastAPI dependency returning the authenticated active User or 401/403."""
    return session_ctx[0]


def cookie_security_params(request: Request) -> tuple[bool, str]:
    """Resolve cookie Secure and SameSite flags for both local HTTP and production HTTPS."""
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    origin = request.headers.get("origin", "").strip().lower()
    is_https = (
        request.url.scheme == "https"
        or forwarded_proto == "https"
        or origin.startswith("https://")
    )
    if is_https:
        samesite = settings.cookie_samesite or "none"
        return True, samesite
    return False, "lax"


def create_hotel_access_token(
    user: User,
    session_row: AuthSession,
    property_id: int,
) -> tuple[str, int]:
    """Issue a signed JWT for Super Admin Hotel Access Mode bound to the active AuthSession."""
    now_utc = datetime.now(timezone.utc)
    sess_exp = session_row.expires_at.replace(tzinfo=timezone.utc)
    max_age = max(60, int((sess_exp - now_utc).total_seconds()))
    payload = {
        "sub": str(user.id),
        "jti": session_row.jti,
        "active_property_id": int(property_id),
        "purpose": "super_admin_hotel_access",
        "iat": int(now_utc.timestamp()),
        "exp": int(sess_exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, max_age


def get_active_hotel_access_property_id(
    request: Request,
    user: User,
    session_row: AuthSession,
) -> int | None:
    """Decode and verify the signed HttpOnly hotel access cookie against the current AuthSession."""
    if normalize_role(user.role) not in ("SUPER_ADMIN", "ADMIN"):
        return None
    raw_token = request.cookies.get(HOTEL_ACCESS_COOKIE_NAME)
    if not raw_token:
        return None
    try:
        payload = jwt.decode(
            raw_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except InvalidTokenError:
        return None

    if payload.get("purpose") != "super_admin_hotel_access":
        return None
    if str(payload.get("sub", "")) != str(user.id):
        return None
    token_jti = str(payload.get("jti", ""))
    if not token_jti or not secrets.compare_digest(token_jti, session_row.jti):
        return None

    prop_id = payload.get("active_property_id")
    if isinstance(prop_id, int) and prop_id > 0:
        return prop_id
    return None


def _prune_expired_onboard_nonces(now_ts: float) -> None:
    expired = [k for k, (_uid, _jti, exp_ts) in _ONBOARD_ENTRY_NONCES.items() if exp_ts <= now_ts]
    for k in expired:
        _ONBOARD_ENTRY_NONCES.pop(k, None)


def create_onboard_entry_token(user: User, session_row: AuthSession) -> tuple[str, int]:
    """Issue a short-lived, single-use JWT bound to the authenticated HOTEL_OWNER session."""
    now_utc = datetime.now(timezone.utc)
    now_ts = now_utc.timestamp()
    exp_ts = now_ts + ONBOARD_ENTRY_TTL_SECONDS
    nonce = secrets.token_urlsafe(24)
    with _ONBOARD_ENTRY_LOCK:
        _prune_expired_onboard_nonces(now_ts)
        _ONBOARD_ENTRY_NONCES[nonce] = (int(user.id), session_row.jti, exp_ts)
    payload = {
        "sub": str(user.id),
        "jti": session_row.jti,
        "nonce": nonce,
        "purpose": "hotel_owner_add_property_entry",
        "iat": int(now_ts),
        "exp": int(exp_ts),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, ONBOARD_ENTRY_TTL_SECONDS


def verify_onboard_entry_token(
    request: Request,
    user: User,
    session_row: AuthSession,
    consume: bool = False,
) -> bool:
    """Verify (and optionally consume) the signed HttpOnly Add Hotel entry token."""
    if normalize_role(user.role) != "HOTEL_OWNER":
        return False
    raw_token = request.cookies.get(ONBOARD_ENTRY_COOKIE_NAME)
    if not raw_token:
        return False
    try:
        payload = jwt.decode(
            raw_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except InvalidTokenError:
        return False

    if payload.get("purpose") != "hotel_owner_add_property_entry":
        return False
    if str(payload.get("sub", "")) != str(user.id):
        return False
    token_jti = str(payload.get("jti", ""))
    if not token_jti or not secrets.compare_digest(token_jti, session_row.jti):
        return False
    nonce = str(payload.get("nonce", ""))
    if not nonce:
        return False

    now_ts = datetime.now(timezone.utc).timestamp()
    with _ONBOARD_ENTRY_LOCK:
        _prune_expired_onboard_nonces(now_ts)
        entry = _ONBOARD_ENTRY_NONCES.get(nonce)
        if entry is None:
            return False
        stored_uid, stored_jti, exp_ts = entry
        if exp_ts <= now_ts or stored_uid != int(user.id) or not secrets.compare_digest(stored_jti, session_row.jti):
            _ONBOARD_ENTRY_NONCES.pop(nonce, None)
            return False
        if consume:
            _ONBOARD_ENTRY_NONCES.pop(nonce, None)
        return True


def revoke_onboard_entry_token(
    request: Request,
    user: User,
    session_row: AuthSession,
) -> None:
    """Consume/revoke any active Add Hotel entry token for the current session."""
    verify_onboard_entry_token(request, user, session_row, consume=True)


def get_property_approval_status(db: Session, prop: Property) -> str:
    """Return normalized property approval status ('pending', 'approved', or 'rejected')."""
    if get_schema_capabilities(db).has_property_approval_status:
        row_val = db.scalar(
            text("SELECT approval_status FROM properties WHERE property_id = :pid"),
            {"pid": prop.id},
        )
        val = (row_val or "").strip().lower()
        if val in ("pending", "approved", "rejected"):
            return val
    if bool(prop.is_active):
        return "approved"
    if (getattr(prop, "onboarding_status", "") or "").strip().lower() == "rejected":
        return "rejected"
    return "pending"


def get_owner_properties(db: Session, user: User) -> list[Property]:
    """Return all active Property records owned by a HOTEL_OWNER via hotel_ownerships and legacy links."""
    caps = get_schema_capabilities(db)
    prop_ids: list[int] = []
    seen: set[int] = set()
    if caps.has_hotel_ownerships:
        ownerships = list(
            db.scalars(
                select(HotelOwnership)
                .where(HotelOwnership.user_id == user.id, HotelOwnership.status == "active")
                .order_by(HotelOwnership.is_primary.desc(), HotelOwnership.id.asc())
            )
        )
        for row in ownerships:
            pid = getattr(row, "property_id", None)
            if isinstance(pid, int) and pid not in seen:
                seen.add(pid)
                prop_ids.append(pid)
    if user.property_id is not None and user.property_id not in seen:
        seen.add(user.property_id)
        prop_ids.append(user.property_id)
    legacy_owned = list(
        db.scalars(select(Property.id).where(Property.owner_id == user.id).order_by(Property.id.asc()))
    )
    for pid in legacy_owned:
        if isinstance(pid, int) and pid not in seen:
            seen.add(pid)
            prop_ids.append(pid)
    if not prop_ids:
        return []
    if len(prop_ids) == 1:
        single = db.scalar(select(Property).where(Property.id == prop_ids[0]))
        return [single] if single is not None else []
    props_by_id = {p.id: p for p in db.scalars(select(Property).where(Property.id.in_(prop_ids)))}
    return [props_by_id[pid] for pid in prop_ids if pid in props_by_id]


def resolve_hotel_context(
    db: Session,
    user: User,
    session_row: AuthSession,
    requested_property_id: int | None = None,
    active_property_id: int | None = None,
) -> Property:
    """Resolve the single authorized Property for Hotel roles or Super Admin Hotel Access Mode."""
    role_norm = normalize_role(user.role)
    if role_norm in ("SUPER_ADMIN", "ADMIN"):
        if active_property_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Super Admin must enter a hotel's access mode to perform this action.",
            )
        prop = db.scalar(select(Property).where(Property.id == active_property_id))
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected hotel no longer exists.",
            )
        if requested_property_id is not None and requested_property_id != prop.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for requested property.",
            )
        ensure_active_hotel_subscription(db, user, prop.id)
        return prop

    if role_norm == "HOTEL_OWNER":
        owned = get_owner_properties(db, user)
        if not owned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No property is assigned to this account.",
            )
        if requested_property_id is not None:
            matched = next((p for p in owned if p.id == requested_property_id), None)
            if matched is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied for requested property.",
                )
            approval = get_property_approval_status(db, matched)
            if approval != "approved":
                detail = (
                    "This property is pending Super Admin approval and cannot open the operational dashboard yet."
                    if approval == "pending"
                    else "This property has been rejected and cannot open the operational dashboard."
                )
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
            ensure_active_hotel_subscription(db, user, matched.id)
            return matched
        approved_owned = [p for p in owned if get_property_approval_status(db, p) == "approved"]
        if not approved_owned:
            first_status = get_property_approval_status(db, owned[0])
            detail = (
                "This property is pending Super Admin approval and cannot open the operational dashboard yet."
                if first_status == "pending"
                else "No approved property is available for operational access."
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
        ensure_active_hotel_subscription(db, user, approved_owned[0].id)
        return approved_owned[0]

    if role_norm in ("HOTEL_ADMIN_USER", "HOTEL_USER"):
        needs_assign = (
            bool(getattr(user, "needs_property_assignment", False))
            if get_schema_capabilities(db).has_option_a_user_cols
            else False
        )
        if needs_assign or user.property_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account requires a valid property assignment before accessing hotel resources.",
            )
        prop = db.scalar(select(Property).where(Property.id == user.property_id))
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Assigned property is unavailable.",
            )
        if requested_property_id is not None and requested_property_id != prop.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for requested property.",
            )
        ensure_active_hotel_subscription(db, user, prop.id)
        return prop

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access hotel resources.",
    )


def require_roles(*roles: str) -> Callable[[User], User]:
    """Dependency enforcing that the authenticated user holds one of the given roles."""
    allowed = {normalize_role(r) for r in roles}
    if allowed == {"SUPER_ADMIN"}:
        def _core_checker(
            session_ctx: tuple[User, AuthSession] = Depends(get_core_session),
        ) -> User:
            user = session_ctx[0]
            if normalize_role(user.role) != "SUPER_ADMIN":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have permission to perform this action.",
                )
            return user

        return _core_checker

    if allowed.issubset({"HOTEL_OWNER", "HOTEL_ADMIN_USER"}):
        def _hotel_checker(
            session_ctx: tuple[User, AuthSession] = Depends(get_hotel_owner_session),
        ) -> User:
            user = session_ctx[0]
            if normalize_role(user.role) not in allowed:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have permission to perform this action.",
                )
            return user

        return _hotel_checker

    def _checker(user: User = Depends(get_current_user)) -> User:
        if normalize_role(user.role) not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return user

    return _checker


def require_permission(permission: str) -> Callable[[User], User]:
    """Dependency enforcing that the authenticated user holds the specified permission."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        from app.models import SuperAdminUser

        if isinstance(user, SuperAdminUser) and str(user.role or "").upper() == "SUPER_ADMIN":
            return user
        effective = set(get_effective_permissions(user))
        if isinstance(user, SuperAdminUser):
            _HOTEL_TO_PLATFORM_PERM = {
                "update_rooms": ("rooms.view", "rooms.edit"),
                "update_rates": ("rates.view", "rates.edit", "rooms.view", "rooms.edit"),
                "bulk_update": ("rooms.edit", "rates.edit"),
                "live_bookings": ("bookings.view", "reservations.view"),
                "create_reservation": ("reservations.edit", "bookings.view"),
                "settings": ("settings.view", "settings.edit", "settings.manage"),
            }
            if permission in effective or any(p in effective for p in _HOTEL_TO_PLATFORM_PERM.get(permission, ())):
                return user
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        if permission not in effective:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return user

    return _checker


def require_external_api_token(request: Request) -> None:
    """Authenticate external API integrations via X-API-Key or Authorization: Bearer <token>."""
    expected = settings.external_api_token.strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="External API token authentication is not configured.",
        )

    provided = request.headers.get("X-API-Key", "").strip()
    if not provided:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            provided = auth_header[7:].strip()

    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing external API token.",
        )
