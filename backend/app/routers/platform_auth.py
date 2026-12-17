"""Isolated authentication endpoints for Platform Sub-Users (/api/platform-auth/*)."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import PlatformAuthSession, PlatformRole, PlatformSubUser
from app.security import (
    check_login_rate_limit,
    clear_login_attempts,
    hash_password,
    record_failed_login,
    validate_password_strength,
    verify_password,
)
from app.services.sub_users import (
    PLATFORM_REFRESH_COOKIE_NAME,
    PLATFORM_SESSION_COOKIE_NAME,
    clear_scoped_session_cookie,
    compute_platform_effective_permissions,
    create_platform_session_pair,
    decode_and_validate_platform_session,
    get_current_platform_context,
    record_sub_user_audit,
    rotate_platform_session_refresh,
    set_scoped_session_cookie,
)

router = APIRouter(prefix="/api/platform-auth", tags=["Platform Sub-User Auth"])


class PlatformLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class PlatformChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


def _serialize_platform_sub_user(
    sub_user: PlatformSubUser, role: PlatformRole, permissions: list[str]
) -> dict[str, Any]:
    return {
        "id": sub_user.id,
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
        "user_type": "platform_sub_user",
    }


@router.post("/login")
def platform_login(
    payload: PlatformLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    identifier = payload.identifier.strip().lower()
    rate_id = f"platform:{identifier}"
    check_login_rate_limit(request, rate_id)

    sub_user = db.scalar(
        select(PlatformSubUser)
        .options(selectinload(PlatformSubUser.role))
        .where(
            or_(
                PlatformSubUser.email == identifier,
                PlatformSubUser.username == identifier,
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
                "Your Platform Sub-User account is pending Super Admin activation."
                if sub_user.account_status == "pending"
                else f"Account is {sub_user.account_status}."
            ),
        )

    if sub_user.role is None or not sub_user.role.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your assigned platform role is inactive.",
        )

    clear_login_attempts(request, rate_id)
    token, max_age, refresh_token, refresh_max_age = create_platform_session_pair(
        db, sub_user, remember_me=payload.remember_me
    )
    set_scoped_session_cookie(response, request, PLATFORM_SESSION_COOKIE_NAME, token, max_age)
    set_scoped_session_cookie(
        response, request, PLATFORM_REFRESH_COOKIE_NAME, refresh_token, refresh_max_age
    )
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

    return {
        "user": _serialize_platform_sub_user(sub_user, sub_user.role, perms),
        "message": "Signed in to Platform Sub-User portal.",
    }


@router.get("/me")
def platform_me(
    ctx: tuple[PlatformSubUser, PlatformRole, PlatformAuthSession, list[str]] = Depends(
        get_current_platform_context
    ),
) -> dict[str, Any]:
    sub_user, role, _sess, perms = ctx
    return {"user": _serialize_platform_sub_user(sub_user, role, perms)}


@router.post("/refresh")
def platform_refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    refresh_token = request.cookies.get(PLATFORM_REFRESH_COOKIE_NAME)
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Platform refresh token missing.",
        )
    access_token, access_max_age, new_refresh, refresh_max_age = rotate_platform_session_refresh(
        db, refresh_token
    )
    set_scoped_session_cookie(
        response, request, PLATFORM_SESSION_COOKIE_NAME, access_token, access_max_age
    )
    set_scoped_session_cookie(
        response, request, PLATFORM_REFRESH_COOKIE_NAME, new_refresh, refresh_max_age
    )
    response.headers["Cache-Control"] = "no-store"
    return {"message": "Platform session refreshed."}


@router.post("/logout")
def platform_logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token = request.cookies.get(PLATFORM_SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()

    if token:
        try:
            sub_user, _role, session_row, _perms = decode_and_validate_platform_session(token, db)
            session_row.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
            record_sub_user_audit(
                db,
                system_scope="platform",
                actor_type="platform_sub_user",
                actor_id=sub_user.id,
                actor_identifier=sub_user.email,
                action="platform_sub_user.logout",
                target_type="platform_sub_user",
                target_id=sub_user.id,
                request=request,
            )
            db.commit()
        except HTTPException:
            pass

    clear_scoped_session_cookie(response, request, PLATFORM_SESSION_COOKIE_NAME)
    clear_scoped_session_cookie(response, request, PLATFORM_REFRESH_COOKIE_NAME)
    return {"message": "Signed out from Platform Sub-User portal."}


@router.post("/change-password")
def platform_change_password(
    payload: PlatformChangePasswordRequest,
    request: Request,
    ctx: tuple[PlatformSubUser, PlatformRole, PlatformAuthSession, list[str]] = Depends(
        get_current_platform_context
    ),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    sub_user, _role, session_row, _perms = ctx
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
                AuthSession.session_scope == "platform_sub_user",
                AuthSession.revoked_at.is_(None),
                AuthSession.jti != session_row.jti,
            )
            .values(revoked_at=now_naive)
        )
    else:
        db.execute(
            update(PlatformAuthSession)
            .where(
                PlatformAuthSession.sub_user_id == sub_user.id,
                PlatformAuthSession.revoked_at.is_(None),
                PlatformAuthSession.jti != session_row.jti,
            )
            .values(revoked_at=now_naive)
        )
    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="platform_sub_user",
        actor_id=sub_user.id,
        actor_identifier=sub_user.email,
        action="platform_sub_user.change_password",
        target_type="platform_sub_user",
        target_id=sub_user.id,
        request=request,
    )
    db.commit()
    return {"message": "Password updated successfully."}
