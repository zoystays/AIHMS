"""Authentication, registration, password reset, session logout, and RBAC user management."""

from datetime import datetime, timedelta, timezone
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db, get_schema_capabilities
from app.models import (
    AuthSession,
    HotelOwnership,
    HotelRole,
    HotelSubUser,
    PasswordResetToken,
    PlatformRole,
    PlatformSubUser,
    Property,
    User,
)
from app.routers.hotel_staff_auth import _serialize_hotel_staff
from app.routers.platform_auth import _serialize_platform_sub_user
from app.schemas import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    AdminUsersListResponse,
    AuthChangePasswordRequest,
    AuthMessageResponse,
    AuthSessionResponse,
    AuthUserOut,
    ForgotPasswordRequest,
    HotelAccessContextOut,
    HotelOwnerResetPasswordRequest,
    LoginRequest,
    OwnedPropertySummary,
    RegisterRequest,
    ResetPasswordRequest,
    SetupStatusResponse,
    UnifiedLoginResponse,
)
from app.services.sub_users import (
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    PLATFORM_SESSION_COOKIE_NAME,
    compute_central_hotel_effective_permissions,
    compute_central_platform_effective_permissions,
    compute_hotel_effective_permissions,
    compute_platform_effective_permissions,
    create_central_hotel_staff_session,
    create_central_platform_session,
    create_hotel_staff_session,
    create_platform_session,
    record_sub_user_audit,
    set_scoped_session_cookie,
)
from app.security import (
    ALL_PERMISSIONS,
    HOTEL_ACCESS_COOKIE_NAME,
    ROLE_DEFAULT_PERMISSIONS,
    SESSION_COOKIE_NAME,
    check_login_rate_limit,
    clear_login_attempts,
    cookie_security_params,
    create_access_session,
    decode_and_validate_session,
    extract_token_from_request,
    get_active_hotel_access_property_id,
    get_current_session,
    get_current_user,
    get_effective_permissions,
    get_owner_properties,
    get_property_approval_status,
    hash_password,
    hash_reset_token,
    normalize_role,
    record_failed_login,
    require_roles,
    validate_password_strength,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _serialize_user(user: User, db: Session | None = None) -> AuthUserOut:
    email_val = (user.email or "").strip()
    fallback_username = email_val.split("@", 1)[0] if "@" in email_val else f"user_{user.id}"
    status_val = user.account_status if user.account_status in ("pending", "active", "suspended") else "active"
    role_val = normalize_role(user.role)
    caps = get_schema_capabilities(db) if db is not None else None
    owned_summaries: list[OwnedPropertySummary] = []
    if db is not None and role_val == "HOTEL_OWNER":
        ownership_primary: dict[int, bool] = {}
        if caps is not None and caps.has_hotel_ownerships:
            ownership_primary = {
                o.property_id: bool(o.is_primary)
                for o in db.scalars(
                    select(HotelOwnership).where(HotelOwnership.user_id == user.id, HotelOwnership.status == "active")
                )
            }
        for idx, prop in enumerate(get_owner_properties(db, user)):
            owned_summaries.append(
                OwnedPropertySummary(
                    property_id=prop.id,
                    property_name=prop.name,
                    city=prop.city or "",
                    slug=prop.slug or "",
                    is_primary=ownership_primary.get(prop.id, idx == 0),
                    approval_status=get_property_approval_status(db, prop),  # type: ignore[arg-type]
                    is_active=bool(prop.is_active),
                )
            )
    needs_assign = (
        bool(getattr(user, "needs_property_assignment", False))
        if (caps is not None and caps.has_option_a_user_cols)
        else False
    )
    return AuthUserOut(
        id=user.id,
        property_id=user.property_id,
        full_name=user.full_name,
        username=user.username or fallback_username,
        email=email_val,
        phone_number=user.phone_number or "",
        role=role_val,  # type: ignore[arg-type]
        permissions=get_effective_permissions(user),
        account_status=status_val,  # type: ignore[arg-type]
        must_change_password=bool(getattr(user, "must_change_password", False)),
        needs_property_assignment=needs_assign,
        owned_properties=owned_summaries,
        created_at=user.created_at,
    )


def _derive_unique_username(db: Session, email: str) -> str:
    local = re.sub(r"[^a-zA-Z0-9_.-]", "", email.split("@", 1)[0]).lower() or "user"
    base = local[:64]
    candidate = base
    suffix = 2
    while db.scalar(select(User.id).where(User.username == candidate)) is not None:
        candidate = f"{base}_{suffix}"[:80]
        suffix += 1
    return candidate


def _validate_email_or_422(email: str) -> str:
    cleaned = email.strip().lower()
    if not EMAIL_REGEX.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a valid email address.",
        )
    return cleaned


