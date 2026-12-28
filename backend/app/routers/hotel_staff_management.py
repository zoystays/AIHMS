"""Strictly Hotel Owner-only management APIs for property-scoped Hotel Roles & Sub-Users."""

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    HotelAuthSession,
    HotelRole,
    HotelRolePermission,
    HotelSubUser,
    HotelUserPermission,
    Property,
    SubUserAuditLog,
    User,
)
from app.security import hash_password, validate_password_strength
from app.services.sub_users import (
    compute_hotel_effective_permissions,
    ensure_hotel_permissions_seeded,
    get_strict_hotel_owner_property,
    record_sub_user_audit,
    slugify_role_name,
)

def _actor_meta(owner):
    if owner.__class__.__name__ == 'SuperAdminUser':
        return 'super_admin', getattr(owner, 'legacy_user_id', None)
    return 'hotel_owner', owner.id


router = APIRouter(
    prefix="/api/hotel-owner",
    tags=["Hotel Owner Staff Management"],
)


class HotelRoleCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    description: str = Field(default="", max_length=255)
    permission_codes: list[str] = Field(default_factory=list)
    is_active: bool = True


class HotelRoleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)
    permission_codes: list[str] | None = None
    is_active: bool | None = None


class HotelSubUserCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=5, max_length=160)
    phone_number: str = Field(default="", max_length=40)
    designation: str = Field(default="", max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role_id: int
    grants: list[str] = Field(default_factory=list)
    revokes: list[str] = Field(default_factory=list)


class HotelSubUserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone_number: str | None = Field(default=None, max_length=40)
    designation: str | None = Field(default=None, max_length=120)
    role_id: int | None = None
    account_status: Literal["pending", "active", "inactive", "suspended"] | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    grants: list[str] | None = None
    revokes: list[str] | None = None


def _get_staff_fernet():
    import os
    from pathlib import Path
    from cryptography.fernet import Fernet
    from dotenv import load_dotenv

    raw_key = os.getenv("STAFF_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        env_path = Path(__file__).resolve().parents[2] / ".env"
        if env_path.is_file():
            load_dotenv(env_path, override=False)
            raw_key = os.getenv("STAFF_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="STAFF_ENCRYPTION_KEY is not configured.",
        )
    try:
        return Fernet(raw_key.encode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="STAFF_ENCRYPTION_KEY is invalid.",
        ) from exc


def _encrypt_staff_password(plain: str) -> str:
    return _get_staff_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def _decrypt_staff_password(enc: str | None) -> str | None:
    if not enc:
        return None
    from cryptography.fernet import InvalidToken

    try:
        return _get_staff_fernet().decrypt(enc.encode("utf-8")).decode("utf-8")
    except (InvalidToken, HTTPException):
        return None


def _serialize_role(role: HotelRole) -> dict[str, Any]:
    codes = sorted(
        {rp.permission.code for rp in (role.role_permissions or []) if rp.permission is not None}
    )
    return {
        "id": role.id,
        "property_id": role.property_id,
        "name": role.name,
        "slug": role.slug,
        "description": role.description,
        "is_active": bool(role.is_active),
        "permission_codes": codes,
        "created_at": role.created_at.isoformat() if role.created_at else "",
    }


def _serialize_staff(db: Session, u: HotelSubUser) -> dict[str, Any]:
    grants = sorted(
        {
            up.permission.code
            for up in (u.user_permissions or [])
            if up.effect == "grant" and up.permission is not None
        }
    )
    revokes = sorted(
        {
            up.permission.code
            for up in (u.user_permissions or [])
            if up.effect == "revoke" and up.permission is not None
        }
    )
    effective = compute_hotel_effective_permissions(db, u.id, u.role_id)
    return {
        "id": u.id,
        "property_id": u.property_id,
        "full_name": u.full_name,
        "username": u.username,
        "email": u.email,
        "phone_number": u.phone_number,
        "designation": getattr(u, "designation", "") or "",
        "display_password": _decrypt_staff_password(getattr(u, "password_encrypted", None)),
        "account_status": u.account_status,
        "role_id": u.role_id,
        "role_name": u.role.name if u.role else "",
        "role_is_active": bool(u.role.is_active) if u.role else False,
        "grants": grants,
        "revokes": revokes,
        "effective_permissions": effective,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else "",
    }


def _validate_hotel_permission_codes(db: Session, codes: list[str]) -> dict[str, int]:
    catalog = ensure_hotel_permissions_seeded(db)
    resolved: dict[str, int] = {}
    for code in codes:
        perm = catalog.get(code)
        if perm is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown or disallowed hotel permission: '{code}'.",
            )
        resolved[code] = perm.id
    return resolved


@router.get("/permissions")
def list_hotel_permissions(
    _ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    catalog = ensure_hotel_permissions_seeded(db)
    db.commit()
    return {
        "permissions": [
            {
                "id": p.id,
                "code": p.code,
                "module": p.module,
                "action": p.action,
                "label": p.label,
                "description": p.description,
            }
            for p in catalog.values()
        ]
    }


@router.get("/roles")
def list_hotel_roles(
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _owner, prop = ctx
    ensure_hotel_permissions_seeded(db)
    roles = list(
        db.scalars(
            select(HotelRole)
            .where(HotelRole.property_id == prop.id)
            .options(selectinload(HotelRole.role_permissions).selectinload(HotelRolePermission.permission))
            .order_by(HotelRole.id.asc())
        )
    )
    return {"roles": [_serialize_role(r) for r in roles]}


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def create_hotel_role(
    payload: HotelRoleCreateRequest,
    request: Request,
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    owner, prop = ctx
    perm_map = _validate_hotel_permission_codes(db, payload.permission_codes)
    base_slug = slugify_role_name(payload.name)
    slug = base_slug
    idx = 2
    while (
        db.scalar(
            select(HotelRole.id).where(HotelRole.property_id == prop.id, HotelRole.slug == slug)
        )
        is not None
    ):
        slug = f"{base_slug}-{idx}"
        idx += 1

    role = HotelRole(
        property_id=prop.id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        is_active=payload.is_active,
        created_by_user_id=_actor_meta(owner)[1],
    )
    db.add(role)
    db.flush()

    for perm_id in set(perm_map.values()):
        db.add(HotelRolePermission(role_id=role.id, permission_id=perm_id))

    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_owner",
        actor_id=owner.id,
        actor_identifier=owner.email,
        action="hotel_role.create",
        target_type="hotel_role",
        target_id=role.id,
        details={"name": role.name, "permissions": sorted(perm_map.keys())},
        request=request,
    )
    db.commit()
    role = db.scalar(
        select(HotelRole)
        .options(selectinload(HotelRole.role_permissions).selectinload(HotelRolePermission.permission))
        .where(HotelRole.id == role.id)
    )
    return {"role": _serialize_role(role)}


@router.put("/roles/{role_id}")
def update_hotel_role(
    role_id: int,
    payload: HotelRoleUpdateRequest,
    request: Request,
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    owner, prop = ctx
    role = db.scalar(
        select(HotelRole)
        .options(selectinload(HotelRole.role_permissions).selectinload(HotelRolePermission.permission))
        .where(HotelRole.id == role_id, HotelRole.property_id == prop.id)
    )
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel role not found.")

    if payload.name is not None:
        role.name = payload.name.strip()
    if payload.description is not None:
        role.description = payload.description.strip()
    if payload.is_active is not None:
        role.is_active = payload.is_active
        if not payload.is_active:
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            sub_ids = list(
                db.scalars(
                    select(HotelSubUser.id).where(
                        HotelSubUser.role_id == role.id, HotelSubUser.property_id == prop.id
                    )
                )
            )
            if sub_ids:
                db.execute(
                    update(HotelAuthSession)
                    .where(
                        HotelAuthSession.sub_user_id.in_(sub_ids),
                        HotelAuthSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=now_naive)
                )

    if payload.permission_codes is not None:
        perm_map = _validate_hotel_permission_codes(db, payload.permission_codes)
        role.role_permissions.clear()
        db.flush()
        for perm_id in set(perm_map.values()):
            db.add(HotelRolePermission(role_id=role.id, permission_id=perm_id))

    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_owner",
        actor_id=owner.id,
        actor_identifier=owner.email,
        action="hotel_role.update",
        target_type="hotel_role",
        target_id=role.id,
        details={"is_active": role.is_active, "permissions": payload.permission_codes},
        request=request,
    )
    db.commit()
    role = db.scalar(
        select(HotelRole)
        .options(selectinload(HotelRole.role_permissions).selectinload(HotelRolePermission.permission))
        .where(HotelRole.id == role.id)
    )
    return {"role": _serialize_role(role)}


@router.delete("/roles/{role_id}")
def delete_hotel_role(
    role_id: int,
    request: Request,
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    owner, prop = ctx
    role = db.scalar(
        select(HotelRole).where(HotelRole.id == role_id, HotelRole.property_id == prop.id)
    )
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel role not found.")
    assigned = (
        db.scalar(
            select(func.count(HotelSubUser.id)).where(
                HotelSubUser.role_id == role_id, HotelSubUser.property_id == prop.id
            )
        )
        or 0
    )
    if assigned > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete role while hotel staff are assigned to it.",
        )
    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_owner",
        actor_id=owner.id,
        actor_identifier=owner.email,
        action="hotel_role.delete",
        target_type="hotel_role",
        target_id=role.id,
        details={"name": role.name},
        request=request,
    )
    db.delete(role)
    db.commit()
    return {"message": "Hotel role deleted."}


@router.get("/staff")
def list_hotel_staff(
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _owner, prop = ctx
    ensure_hotel_permissions_seeded(db)
    rows = list(
        db.scalars(
            select(HotelSubUser)
            .where(HotelSubUser.property_id == prop.id)
            .options(
                selectinload(HotelSubUser.role),
                selectinload(HotelSubUser.user_permissions).selectinload(HotelUserPermission.permission),
            )
            .order_by(HotelSubUser.id.desc())
        )
    )
    return {"staff": [_serialize_staff(db, u) for u in rows]}


@router.post("/staff", status_code=status.HTTP_201_CREATED)
def create_hotel_staff(
    payload: HotelSubUserCreateRequest,
    request: Request,
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    owner, prop = ctx
    email_clean = payload.email.strip().lower()
    username_clean = payload.username.strip().lower()
    if "@" not in email_clean:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid email address.")
    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    role = db.scalar(
        select(HotelRole).where(HotelRole.id == payload.role_id, HotelRole.property_id == prop.id)
    )
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel role not found for this property.",
        )

    conflict = db.scalar(
        select(HotelSubUser.id).where(
            or_(HotelSubUser.email == email_clean, HotelSubUser.username == username_clean)
        )
    )
    if conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A Hotel Sub-User with that username or email already exists.",
        )

    grant_map = _validate_hotel_permission_codes(db, payload.grants)
    revoke_map = _validate_hotel_permission_codes(db, payload.revokes)

    sub_user = HotelSubUser(
        property_id=prop.id,
        role_id=role.id,
        created_by_user_id=_actor_meta(owner)[1],
        full_name=payload.full_name.strip(),
        username=username_clean,
        email=email_clean,
        phone_number=payload.phone_number.strip(),
        designation=payload.designation.strip(),
        password_hash=hash_password(payload.password),
        password_encrypted=_encrypt_staff_password(payload.password),
        account_status="pending",
    )
    db.add(sub_user)
    db.flush()

    for code, perm_id in grant_map.items():
        if code not in revoke_map:
            db.add(HotelUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="grant"))
    for perm_id in set(revoke_map.values()):
        db.add(HotelUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="revoke"))

    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_owner",
        actor_id=owner.id,
        actor_identifier=owner.email,
        action="hotel_sub_user.create",
        target_type="hotel_sub_user",
        target_id=sub_user.id,
        details={"email": sub_user.email, "role_id": role.id, "status": "pending"},
        request=request,
    )
    db.commit()
    sub_user = db.scalar(
        select(HotelSubUser)
        .options(
            selectinload(HotelSubUser.role),
            selectinload(HotelSubUser.user_permissions).selectinload(HotelUserPermission.permission),
        )
        .where(HotelSubUser.id == sub_user.id)
    )
    return {"staff": _serialize_staff(db, sub_user)}


