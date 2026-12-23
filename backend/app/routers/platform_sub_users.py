"""Super Admin management APIs for Platform Roles & Platform Sub-Users."""

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    PlatformAuthSession,
    PlatformRole,
    PlatformRolePermission,
    PlatformSubUser,
    PlatformUserPermission,
    SubUserAuditLog,
    User,
)
from app.security import hash_password, require_roles, validate_password_strength
from app.services.sub_users import (
    compute_platform_effective_permissions,
    ensure_platform_permissions_seeded,
    get_or_create_default_platform_role,
    record_sub_user_audit,
    require_super_admin_or_admin,
    slugify_role_name,
)

router = APIRouter(
    prefix="/api/super-admin",
    tags=["Super Admin Platform Sub-Users"],
    dependencies=[Depends(require_super_admin_or_admin)],
)


class PlatformRoleCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    description: str = Field(default="", max_length=255)
    permission_codes: list[str] = Field(default_factory=list)
    is_active: bool = True


class PlatformRoleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)
    permission_codes: list[str] | None = None
    is_active: bool | None = None


class PlatformSubUserCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=5, max_length=160)
    phone_number: str = Field(default="", max_length=40)
    designation: str = Field(default="", max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role_id: int | None = None
    grants: list[str] = Field(default_factory=list)
    revokes: list[str] = Field(default_factory=list)


class PlatformSubUserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone_number: str | None = Field(default=None, max_length=40)
    role_id: int | None = None
    account_status: Literal["pending", "active", "inactive", "suspended"] | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    grants: list[str] | None = None
    revokes: list[str] | None = None


def _serialize_role(role: PlatformRole) -> dict[str, Any]:
    codes = sorted(
        {rp.permission.code for rp in (role.role_permissions or []) if rp.permission is not None}
    )
    return {
        "id": role.id,
        "name": role.name,
        "slug": role.slug,
        "description": role.description,
        "is_active": bool(role.is_active),
        "permission_codes": codes,
        "created_at": role.created_at.isoformat() if role.created_at else "",
    }


def _serialize_sub_user(db: Session, u: PlatformSubUser) -> dict[str, Any]:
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
    effective = compute_platform_effective_permissions(db, u.id, u.role_id)
    return {
        "id": u.id,
        "full_name": u.full_name,
        "username": u.username,
        "email": u.email,
        "phone_number": u.phone_number,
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


def _validate_permission_codes(db: Session, codes: list[str]) -> dict[str, int]:
    catalog = ensure_platform_permissions_seeded(db)
    resolved: dict[str, int] = {}
    for code in codes:
        perm = catalog.get(code)
        if perm is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown or disallowed platform permission: '{code}'.",
            )
        resolved[code] = perm.id
    return resolved


@router.get("/platform-permissions")
def list_platform_permissions(db: Session = Depends(get_db)) -> dict[str, Any]:
    catalog = ensure_platform_permissions_seeded(db)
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


@router.get("/platform-roles")
def list_platform_roles(db: Session = Depends(get_db)) -> dict[str, Any]:
    ensure_platform_permissions_seeded(db)
    db.commit()
    roles = list(
        db.scalars(
            select(PlatformRole)
            .options(selectinload(PlatformRole.role_permissions).selectinload(PlatformRolePermission.permission))
            .order_by(PlatformRole.id.asc())
        )
    )
    return {"roles": [_serialize_role(r) for r in roles]}


@router.post("/platform-roles", status_code=status.HTTP_201_CREATED)
def create_platform_role(
    payload: PlatformRoleCreateRequest,
    request: Request,
    admin: Any = Depends(require_super_admin_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    perm_map = _validate_permission_codes(db, payload.permission_codes)
    base_slug = slugify_role_name(payload.name)
    slug = base_slug
    idx = 2
    while db.scalar(select(PlatformRole.id).where(PlatformRole.slug == slug)) is not None:
        slug = f"{base_slug}-{idx}"
        idx += 1

    role = PlatformRole(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        is_active=payload.is_active,
        created_by_user_id=admin.id,
    )
    db.add(role)
    db.flush()

    for perm_id in set(perm_map.values()):
        db.add(PlatformRolePermission(role_id=role.id, permission_id=perm_id))

    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="super_admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        action="platform_role.create",
        target_type="platform_role",
        target_id=role.id,
        details={"name": role.name, "permissions": sorted(perm_map.keys())},
        request=request,
    )
    db.commit()
    role = db.scalar(
        select(PlatformRole)
        .options(selectinload(PlatformRole.role_permissions).selectinload(PlatformRolePermission.permission))
        .where(PlatformRole.id == role.id)
    )
    return {"role": _serialize_role(role)}


@router.put("/platform-roles/{role_id}")
def update_platform_role(
    role_id: int,
    payload: PlatformRoleUpdateRequest,
    request: Request,
    admin: Any = Depends(require_super_admin_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    role = db.scalar(
        select(PlatformRole)
        .options(selectinload(PlatformRole.role_permissions).selectinload(PlatformRolePermission.permission))
        .where(PlatformRole.id == role_id)
    )
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform role not found.")

    if payload.name is not None:
        role.name = payload.name.strip()
    if payload.description is not None:
        role.description = payload.description.strip()
    if payload.is_active is not None:
        role.is_active = payload.is_active
        if not payload.is_active:
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            sub_ids = list(
                db.scalars(select(PlatformSubUser.id).where(PlatformSubUser.role_id == role.id))
            )
            if sub_ids:
                db.execute(
                    update(PlatformAuthSession)
                    .where(
                        PlatformAuthSession.sub_user_id.in_(sub_ids),
                        PlatformAuthSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=now_naive)
                )

    if payload.permission_codes is not None:
        perm_map = _validate_permission_codes(db, payload.permission_codes)
        role.role_permissions.clear()
        db.flush()
        for perm_id in set(perm_map.values()):
            db.add(PlatformRolePermission(role_id=role.id, permission_id=perm_id))

    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="super_admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        action="platform_role.update",
        target_type="platform_role",
        target_id=role.id,
        details={"is_active": role.is_active, "permissions": payload.permission_codes},
        request=request,
    )
    db.commit()
    role = db.scalar(
        select(PlatformRole)
        .options(selectinload(PlatformRole.role_permissions).selectinload(PlatformRolePermission.permission))
        .where(PlatformRole.id == role.id)
    )
    return {"role": _serialize_role(role)}


@router.delete("/platform-roles/{role_id}")
def delete_platform_role(
    role_id: int,
    request: Request,
    admin: Any = Depends(require_super_admin_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    role = db.get(PlatformRole, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform role not found.")
    assigned_count = db.scalar(
        select(func.count(PlatformSubUser.id)).where(PlatformSubUser.role_id == role_id)
    ) or 0
    if assigned_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete role while Platform Sub-Users are assigned to it.",
        )
    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="super_admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        action="platform_role.delete",
        target_type="platform_role",
        target_id=role.id,
        details={"name": role.name},
        request=request,
    )
    db.delete(role)
    db.commit()
    return {"message": "Platform role deleted."}


@router.get("/sub-users")
def list_platform_sub_users(db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.services.super_admin_users_service import (
        has_super_admin_users_table,
        list_super_admin_users,
    )

    if has_super_admin_users_table(db):
        return {"sub_users": list_super_admin_users(db)}
    ensure_platform_permissions_seeded(db)
    rows = list(
        db.scalars(
            select(PlatformSubUser)
            .options(
                selectinload(PlatformSubUser.role),
                selectinload(PlatformSubUser.user_permissions).selectinload(PlatformUserPermission.permission),
            )
            .order_by(PlatformSubUser.id.desc())
        )
    )
    return {"sub_users": [_serialize_sub_user(db, u) for u in rows]}


@router.post("/sub-users", status_code=status.HTTP_201_CREATED)
def create_platform_sub_user(
    payload: PlatformSubUserCreateRequest,
    request: Request,
    admin: Any = Depends(require_super_admin_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    email_clean = payload.email.strip().lower()
    username_clean = payload.username.strip().lower()
    if "@" not in email_clean:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid email address.")
    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    from app.services.super_admin_users_service import (
        create_super_admin_admin_user,
        has_super_admin_users_table,
        resolve_super_admin_creator_id,
    )

    if has_super_admin_users_table(db):
        created = create_super_admin_admin_user(
            db,
            payload=payload.model_dump(),
            created_by_id=resolve_super_admin_creator_id(db, admin),
        )
        return {"sub_user": created}

    if payload.role_id is not None:
        role = db.get(PlatformRole, payload.role_id)
        if role is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform role not found.")
    else:
        role = get_or_create_default_platform_role(db, created_by_user_id=getattr(admin, "id", None))

    conflict = db.scalar(
        select(PlatformSubUser.id).where(
            or_(PlatformSubUser.email == email_clean, PlatformSubUser.username == username_clean)
        )
    )
    if conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A Platform Sub-User with that username or email already exists.",
        )

    grant_map = _validate_permission_codes(db, payload.grants)
    revoke_map = _validate_permission_codes(db, payload.revokes)

    sub_user = PlatformSubUser(
        role_id=role.id,
        created_by_user_id=admin.id,
        full_name=payload.full_name.strip(),
        username=username_clean,
        email=email_clean,
        phone_number=payload.phone_number.strip(),
        password_hash=hash_password(payload.password),
        account_status="pending",
    )
    db.add(sub_user)
    db.flush()

    for code, perm_id in grant_map.items():
        if code not in revoke_map:
            db.add(PlatformUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="grant"))
    for perm_id in set(revoke_map.values()):
        db.add(PlatformUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="revoke"))

    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="super_admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        action="platform_sub_user.create",
        target_type="platform_sub_user",
        target_id=sub_user.id,
        details={"email": sub_user.email, "role_id": role.id, "status": "pending"},
        request=request,
    )
    db.commit()
    sub_user = db.scalar(
        select(PlatformSubUser)
        .options(
            selectinload(PlatformSubUser.role),
            selectinload(PlatformSubUser.user_permissions).selectinload(PlatformUserPermission.permission),
        )
        .where(PlatformSubUser.id == sub_user.id)
    )
    return {"sub_user": _serialize_sub_user(db, sub_user)}


@router.patch("/sub-users/{sub_user_id}")
def update_platform_sub_user(
    sub_user_id: int,
    payload: PlatformSubUserUpdateRequest,
    request: Request,
    admin: Any = Depends(require_super_admin_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from app.services.super_admin_users_service import (
        has_super_admin_users_table,
        update_super_admin_user,
    )

    if has_super_admin_users_table(db):
        updated = update_super_admin_user(
            db,
            user_id=sub_user_id,
            payload=payload.model_dump(exclude_unset=True),
        )
        return {"sub_user": updated}
    sub_user = db.scalar(
        select(PlatformSubUser)
        .options(
            selectinload(PlatformSubUser.role),
            selectinload(PlatformSubUser.user_permissions).selectinload(PlatformUserPermission.permission),
        )
        .where(PlatformSubUser.id == sub_user_id)
    )
    if sub_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform Sub-User not found.")

    if payload.full_name is not None:
        sub_user.full_name = payload.full_name.strip()
    if payload.phone_number is not None:
        sub_user.phone_number = payload.phone_number.strip()
    if payload.role_id is not None:
        role = db.get(PlatformRole, payload.role_id)
        if role is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform role not found.")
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
        grant_map = _validate_permission_codes(db, next_grants)
        revoke_map = _validate_permission_codes(db, next_revokes)
        sub_user.user_permissions.clear()
        db.flush()
        for code, perm_id in grant_map.items():
            if code not in revoke_map:
                db.add(PlatformUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="grant"))
        for perm_id in set(revoke_map.values()):
            db.add(PlatformUserPermission(sub_user_id=sub_user.id, permission_id=perm_id, effect="revoke"))

    if revoke_sessions:
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        db.execute(
            update(PlatformAuthSession)
            .where(
                PlatformAuthSession.sub_user_id == sub_user.id,
                PlatformAuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now_naive)
        )

    record_sub_user_audit(
        db,
        system_scope="platform",
        actor_type="super_admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        action="platform_sub_user.update",
        target_type="platform_sub_user",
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
        select(PlatformSubUser)
        .options(
            selectinload(PlatformSubUser.role),
            selectinload(PlatformSubUser.user_permissions).selectinload(PlatformUserPermission.permission),
        )
        .where(PlatformSubUser.id == sub_user.id)
    )
    return {"sub_user": _serialize_sub_user(db, sub_user)}


@router.get("/sub-user-audit-logs")
def list_platform_sub_user_audit_logs(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = list(
        db.scalars(
            select(SubUserAuditLog)
            .where(SubUserAuditLog.system_scope == "platform")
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


@router.delete("/sub-users/{sub_user_id}")
def delete_platform_sub_user(
    sub_user_id: int,
    admin: Any = Depends(require_super_admin_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from app.services.super_admin_users_service import (
        delete_super_admin_user,
        has_super_admin_users_table,
    )

    if has_super_admin_users_table(db):
        delete_super_admin_user(db, user_id=sub_user_id)
        return {"message": "System user deleted."}

    row = db.get(PlatformSubUser, sub_user_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System user not found.")
    db.delete(row)
    db.commit()
    return {"message": "System user deleted."}