def _cookie_security_params(request: Request) -> tuple[bool, str]:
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


def _set_session_cookie(
    request: Request,
    response: Response,
    token: str,
    max_age: int | None,
) -> None:
    secure, samesite = _cookie_security_params(request)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite=samesite,  # type: ignore[arg-type]
        secure=secure,
        path="/",
    )


@router.get("/setup-status", response_model=SetupStatusResponse)
def get_setup_status(db: Session = Depends(get_db)) -> SetupStatusResponse:
    """Return whether initial active Super Admin setup is still required."""
    active_admin_count = db.scalar(
        select(func.count(User.id)).where(
            User.role.in_(("SUPER_ADMIN", "super_admin")), User.account_status == "active"
        )
    )
    return SetupStatusResponse(needs_setup=(active_admin_count or 0) == 0)


@router.post(
    "/setup-admin",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def setup_initial_admin(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """One-time initial Super Admin creation; permanently disabled once an admin exists."""
    active_admin_count = db.scalar(
        select(func.count(User.id)).where(
            User.role.in_(("SUPER_ADMIN", "super_admin")), User.account_status == "active"
        )
    )
    if (active_admin_count or 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial Super Admin setup is already completed.",
        )

    email_clean = _validate_email_or_422(payload.email)
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password and Confirm Password do not match.",
        )
    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    if db.scalar(select(User.id).where(User.email == email_clean)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    user = User(
        property_id=prop.id if prop else None,
        full_name=payload.full_name.strip(),
        username=_derive_unique_username(db, email_clean),
        email=email_clean,
        phone_number=payload.phone_number.strip(),
        password_hash=hash_password(payload.password),
        role="SUPER_ADMIN",
        permissions_json=ROLE_DEFAULT_PERMISSIONS["SUPER_ADMIN"],
        account_status="active",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token, max_age = create_access_session(db, user, remember_me=False)
    _set_session_cookie(request, response, token, max_age)
    response.headers["Cache-Control"] = "no-store"
    return AuthSessionResponse(
        message="Super Admin account created and logged in.",
        user=_serialize_user(user),
    )


@router.post("/register", response_model=AuthMessageResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Register a new user as pending staff requiring administrator approval."""
    email_clean = _validate_email_or_422(payload.email)
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password and Confirm Password do not match.",
        )
    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    if db.scalar(select(User.id).where(User.email == email_clean)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    user_kwargs: dict = {
        "property_id": prop.id if prop else None,
        "full_name": payload.full_name.strip(),
        "username": _derive_unique_username(db, email_clean),
        "email": email_clean,
        "phone_number": payload.phone_number.strip(),
        "password_hash": hash_password(payload.password),
        "role": "HOTEL_USER",
        "permissions_json": ROLE_DEFAULT_PERMISSIONS["HOTEL_USER"],
        "account_status": "pending",
    }
    if get_schema_capabilities(db).has_option_a_user_cols:
        user_kwargs["needs_property_assignment"] = prop is None
    user = User(**user_kwargs)
    try:
        db.add(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    return AuthMessageResponse(
        message="Registration submitted. An administrator must approve your account before you can sign in."
    )


@router.post("/login", response_model=UnifiedLoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UnifiedLoginResponse:
    """Authenticate Super Admin / User or Platform Sub-User and issue their scoped HttpOnly session cookie."""
    identifier = payload.identifier.strip().lower()
    check_login_rate_limit(request, identifier)

    user = db.scalar(
        select(User).where(
            or_(func.lower(User.email) == identifier, func.lower(User.username) == identifier)
        )
    )
    sub_user = db.scalar(
        select(PlatformSubUser)
        .options(selectinload(PlatformSubUser.role))
        .where(
            or_(
                func.lower(PlatformSubUser.email) == identifier,
                func.lower(PlatformSubUser.username) == identifier,
            )
        )
    )

    user_pw_ok = user is not None and verify_password(payload.password, user.password_hash)
    sub_pw_ok = sub_user is not None and verify_password(payload.password, sub_user.password_hash)

    if user_pw_ok and sub_pw_ok:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Account resolution is ambiguous. Please sign in with your unique email address.",
        )

    if not user_pw_ok and not sub_pw_ok:
        record_failed_login(request, identifier)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or password.",
        )

    if user_pw_ok:
        assert user is not None
        role_val = normalize_role(user.role)
        # Login Page 1 allowlist: SUPER_ADMIN and ADMIN only; reject hotel roles generically.
        if role_val not in ("SUPER_ADMIN", "ADMIN"):
            record_failed_login(request, identifier)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email/username or password.",
            )
        if user.account_status == "pending":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is pending administrator approval.",
            )
        if user.account_status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your account is {user.account_status}. Contact an administrator.",
            )

        if role_val == "ADMIN":
            platform_role = (
                db.get(PlatformRole, user.platform_role_id)
                if user.platform_role_id is not None
                else None
            )
            if platform_role is None or not platform_role.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your assigned platform role is inactive.",
                )
            clear_login_attempts(request, identifier)
            token, max_age = create_central_platform_session(
                db, user, remember_me=payload.remember_me
            )
            set_scoped_session_cookie(response, request, PLATFORM_SESSION_COOKIE_NAME, token, max_age)
            perms = compute_central_platform_effective_permissions(db, user.id, platform_role.id)
            record_sub_user_audit(
                db,
                system_scope="platform",
                actor_type="platform_sub_user",
                actor_id=user.id,
                actor_identifier=user.email,
                action="platform_sub_user.login",
                target_type="platform_sub_user",
                target_id=user.id,
                request=request,
            )
            db.commit()
            response.headers["Cache-Control"] = "no-store"
            return UnifiedLoginResponse(
                message="Signed in to Platform Sub-User portal.",
                account_type="platform_sub_user",
                redirect_to="/platform/dashboard",
                platform_user={
                    "id": user.id,
                    "user_type": "platform_sub_user",
                    "role_code": "ADMIN",
                    "full_name": user.full_name,
                    "username": user.username,
                    "email": user.email,
                    "phone_number": user.phone_number or "",
                    "account_status": user.account_status,
                    "role": {
                        "id": platform_role.id,
                        "name": platform_role.name,
                        "slug": platform_role.slug,
                        "is_active": platform_role.is_active,
                    },
                    "permissions": perms,
                    "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                    "created_at": user.created_at.isoformat() if user.created_at else None,
                },
            )

        clear_login_attempts(request, identifier)
        token, max_age = create_access_session(db, user, remember_me=payload.remember_me)
        _set_session_cookie(request, response, token, max_age)
        response.headers["Cache-Control"] = "no-store"
        return UnifiedLoginResponse(
            message="Login successful.",
            account_type="SUPER_ADMIN",
            redirect_to="/admin/dashboard",
            user=_serialize_user(user, db=db),
        )

    assert sub_user is not None
    if sub_user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Your account is pending administrator approval."
                if sub_user.account_status == "pending"
                else f"Your account is {sub_user.account_status}. Contact an administrator."
            ),
        )
    if sub_user.role is None or not sub_user.role.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your assigned platform role is inactive.",
        )

    clear_login_attempts(request, identifier)
    token, max_age = create_platform_session(db, sub_user, remember_me=payload.remember_me)
    set_scoped_session_cookie(response, request, PLATFORM_SESSION_COOKIE_NAME, token, max_age)
    perms = compute_platform_effective_permissions(db, sub_user.id, sub_user.role_id)

    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="platform_sub_user",
        actor_id=sub_user.id,
        actor_identifier=sub_user.email,
        action="platform_sub_user.login",
        target_type="platform_sub_user",
        target_id=sub_user.id,
        request=request,
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return UnifiedLoginResponse(
        message="Signed in to Platform Sub-User portal.",
        account_type="platform_sub_user",
        redirect_to="/platform/dashboard",
        platform_user=_serialize_platform_sub_user(sub_user, sub_user.role, perms),
    )


@router.get("/me", response_model=AuthSessionResponse)
def get_me(
    request: Request,
    response: Response,
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Return currently authenticated user profile, permissions, and active hotel access context."""
    user, session_row = session_ctx
    hotel_access: HotelAccessContextOut | None = None
    active_prop_id = get_active_hotel_access_property_id(request, user, session_row)
    if normalize_role(user.role) == "SUPER_ADMIN" and active_prop_id is not None:
        prop = db.scalar(select(Property).where(Property.id == active_prop_id))
        if prop is not None:
            hotel_access = HotelAccessContextOut(
                is_super_admin_hotel_mode=True,
                property_id=prop.id,
                property_name=prop.name,
                city=prop.city or "",
            )
        else:
            secure, samesite = cookie_security_params(request)
            response.delete_cookie(
                key=HOTEL_ACCESS_COOKIE_NAME,
                path="/",
                httponly=True,
                samesite=samesite,  # type: ignore[arg-type]
                secure=secure,
            )

    response.headers["Cache-Control"] = "no-store"
    return AuthSessionResponse(
        message="Authenticated",
        user=_serialize_user(user, db=db),
        hotel_access=hotel_access,
    )


@router.post("/hotel-owner/login", response_model=UnifiedLoginResponse)
def hotel_owner_login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UnifiedLoginResponse:
    """Authenticate active Hotel Owner or Hotel Staff accounts and issue their scoped HttpOnly session cookie."""
    identifier = payload.identifier.strip().lower()
    check_login_rate_limit(request, identifier)

    user = db.scalar(
        select(User).where(
            or_(func.lower(User.email) == identifier, func.lower(User.username) == identifier)
        )
    )
    staff_user = db.scalar(
        select(HotelSubUser)
        .options(selectinload(HotelSubUser.role))
        .where(
            or_(
                func.lower(HotelSubUser.email) == identifier,
                func.lower(HotelSubUser.username) == identifier,
            )
        )
    )

    user_pw_ok = user is not None and verify_password(payload.password, user.password_hash)
    staff_pw_ok = staff_user is not None and verify_password(payload.password, staff_user.password_hash)

    if user_pw_ok and staff_pw_ok:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Account resolution is ambiguous. Please sign in with your unique email address.",
        )

    if not user_pw_ok and not staff_pw_ok:
        record_failed_login(request, identifier)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or password.",
        )

    if user_pw_ok:
        assert user is not None
        role_val = normalize_role(user.role)
        # Login Page 2 allowlist: HOTEL_OWNER, HOTEL_ADMIN_USER, HOTEL_USER only.
        if role_val not in ("HOTEL_OWNER", "HOTEL_ADMIN_USER", "HOTEL_USER"):
            record_failed_login(request, identifier)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email/username or password.",
            )
        if user.account_status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your account is {user.account_status}. Contact an administrator.",
            )

        if role_val in ("HOTEL_ADMIN_USER", "HOTEL_USER"):
            needs_assign = (
                bool(getattr(user, "needs_property_assignment", False))
                if get_schema_capabilities(db).has_option_a_user_cols
                else False
            )
            if needs_assign or user.property_id is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This account requires a valid property assignment before signing in.",
                )
            prop = db.get(Property, user.property_id)
            if prop is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Assigned property is unavailable.",
                )

        if role_val == "HOTEL_USER":
            assert user.property_id is not None
            prop = db.get(Property, user.property_id)
            assert prop is not None
            if user.hotel_role_id is not None:
                h_role = db.get(HotelRole, user.hotel_role_id)
                if h_role is None or not h_role.is_active or h_role.property_id != prop.id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Your assigned hotel role is inactive.",
                    )
            else:
                h_role = HotelRole(
                    id=0,
                    property_id=prop.id,
                    name="Hotel Staff",
                    slug="hotel-staff",
                    is_active=True,
                    created_by_user_id=user.id,
                )
            clear_login_attempts(request, identifier)
            token, max_age = create_central_hotel_staff_session(
                db, user, prop.id, remember_me=payload.remember_me
            )
            set_scoped_session_cookie(response, request, HOTEL_STAFF_SESSION_COOKIE_NAME, token, max_age)
            perms = compute_central_hotel_effective_permissions(db, user.id, user.hotel_role_id)
            record_sub_user_audit(
                db,
                system_scope="hotel",
                property_id=prop.id,
                actor_type="hotel_sub_user",
                actor_id=user.id,
                actor_identifier=user.email,
                action="hotel_sub_user.login",
                target_type="hotel_sub_user",
                target_id=user.id,
                request=request,
            )
            db.commit()
            response.headers["Cache-Control"] = "no-store"
            return UnifiedLoginResponse(
                message="Signed in to Hotel Staff portal.",
                account_type="hotel_sub_user",
                redirect_to="/hotel/staff/dashboard",
                hotel_staff_user={
                    "id": user.id,
                    "user_type": "hotel_sub_user",
                    "role_code": "HOTEL_USER",
                    "property_id": prop.id,
                    "property": {
                        "id": prop.id,
                        "name": prop.name,
                        "city": prop.city or "",
                        "slug": prop.slug or "",
                    },
                    "full_name": user.full_name,
                    "username": user.username,
                    "email": user.email,
                    "phone_number": user.phone_number or "",
                    "account_status": user.account_status,
                    "role": {
                        "id": h_role.id,
                        "name": h_role.name,
                        "slug": h_role.slug,
                        "is_active": h_role.is_active,
                    },
                    "permissions": perms,
                    "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                    "created_at": user.created_at.isoformat() if user.created_at else None,
                },
            )

        clear_login_attempts(request, identifier)
        token, max_age = create_access_session(db, user, remember_me=payload.remember_me)
        _set_session_cookie(request, response, token, max_age)
        response.headers["Cache-Control"] = "no-store"
        redirect_to = "/hotel/dashboard"
        return UnifiedLoginResponse(
            message="Hotel login successful.",
            account_type=role_val,  # type: ignore[arg-type]
            redirect_to=redirect_to,
            user=_serialize_user(user, db=db),
        )

    assert staff_user is not None
    if staff_user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Your Hotel Staff account is pending Hotel Owner activation."
                if staff_user.account_status == "pending"
                else f"Your account is {staff_user.account_status}. Contact an administrator."
            ),
        )
    if staff_user.role is None or not staff_user.role.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your assigned hotel role is inactive.",
        )

    prop = db.get(Property, staff_user.property_id)
    if prop is None or staff_user.role.property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assigned property is unavailable.",
        )

    clear_login_attempts(request, identifier)
    token, max_age = create_hotel_staff_session(db, staff_user, remember_me=payload.remember_me)
    set_scoped_session_cookie(response, request, HOTEL_STAFF_SESSION_COOKIE_NAME, token, max_age)
    perms = compute_hotel_effective_permissions(db, staff_user.id, staff_user.role_id)

    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_sub_user",
        actor_id=staff_user.id,
        actor_identifier=staff_user.email,
        action="hotel_sub_user.login",
        target_type="hotel_sub_user",
        target_id=staff_user.id,
        request=request,
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return UnifiedLoginResponse(
        message="Signed in to Hotel Staff portal.",
        account_type="hotel_sub_user",
        redirect_to="/hotel/staff/dashboard",
        hotel_staff_user=_serialize_hotel_staff(staff_user, staff_user.role, prop, perms),
    )