@router.patch("/staff/{staff_id}")
def update_hotel_staff(
    staff_id: int,
    payload: HotelSubUserUpdateRequest,
    request: Request,
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    owner, prop = ctx
    sub_user = db.scalar(
        select(HotelSubUser)
        .options(
            selectinload(HotelSubUser.role),
            selectinload(HotelSubUser.user_permissions).selectinload(HotelUserPermission.permission),
        )
        .where(HotelSubUser.id == staff_id, HotelSubUser.property_id == prop.id)
    )
    if sub_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel staff member not found.")

    if payload.full_name is not None:
        sub_user.full_name = payload.full_name.strip()
    if payload.phone_number is not None:
        sub_user.phone_number = payload.phone_number.strip()
    if payload.designation is not None:
        sub_user.designation = payload.designation.strip()
    if payload.role_id is not None:
        role = db.scalar(
            select(HotelRole).where(HotelRole.id == payload.role_id, HotelRole.property_id == prop.id)
        )
        if role is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hotel role not found for this property.",
            )
        sub_user.role_id = role.id

    revoke_sessions = False
    if payload.account_status is not None:
        sub_user.account_status = payload.account_status
        if payload.account_status != "active":
            revoke_sessions = True
    if payload.password is not None:
        pw_err = validate_password_strength(payload.password)
        if pw_err:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)
        sub_user.password_hash = hash_password(payload.password)
        sub_user.password_encrypted = _encrypt_staff_password(payload.password)
        revoke_sessions = True

    if payload.grants is not None or payload.revokes is not None:
        existing_grants = [
            up.permission.code
            for up in sub_user.user_permissions
            if up.effect == "grant" and up.permission is not None
        ]
        existing_revokes = [
            up.permission.code
            for up in sub_user.user_permissions
            if up.effect == "revoke" and up.permission is not None
        ]
        next_grants = payload.grants if payload.grants is not None else existing_grants
        next_revokes = payload.revokes if payload.revokes is not None else existing_revokes
        grant_map = _validate_hotel_permission_codes(db, next_grants)
        revoke_map = _validate_hotel_permission_codes(db, next_revokes)
        sub_user.user_permissions.clear()
        db.flush()
        for code, perm_id in grant_map.items():
            if code not in revoke_map:
                db.add(HotelUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="grant"))
        for perm_id in set(revoke_map.values()):
            db.add(HotelUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="revoke"))

    if revoke_sessions:
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        db.execute(
            update(HotelAuthSession)
            .where(
                HotelAuthSession.sub_user_id == sub_user.id,
                HotelAuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now_naive)
        )

    record_sub_user_audit(
        db,
        system_scope="hotel",
        property_id=prop.id,
        actor_type="hotel_owner",
        actor_id=owner.id,
        actor_identifier=owner.email,
        action="hotel_sub_user.update",
        target_type="hotel_sub_user",
        target_id=sub_user.id,
        details={
            "account_status": sub_user.account_status,
            "role_id": sub_user.role_id,
            "grants": payload.grants,
            "revokes": payload.revokes,
        },
        request=request,
    )
    db.commit()
    sub_user = db.scalar(
        select(HotelSubUser)
        .options(
            selectinload(HotelSubUser.role),
            selectinload(HotelSubUser.user_permissions).selectinload(HotelUserPermission.permission),
        )
        .where(HotelSubUser.id == sub_user.id)
    )
    return {"staff": _serialize_staff(db, sub_user)}


@router.get("/staff-audit-logs")
def list_hotel_staff_audit_logs(
    ctx: tuple[User, Property] = Depends(get_strict_hotel_owner_property),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _owner, prop = ctx
    rows = list(
        db.scalars(
            select(SubUserAuditLog)
            .where(SubUserAuditLog.system_scope == "hotel", SubUserAuditLog.property_id == prop.id)
            .order_by(SubUserAuditLog.id.desc())
            .limit(100)
        )
    )
    return {
        "logs": [
            {
                "id": r.id,
                "actor_type": r.actor_type,
                "actor_identifier": r.actor_identifier,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "details": r.details_json,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ]
    }
