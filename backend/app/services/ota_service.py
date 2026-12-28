"""Property-scoped OTA Management service with Fernet password encryption."""

from __future__ import annotations

import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OtaCredential, OtaRatePlanMapping, OtaRoomMapping, Property, RatePlan, RoomType, User


def _get_fernet() -> Fernet:
    raw_key = os.getenv("OTA_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OTA_ENCRYPTION_KEY is not configured.",
        )
    try:
        return Fernet(raw_key.encode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OTA_ENCRYPTION_KEY is invalid.",
        ) from exc


def encrypt_ota_password(plain_password: str) -> str:
    return _get_fernet().encrypt(plain_password.encode("utf-8")).decode("utf-8")


def decrypt_ota_password(encrypted_password: str) -> str:
    if not encrypted_password:
        return ""
    try:
        return _get_fernet().decrypt(encrypted_password.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def require_strict_hotel_owner(user: User) -> None:
    """Only authenticated HOTEL_OWNER, SUPER_ADMIN, or authorized ADMIN in Hotel Access mode may access OTA."""
    role = (getattr(user, "role", None) or "").strip().upper()
    if role in ("HOTEL_OWNER", "SUPER_ADMIN"):
        return
    if role == "ADMIN":
        from app.security import get_effective_permissions

        if "hotels.access" in set(get_effective_permissions(user)):
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only authenticated Hotel Owners, Super Admins, or authorized Admins can access OTA Management.",
    )


