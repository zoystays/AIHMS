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
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, get_schema_capabilities
from app.models import AuthSession, HotelOwnership, Property, User

SESSION_COOKIE_NAME = "aihms_session"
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
    if isinstance(user.permissions_json, list):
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


def create_access_session(
    db: Session,
    user: User,
    remember_me: bool = False,
) -> tuple[str, int | None]:
    """Issue a signed JWT and persist its session ID in auth_sessions for revocation support."""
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
        "sub": str(user.id),
        "jti": jti,
        "role": user.role,
        "iat": int(now_utc.timestamp()),
        "exp": int(exp_utc.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

    caps = get_schema_capabilities(db)
    if caps.has_session_scope:
        db.add(
            AuthSession(
                jti=jti,
                user_id=user.id,
                session_scope="core",
                expires_at=exp_utc.replace(tzinfo=None),
            )
        )
    else:
        from sqlalchemy import text

        db.execute(
            text(
                "INSERT INTO auth_sessions (jti, user_id, expires_at) "
                "VALUES (:jti, :user_id, :expires_at)"
            ),
            {"jti": jti, "user_id": user.id, "expires_at": exp_utc.replace(tzinfo=None)},
        )
    db.commit()
    return token, max_age


def extract_token_from_request(request: Request) -> str | None:
    """Read JWT from HttpOnly cookie first, or Authorization Bearer header."""
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip() or None
    return None


def decode_and_validate_session(token: str, db: Session) -> tuple[User, AuthSession]:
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

    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    row = db.execute(
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(AuthSession.jti == jti)
    ).first()
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or been logged out.",
        )
    session_row, user = row
    if get_schema_capabilities(db).has_session_scope and session_row.session_scope != "core":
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


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, AuthSession]:
    """FastAPI dependency returning (authenticated active User, AuthSession) or 401/403."""
    token = extract_token_from_request(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return decode_and_validate_session(token, db)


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
    if normalize_role(user.role) != "SUPER_ADMIN":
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
    if role_norm == "SUPER_ADMIN":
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
        return prop

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access hotel resources.",
    )


def require_roles(*roles: str) -> Callable[[User], User]:
    """Dependency enforcing that the authenticated user holds one of the given roles."""
    allowed = {normalize_role(r) for r in roles}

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
        if permission not in get_effective_permissions(user):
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
