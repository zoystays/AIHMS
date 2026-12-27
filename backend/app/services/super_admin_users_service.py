"""Schema-safe service for unified super_admin_users (SUPER_ADMIN + ADMIN)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import inspect, or_, select
from sqlalchemy.orm import Session

from app.security import hash_password, verify_password
from app.models import SuperAdminUser


def has_super_admin_users_table(db: Session) -> bool:
    try:
        return bool(inspect(db.connection()).has_table("super_admin_users"))
    except Exception:
        return False


def authenticate_super_admin_user(
    db: Session, *, identifier: str, password: str
) -> SuperAdminUser | None:
    """Authenticate against super_admin_users, safely handling duplicate emails."""
    if not has_super_admin_users_table(db):
        return None
    ident = (identifier or "").strip().lower()
    if not ident:
        return None
    candidates = list(
        db.scalars(
            select(SuperAdminUser).where(
                or_(
                    SuperAdminUser.username == ident,
                    SuperAdminUser.email == ident,
                )
            )
        )
    )
    for cand in candidates:
        if (cand.status or "").lower() != "active":
            continue
        if verify_password(password, cand.password_hash):
            return cand
    return None


def _parse_permissions_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        import json
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(c).strip() for c in parsed if str(c).strip()]
    except (ValueError, TypeError):
        pass
    return []


def _normalize_valid_permissions(db: Session, codes: Any) -> list[str]:
    if not isinstance(codes, list):
        return []
    from app.services.sub_users import ensure_platform_permissions_seeded
    catalog = ensure_platform_permissions_seeded(db)
    valid_codes = set(catalog.keys())
    return sorted({str(c).strip() for c in codes if str(c).strip() in valid_codes})


def list_super_admin_users(db: Session) -> list[dict[str, Any]]:
    if not has_super_admin_users_table(db):
        return []
    rows = list(db.scalars(select(SuperAdminUser).order_by(SuperAdminUser.id.asc())))
    out: list[dict[str, Any]] = []
    for r in rows:
        perms = _parse_permissions_json(getattr(r, "permissions_json", None))
        out.append(
            {
                "id": r.id,
                "legacy_user_id": r.legacy_user_id,
                "legacy_platform_sub_user_id": r.legacy_platform_sub_user_id,
                "full_name": r.name,
                "name": r.name,
                "email": r.email,
                "username": r.username,
                "phone_number": r.phone_number,
                "designation": r.designation,
                "role": r.role,
                "account_status": r.status,
                "status": r.status,
                "grants": perms,
                "effective_permissions": perms,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )
    return out


def resolve_super_admin_creator_id(db: Session, admin: Any) -> int | None:
    """Resolve the super_admin_users.id for the authenticated creator."""
    if admin is None:
        return None
    if isinstance(admin, SuperAdminUser):
        return admin.id
    legacy_id = getattr(admin, "id", None)
    if legacy_id is None:
        return None
    return db.scalar(
        select(SuperAdminUser.id).where(SuperAdminUser.legacy_user_id == legacy_id)
    )


def create_super_admin_admin_user(
    db: Session, *, payload: dict[str, Any], created_by_id: int | None = None
) -> dict[str, Any]:
    if not has_super_admin_users_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="super_admin_users table is not migrated yet.",
        )
    name = str(payload.get("full_name") or payload.get("name") or "").strip()[:120]
    email = str(payload.get("email") or "").strip().lower()[:160]
    username = str(payload.get("username") or "").strip().lower()[:80]
    phone_number = str(payload.get("phone_number") or "").strip()[:40]
    designation = str(payload.get("designation") or "").strip()[:120]
    password = str(payload.get("password") or "")
    if not name or not email or not username or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="name, email, username, and password are required.",
        )
    if db.scalar(select(SuperAdminUser.id).where(SuperAdminUser.username == username)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with that username already exists.",
        )
    import json
    perms = _normalize_valid_permissions(db, payload.get("grants", []))
    row = SuperAdminUser(
        name=name,
        email=email,
        username=username,
        phone_number=phone_number,
        designation=designation,
        password_hash=hash_password(password),
        permissions_json=json.dumps(perms) if perms else None,
        role="ADMIN",
        status="active",
        created_by=created_by_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "full_name": row.name,
        "email": row.email,
        "username": row.username,
        "phone_number": row.phone_number,
        "designation": row.designation,
        "role": row.role,
        "account_status": row.status,
        "grants": perms,
        "effective_permissions": perms,
    }


def update_super_admin_user(
    db: Session, *, user_id: int, payload: dict[str, Any]
) -> dict[str, Any]:
    if not has_super_admin_users_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="super_admin_users table is not migrated yet.",
        )
    row = db.get(SuperAdminUser, user_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System user not found.")
    if "full_name" in payload and payload["full_name"] is not None:
        row.name = str(payload["full_name"]).strip()[:120]
    if "phone_number" in payload and payload["phone_number"] is not None:
        row.phone_number = str(payload["phone_number"]).strip()[:40]
    if "designation" in payload and payload["designation"] is not None:
        row.designation = str(payload["designation"]).strip()[:120]
    if "account_status" in payload and payload["account_status"] is not None:
        row.status = str(payload["account_status"]).strip()[:30]
    if "password" in payload and payload["password"]:
        row.password_hash = hash_password(str(payload["password"]))
    if "grants" in payload and payload["grants"] is not None:
        import json
        perms = _normalize_valid_permissions(db, payload["grants"])
        row.permissions_json = json.dumps(perms)
    db.commit()
    db.refresh(row)
    perms_out = _parse_permissions_json(getattr(row, "permissions_json", None))
    return {
        "id": row.id,
        "full_name": row.name,
        "email": row.email,
        "username": row.username,
        "phone_number": row.phone_number,
        "designation": row.designation,
        "role": row.role,
        "account_status": row.status,
        "grants": perms_out,
        "effective_permissions": perms_out,
    }


def delete_super_admin_user(db: Session, *, user_id: int) -> None:
    if not has_super_admin_users_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="super_admin_users table is not migrated yet.",
        )
    row = db.get(SuperAdminUser, user_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System user not found.")
    if (row.role or "").upper() == "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Primary SUPER_ADMIN account cannot be deleted.",
        )
    db.delete(row)
    db.commit()


def resolve_super_admin_session_user(db: Session, session_row: Any) -> SuperAdminUser | None:
    """Resolve SuperAdminUser from an auth_sessions row when user_source == 'super_admin_users'."""
    if getattr(session_row, "user_source", "users") != "super_admin_users":
        return None
    if not has_super_admin_users_table(db):
        return None
    uid = getattr(session_row, "super_admin_user_id", None) or getattr(session_row, "user_id", None)
    if uid is None:
        return None
    return db.get(SuperAdminUser, uid)