def list_ota_credentials(db: Session, *, prop: Property) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(OtaCredential)
            .where(OtaCredential.property_id == prop.id)
            .order_by(OtaCredential.id.asc())
        )
    )
    return [
        {
            "id": r.id,
            "property_id": r.property_id,
            "channel_name": r.channel_name,
            "hotel_id_code": r.hotel_id_code,
            "username": r.username,
            "password": decrypt_ota_password(r.password_encrypted),
            "portal_url": r.portal_url,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


def create_ota_credential(db: Session, *, prop: Property, payload: dict[str, Any]) -> dict[str, Any]:
    channel_name = str(payload.get("channel_name") or "").strip()[:100]
    hotel_id_code = str(payload.get("hotel_id_code") or "").strip()[:100]
    username = str(payload.get("username") or "").strip()[:160]
    password = str(payload.get("password") or "")
    portal_url = str(payload.get("portal_url") or "").strip()[:500]
    if not channel_name or not hotel_id_code or not username or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="channel_name, hotel_id_code, username, and password are required.",
        )
    row = OtaCredential(
        property_id=prop.id,
        channel_name=channel_name,
        hotel_id_code=hotel_id_code,
        username=username,
        password_encrypted=encrypt_ota_password(password),
        portal_url=portal_url,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "property_id": row.property_id,
        "channel_name": row.channel_name,
        "hotel_id_code": row.hotel_id_code,
        "username": row.username,
        "password": decrypt_ota_password(row.password_encrypted),
        "portal_url": row.portal_url,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def update_ota_credential(
    db: Session, *, prop: Property, credential_id: int, payload: dict[str, Any]
) -> dict[str, Any]:
    row = db.scalar(
        select(OtaCredential).where(
            OtaCredential.id == credential_id,
            OtaCredential.property_id == prop.id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OTA credential not found.")
    if "channel_name" in payload and str(payload["channel_name"]).strip():
        row.channel_name = str(payload["channel_name"]).strip()[:100]
    if "hotel_id_code" in payload and str(payload["hotel_id_code"]).strip():
        row.hotel_id_code = str(payload["hotel_id_code"]).strip()[:100]
    if "username" in payload and str(payload["username"]).strip():
        row.username = str(payload["username"]).strip()[:160]
    if "password" in payload and str(payload["password"]) != "":
        row.password_encrypted = encrypt_ota_password(str(payload["password"]))
    if "portal_url" in payload:
        row.portal_url = str(payload["portal_url"] or "").strip()[:500]
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "property_id": row.property_id,
        "channel_name": row.channel_name,
        "hotel_id_code": row.hotel_id_code,
        "username": row.username,
        "password": decrypt_ota_password(row.password_encrypted),
        "portal_url": row.portal_url,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_ota_room_mappings(db: Session, *, prop: Property) -> dict[str, Any]:
    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    mappings = list(
        db.scalars(
            select(OtaRoomMapping)
            .where(OtaRoomMapping.property_id == prop.id)
            .order_by(OtaRoomMapping.id.asc())
        )
    )
    return {
        "room_types": [
            {"id": rt.id, "name": rt.name, "code": rt.code or rt.room_type_code or f"RT-{rt.id}"}
            for rt in room_types
        ],
        "mappings": [
            {
                "id": m.id,
                "room_type_id": m.room_type_id,
                "channel_name": m.channel_name,
                "ota_room_id": m.ota_room_id,
                "ota_room_name": m.ota_room_name,
            }
            for m in mappings
        ],
    }


def upsert_ota_room_mappings(
    db: Session, *, prop: Property, items: list[dict[str, Any]]
) -> dict[str, Any]:
    valid_rt_ids = {
        rt.id
        for rt in db.scalars(select(RoomType).where(RoomType.property_id == prop.id))
    }
    for item in items:
        rt_id = int(item.get("room_type_id") or 0)
        if rt_id not in valid_rt_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Room type does not belong to the authorized property.",
            )
        channel_name = str(item.get("channel_name") or "").strip()[:100]
        if not channel_name:
            continue
        existing = db.scalar(
            select(OtaRoomMapping).where(
                OtaRoomMapping.property_id == prop.id,
                OtaRoomMapping.room_type_id == rt_id,
                OtaRoomMapping.channel_name == channel_name,
            )
        )
        if existing is None:
            existing = OtaRoomMapping(
                property_id=prop.id,
                room_type_id=rt_id,
                channel_name=channel_name,
            )
            db.add(existing)
        existing.ota_room_id = str(item.get("ota_room_id") or "").strip()[:120]
        existing.ota_room_name = str(item.get("ota_room_name") or "").strip()[:160]
    db.commit()
    return get_ota_room_mappings(db, prop=prop)


def get_ota_rate_plan_mappings(db: Session, *, prop: Property) -> dict[str, Any]:
    rate_plans = list(
        db.scalars(
            select(RatePlan)
            .join(RoomType, RatePlan.room_type_id == RoomType.id)
            .where(RoomType.property_id == prop.id)
            .order_by(RatePlan.id.asc())
        )
    )
    mappings = list(
        db.scalars(
            select(OtaRatePlanMapping)
            .where(OtaRatePlanMapping.property_id == prop.id)
            .order_by(OtaRatePlanMapping.id.asc())
        )
    )
    return {
        "rate_plans": [
            {
                "id": rp.id,
                "room_type_id": rp.room_type_id,
                "name": rp.name,
                "code": rp.code or rp.rate_plan_code or f"RP-{rp.id}",
            }
            for rp in rate_plans
        ],
        "mappings": [
            {
                "id": m.id,
                "rate_plan_id": m.rate_plan_id,
                "channel_name": m.channel_name,
                "ota_rate_plan_id": m.ota_rate_plan_id,
                "ota_rate_plan_name": m.ota_rate_plan_name,
            }
            for m in mappings
        ],
    }


def upsert_ota_rate_plan_mappings(
    db: Session, *, prop: Property, items: list[dict[str, Any]]
) -> dict[str, Any]:
    valid_rp_ids = {
        rp.id
        for rp in db.scalars(
            select(RatePlan)
            .join(RoomType, RatePlan.room_type_id == RoomType.id)
            .where(RoomType.property_id == prop.id)
        )
    }
    for item in items:
        rp_id = int(item.get("rate_plan_id") or 0)
        if rp_id not in valid_rp_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Rate plan does not belong to the authorized property.",
            )
        channel_name = str(item.get("channel_name") or "").strip()[:100]
        if not channel_name:
            continue
        existing = db.scalar(
            select(OtaRatePlanMapping).where(
                OtaRatePlanMapping.property_id == prop.id,
                OtaRatePlanMapping.rate_plan_id == rp_id,
                OtaRatePlanMapping.channel_name == channel_name,
            )
        )
        if existing is None:
            existing = OtaRatePlanMapping(
                property_id=prop.id,
                rate_plan_id=rp_id,
                channel_name=channel_name,
            )
            db.add(existing)
        existing.ota_rate_plan_id = str(item.get("ota_rate_plan_id") or "").strip()[:120]
        existing.ota_rate_plan_name = str(item.get("ota_rate_plan_name") or "").strip()[:160]
    db.commit()
    return get_ota_rate_plan_mappings(db, prop=prop)