@router.get("/hotel-owner/me", response_model=AuthSessionResponse)
def get_hotel_owner_me(
    response: Response,
    user: User = Depends(require_roles("HOTEL_OWNER", "HOTEL_ADMIN_USER")),
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Return authenticated Hotel Owner or Hotel Admin profile, rejecting all other roles."""
    response.headers["Cache-Control"] = "no-store"
    return AuthSessionResponse(
        message="Authenticated",
        user=_serialize_user(user, db=db),
    )


@router.post("/logout", response_model=AuthMessageResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Revoke server-side session in MySQL and clear the HttpOnly session cookie."""
    token = extract_token_from_request(request)
    if token:
        try:
            _, session_row = decode_and_validate_session(token, db)
            session_row.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
        except HTTPException:
            pass

    secure, samesite = _cookie_security_params(request)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite=samesite,  # type: ignore[arg-type]
        secure=secure,
    )
    response.delete_cookie(
        key=HOTEL_ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite=samesite,  # type: ignore[arg-type]
        secure=secure,
    )
    response.headers["Cache-Control"] = "no-store"
    return AuthMessageResponse(message="Logged out successfully.")


@router.post("/forgot-password", response_model=AuthMessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Create a short-lived hashed reset token if active user exists without revealing account status."""
    email_clean = _validate_email_or_422(payload.email)
    user = db.scalar(select(User).where(func.lower(User.email) == email_clean))

    if user is not None and user.account_status == "active":
        raw_token = secrets.token_urlsafe(32)
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_reset_token(raw_token),
                expires_at=now_naive + timedelta(minutes=15),
            )
        )
        db.commit()

    return AuthMessageResponse(
        message=(
            "If an active account matches that email, a password reset request has been created. "
            "Configure SMTP email delivery in production to send reset tokens automatically."
        )
    )


@router.post("/reset-password", response_model=AuthMessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Verify single-use reset token, update Argon2 password hash, and revoke active sessions."""
    if payload.new_password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password and confirm password do not match.",
        )
    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    token_hash = hash_reset_token(payload.token.strip())
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    reset_row = db.scalar(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now_naive,
        )
        .with_for_update()
    )
    if reset_row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    user = db.scalar(select(User).where(User.id == reset_row.user_id).with_for_update())
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    reset_row.used_at = now_naive

    active_sessions = list(
        db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
            )
        )
    )
    for sess in active_sessions:
        sess.revoked_at = now_naive

    db.commit()
    return AuthMessageResponse(message="Password has been reset successfully. Please log in.")


