"""Isolated authentication endpoints for Hotel Sub-Users (/api/hotel-staff-auth/*)."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import HotelAuthSession, HotelRole, HotelSubUser, Property
from app.security import (
    check_login_rate_limit,
    clear_login_attempts,
    hash_password,
    record_failed_login,
    validate_password_strength,
    verify_password,
)
from app.services.sub_users import (
    HOTEL_STAFF_REFRESH_COOKIE_NAME,
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    clear_scoped_session_cookie,
    compute_hotel_effective_permissions,
    create_hotel_staff_session_pair,
    decode_and_validate_hotel_staff_session,
    get_current_hotel_staff_context,
    record_sub_user_audit,
    rotate_hotel_staff_session_refresh,
    set_scoped_session_cookie,
)

router = APIRouter(prefix="/api/hotel-staff-auth", tags=["Hotel Sub-User Auth"])


class HotelStaffLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class HotelStaffChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


def _serialize_hotel_staff(
    sub_user: HotelSubUser, role: HotelRole, prop: Property, permissions: list[str]
) -> dict[str, Any]:
    return {
        "id": sub_user.id,
        "property_id": prop.id,
        "property_name": prop.name,
        "property_city": prop.city,
        "full_name": sub_user.full_name,
        "username": sub_user.username,
        "email": sub_user.email,
        "phone_number": sub_user.phone_number,
        "account_status": sub_user.account_status,
        "role": {
            "id": role.id,
            "name": role.name,
            "slug": role.slug,
            "is_active": bool(role.is_active),
        },
        "permissions": permissions,
        "user_type": "hotel_sub_user",
    }


@router.post("/login")
def hotel_staff_login(
    payload: HotelStaffLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    identifier = payload.identifier.strip().lower()
    rate_id = f"hotel_staff:{identifier}"
    check_login_rate_limit(request, rate_id)

    sub_user = db.scalar(
        select(HotelSubUser)
        .options(selectinload(HotelSubUser.role))
        .where(
            or_(
                HotelSubUser.email == identifier,
                HotelSubUser.username == identifier,
            )
        )
    )
    if sub_user is None or not verify_password(payload.password, sub_user.password_hash):
        record_failed_login(request, rate_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    if sub_user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Your Hotel Staff account is pending Hotel Owner activation."
                if sub_user.account_status == "pending"
                else f"Account is {sub_user.account_status}."
            ),
        )

    if sub_user.role is None or not sub_user.role.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your assigned hotel role is inactive.",
        )

    prop = db.get(Property, sub_user.property_id)
    if prop is None or sub_user.role.property_id != prop.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assigned property is unavailable.",
        )

    clear_login_attempts(request, rate_id)
    token, max_age, refresh_token, refresh_max_age = create_hotel_staff_session_pair(
        db, sub_user, remember_me=payload.remember_me
    )
    set_scoped_session_cookie(response, request, HOTEL_STAFF_SESSION_COOKIE_NAME, token, max_age)
    set_scoped_session_cookie(
        response, request, HOTEL_STAFF_REFRESH_COOKIE_NAME, refresh_token, refresh_max_age
    )
    perms = compute_hotel_effective_permissions(db, sub_user.id, sub_user.role_id)

    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_sub_user",
        actor_id=sub_user.id,
        actor_identifier=sub_user.email,
        action="hotel_sub_user.login",
        target_type="hotel_sub_user",
        target_id=sub_user.id,
        request=request,
    )
    db.commit()

    return {
        "user": _serialize_hotel_staff(sub_user, sub_user.role, prop, perms),
        "message": "Signed in to Hotel Staff portal.",
    }


@router.get("/me")
def hotel_staff_me(
    ctx: tuple[HotelSubUser, HotelRole, Property, HotelAuthSession, list[str]] = Depends(
        get_current_hotel_staff_context
    ),
) -> dict[str, Any]:
    sub_user, role, prop, _sess, perms = ctx
    return {"user": _serialize_hotel_staff(sub_user, role, prop, perms)}


@router.post("/refresh")
def hotel_staff_refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    refresh_token = request.cookies.get(HOTEL_STAFF_REFRESH_COOKIE_NAME)
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hotel Staff refresh token missing.",
        )
    access_token, access_max_age, new_refresh, refresh_max_age = rotate_hotel_staff_session_refresh(
        db, refresh_token
    )
    set_scoped_session_cookie(
        response, request, HOTEL_STAFF_SESSION_COOKIE_NAME, access_token, access_max_age
    )
    set_scoped_session_cookie(
        response, request, HOTEL_STAFF_REFRESH_COOKIE_NAME, new_refresh, refresh_max_age
    )
    response.headers["Cache-Control"] = "no-store"
    return {"message": "Hotel Staff session refreshed."}


@router.post("/logout")
def hotel_staff_logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token = request.cookies.get(HOTEL_STAFF_SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()

    if token:
        try:
            sub_user, _role, prop, session_row, _perms = decode_and_validate_hotel_staff_session(
                token, db
            )
            session_row.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
            record_sub_user_audit(
                db,
                system_scope="hotel",
                property_id=prop.id,
                actor_type="hotel_sub_user",
                actor_id=sub_user.id,
                actor_identifier=sub_user.email,
                action="hotel_sub_user.logout",
                target_type="hotel_sub_user",
                target_id=sub_user.id,
                request=request,
            )
            db.commit()
        except HTTPException:
            pass

    clear_scoped_session_cookie(response, request, HOTEL_STAFF_SESSION_COOKIE_NAME)
    clear_scoped_session_cookie(response, request, HOTEL_STAFF_REFRESH_COOKIE_NAME)
    return {"message": "Signed out from Hotel Staff portal."}


@router.post("/change-password")
def hotel_staff_change_password(
    payload: HotelStaffChangePasswordRequest,
    request: Request,
    ctx: tuple[HotelSubUser, HotelRole, Property, HotelAuthSession, list[str]] = Depends(
        get_current_hotel_staff_context
    ),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    sub_user, _role, prop, session_row, _perms = ctx
    if not verify_password(payload.current_password, sub_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )
    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    sub_user.password_hash = hash_password(payload.new_password)
    from app.models import AuthSession, User

    if isinstance(sub_user, User):
        db.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == sub_user.id,
                AuthSession.session_scope == "hotel_sub_user",
                AuthSession.revoked_at.is_(None),
                AuthSession.jti != session_row.jti,
            )
            .values(revoked_at=now_naive)
        )
    else:
        db.execute(
            update(HotelAuthSession)
            .where(
                HotelAuthSession.sub_user_id == sub_user.id,
                HotelAuthSession.revoked_at.is_(None),
                HotelAuthSession.jti != session_row.jti,
            )
            .values(revoked_at=now_naive)
        )
    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_sub_user",
        actor_id=sub_user.id,
        actor_identifier=sub_user.email,
        action="hotel_sub_user.change_password",
        target_type="hotel_sub_user",
        target_id=sub_user.id,
        request=request,
    )
    db.commit()
    return {"message": "Password updated successfully."}