@router.post("/change-password", response_model=AuthMessageResponse)
def auth_change_password(
    payload: AuthChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Change password for the currently logged-in user and revoke older sessions."""
    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password and confirm password do not match.",
        )
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Current password is incorrect.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be different from your current password.",
        )
    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    current_token = extract_token_from_request(request)
    current_jti = None
    if current_token:
        try:
            _, current_sess = decode_and_validate_session(current_token, db)
            current_jti = current_sess.jti
        except HTTPException:
            pass

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    other_sessions = list(
        db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
            )
        )
    )
    for sess in other_sessions:
        if sess.jti != current_jti:
            sess.revoked_at = now_naive

    db.commit()
    return AuthMessageResponse(message="Password successfully changed.")


@router.post("/hotel-owner/change-password", response_model=AuthMessageResponse)
def hotel_owner_reset_password_with_old(
    payload: HotelOwnerResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Verify Hotel Owner old password, enforce policy, update Argon2 hash, and revoke sessions."""
    identifier = payload.identifier.strip().lower()
    check_login_rate_limit(request, identifier)

    user = db.scalar(
        select(User).where(
            or_(func.lower(User.email) == identifier, func.lower(User.username) == identifier)
        )
    )
    if (
        user is None
        or normalize_role(user.role) != "HOTEL_OWNER"
        or not verify_password(payload.current_password, user.password_hash)
    ):
        record_failed_login(request, identifier)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or current password.",
        )
    if user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Your account is {user.account_status}. Contact an administrator.",
        )
    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password and confirm password do not match.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be different from your current password.",
        )
    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    clear_login_attempts(request, identifier)
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    for sess in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
        sess.revoked_at = now_naive

    db.commit()
    return AuthMessageResponse(
        message="Password changed successfully. Please sign in with your new password."
    )


@router.get("/users", response_model=AdminUsersListResponse)
def list_users(
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> AdminUsersListResponse:
    """List all registered users for Super Admin approval and RBAC management."""
    rows = list(db.scalars(select(User).order_by(User.created_at.desc(), User.id.desc())))
    return AdminUsersListResponse(users=[_serialize_user(u) for u in rows])


@router.post("/users", response_model=AuthUserOut, status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminCreateUserRequest,
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> AuthUserOut:
    """Super Admin creates a user with explicit role, permissions, and status."""
    email_clean = _validate_email_or_422(payload.email)
    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)
    if db.scalar(select(User.id).where(User.email == email_clean)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role_norm = normalize_role(payload.role)
    assigned_property_id: int | None = None
    if payload.property_id is not None:
        prop = db.scalar(select(Property).where(Property.id == payload.property_id))
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Requested property not found.",
            )
        assigned_property_id = prop.id
    elif role_norm == "HOTEL_OWNER":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="property_id is required when creating a HOTEL_OWNER account.",
        )

    perms = (
        [p for p in payload.permissions if p in ALL_PERMISSIONS]
        if payload.permissions is not None
        else ROLE_DEFAULT_PERMISSIONS[role_norm]
    )
    caps = get_schema_capabilities(db)
    user_kwargs: dict = {
        "property_id": assigned_property_id,
        "full_name": payload.full_name.strip(),
        "username": _derive_unique_username(db, email_clean),
        "email": email_clean,
        "phone_number": payload.phone_number.strip(),
        "password_hash": hash_password(payload.password),
        "role": role_norm,
        "permissions_json": perms,
        "account_status": payload.account_status,
    }
    if caps.has_option_a_user_cols:
        user_kwargs["needs_property_assignment"] = (
            role_norm in ("HOTEL_ADMIN_USER", "HOTEL_USER") and assigned_property_id is None
        )
    user = User(**user_kwargs)
    db.add(user)
    db.flush()
    if role_norm == "HOTEL_OWNER" and assigned_property_id is not None and caps.has_hotel_ownerships:
        db.add(
            HotelOwnership(
                user_id=user.id,
                property_id=assigned_property_id,
                is_primary=True,
                status="active",
                created_by_user_id=_admin.id,
            )
        )
    db.commit()
    db.refresh(user)
    return _serialize_user(user, db=db)


@router.patch("/users/{user_id}", response_model=AuthUserOut)
def admin_update_user(
    user_id: int,
    payload: AdminUpdateUserRequest,
    admin: User = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> AuthUserOut:
    """Super Admin approves, suspends, or updates role and permissions of a user."""
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if target.id == admin.id and payload.account_status and payload.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Super Admin cannot suspend or deactivate their own active account.",
        )
    if target.id == admin.id and payload.role and normalize_role(payload.role) != "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Super Admin cannot downgrade their own role.",
        )

    if payload.role is not None:
        role_norm = normalize_role(payload.role)
        target.role = role_norm
        if payload.permissions is None:
            target.permissions_json = ROLE_DEFAULT_PERMISSIONS[role_norm]
    if payload.property_id is not None:
        prop = db.scalar(select(Property).where(Property.id == payload.property_id))
        if prop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Requested property not found.",
            )
        target.property_id = prop.id
        caps = get_schema_capabilities(db)
        if caps.has_option_a_user_cols:
            target.needs_property_assignment = False
        if normalize_role(target.role) == "HOTEL_OWNER" and caps.has_hotel_ownerships:
            existing_own = db.scalar(
                select(HotelOwnership).where(
                    HotelOwnership.user_id == target.id,
                    HotelOwnership.property_id == prop.id,
                )
            )
            if existing_own is None:
                db.add(
                    HotelOwnership(
                        user_id=target.id,
                        property_id=prop.id,
                        is_primary=False,
                        status="active",
                        created_by_user_id=admin.id,
                    )
                )
    if payload.permissions is not None:
        target.permissions_json = [p for p in payload.permissions if p in ALL_PERMISSIONS]
    if payload.account_status is not None:
        target.account_status = payload.account_status
        if payload.account_status != "active":
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            for sess in db.scalars(
                select(AuthSession).where(
                    AuthSession.user_id == target.id,
                    AuthSession.revoked_at.is_(None),
                )
            ):
                sess.revoked_at = now_naive

    db.commit()
    db.refresh(target)
    return _serialize_user(target, db=db)
