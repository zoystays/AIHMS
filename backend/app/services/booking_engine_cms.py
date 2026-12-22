"""Property-scoped Booking Engine CMS persistence and media storage."""

from __future__ import annotations

import base64
import os
from pathlib import Path
import re
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models import BookingEngineSettings, Property, RoomType, User

_DEFAULT_UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads" / "booking_engine"
_ENV_UPLOAD_ROOT = os.getenv("UPLOAD_ROOT", "").strip()
UPLOAD_ROOT = Path(_ENV_UPLOAD_ROOT) if _ENV_UPLOAD_ROOT else _DEFAULT_UPLOAD_ROOT


def get_upload_root() -> Path:
    """Resolve the Booking Engine media storage root (env UPLOAD_ROOT or local default)."""
    env_val = os.getenv("UPLOAD_ROOT", "").strip()
    if env_val:
        return Path(env_val)
    return Path(UPLOAD_ROOT)
ALLOWED_MIME_EXT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def has_booking_engine_settings_table(db: Session) -> bool:
    try:
        return bool(inspect(db.connection()).has_table("booking_engine_settings"))
    except Exception:
        return False


def default_cms_payload(prop: Property, room_types: list[RoomType]) -> dict[str, Any]:
    """Return neutral property-derived defaults when no CMS row exists yet."""
    room_content: dict[str, dict[str, Any]] = {}
    for rt in room_types:
        room_content[str(rt.id)] = {
            "room_type_id": rt.id,
            "room_name": rt.name,
            "room_code": rt.code or rt.room_type_code or f"RT-{rt.id}",
            "description": "",
            "image_url": "",
            "size": "",
            "bed_type": "",
            "max_adults": int(rt.max_guests or 2),
            "max_children": 0,
            "amenities": [],
        }

    return {
        "property_id": prop.id,
        "property_name": prop.name,
        "slug": prop.slug,
        "hotel_name_override": prop.name,
        "tagline": "",
        "description": "",
        "about_text": "",
        "logo_url": "",
        "banner_image_url": "",
        "banner_title": prop.name,
        "banner_subtitle": "",
        "banner_cta_text": "Book Now",
        "gallery": [],
        "amenities": [],
        "room_content": room_content,
        "contact_phone": "",
        "contact_email": "",
        "address_override": prop.address_line1 or "",
        "location_notes": "",
        "check_in_time": "2:00 PM",
        "check_out_time": "12:00 PM",
        "cancellation_policy": "",
        "hotel_policies": "",
        "theme_color": "#b4882b",
        "is_published": True,
        "updated_at": None,
        "table_ready": False,
    }


def serialize_cms_settings(
    prop: Property,
    room_types: list[RoomType],
    row: BookingEngineSettings | None,
    *,
    table_ready: bool = True,
) -> dict[str, Any]:
    base = default_cms_payload(prop, room_types)
    base["table_ready"] = table_ready
    if row is None:
        return base

    stored_rooms = row.room_content_json if isinstance(row.room_content_json, dict) else {}
    merged_rooms: dict[str, dict[str, Any]] = {}
    for rt in room_types:
        key = str(rt.id)
        default_rt = base["room_content"][key]
        raw_rt = stored_rooms.get(key) if isinstance(stored_rooms.get(key), dict) else {}
        merged_rooms[key] = {
            "room_type_id": rt.id,
            "room_name": rt.name,
            "room_code": rt.code or rt.room_type_code or f"RT-{rt.id}",
            "description": str(raw_rt.get("description") or "").strip(),
            "image_url": str(raw_rt.get("image_url") or "").strip(),
            "size": str(raw_rt.get("size") or "").strip(),
            "bed_type": str(raw_rt.get("bed_type") or "").strip(),
            "max_adults": int(raw_rt.get("max_adults") or rt.max_guests or 2),
            "max_children": max(0, int(raw_rt.get("max_children") or 0)),
            "amenities": [
                str(a).strip() for a in (raw_rt.get("amenities") or []) if str(a).strip()
            ],
        }

    gallery_clean: list[dict[str, str]] = []
    for idx, item in enumerate(row.gallery_json or []):
        if isinstance(item, dict) and str(item.get("url") or "").strip():
            gallery_clean.append(
                {
                    "id": str(item.get("id") or f"g-{idx + 1}"),
                    "url": str(item.get("url")).strip(),
                    "title": str(item.get("title") or "").strip(),
                    "category": str(item.get("category") or "Property").strip(),
                }
            )

    amenities_clean = [str(a).strip() for a in (row.amenities_json or []) if str(a).strip()]

    return {
        "property_id": prop.id,
        "property_name": prop.name,
        "slug": prop.slug,
        "hotel_name_override": row.hotel_name_override or prop.name,
        "tagline": row.tagline or "",
        "description": row.description or "",
        "about_text": row.about_text or "",
        "logo_url": row.logo_url or "",
        "banner_image_url": row.banner_image_url or "",
        "banner_title": row.banner_title or prop.name,
        "banner_subtitle": row.banner_subtitle or "",
        "banner_cta_text": row.banner_cta_text or "Book Now",
        "gallery": gallery_clean,
        "amenities": amenities_clean,
        "room_content": merged_rooms,
        "contact_phone": row.contact_phone or "",
        "contact_email": row.contact_email or "",
        "address_override": row.address_override or prop.address_line1 or "",
        "location_notes": row.location_notes or "",
        "check_in_time": row.check_in_time or "2:00 PM",
        "check_out_time": row.check_out_time or "12:00 PM",
        "cancellation_policy": row.cancellation_policy or "",
        "hotel_policies": row.hotel_policies or "",
        "theme_color": row.theme_color if _HEX_COLOR_RE.match(row.theme_color or "") else "#b4882b",
        "is_published": bool(row.is_published),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "table_ready": table_ready,
    }


def get_property_cms_settings(db: Session, prop: Property) -> dict[str, Any]:
    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    if not has_booking_engine_settings_table(db):
        return default_cms_payload(prop, room_types)
    row = db.scalar(
        select(BookingEngineSettings).where(BookingEngineSettings.property_id == prop.id)
    )
    return serialize_cms_settings(prop, room_types, row, table_ready=True)


def get_public_published_cms(db: Session, prop: Property, room_types: list[RoomType]) -> dict[str, Any] | None:
    """Return CMS payload for the public website only when published (or defaults if unconfigured)."""
    if not has_booking_engine_settings_table(db):
        return None
    row = db.scalar(
        select(BookingEngineSettings).where(BookingEngineSettings.property_id == prop.id)
    )
    if row is None or not row.is_published:
        return None
    return serialize_cms_settings(prop, room_types, row, table_ready=True)


def upsert_property_cms_settings(
    db: Session,
    *,
    prop: Property,
    user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if not has_booking_engine_settings_table(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Booking Engine CMS table is not available in the current database.",
        )

    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )
    valid_room_ids = {str(rt.id): rt for rt in room_types}

    theme_color = None
    if "theme_color" in payload:
        theme_color = str(payload.get("theme_color") or "#b4882b").strip()
        if not _HEX_COLOR_RE.match(theme_color):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="theme_color must be a valid 6-digit hex color (e.g. #b4882b).",
            )

    clean_gallery: list[dict[str, str]] | None = None
    if "gallery" in payload:
        clean_gallery = []
        for idx, item in enumerate(payload.get("gallery") or []):
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()[:500]
            if not url:
                continue
            clean_gallery.append(
                {
                    "id": str(item.get("id") or f"img-{idx + 1}")[:64],
                    "url": url,
                    "title": str(item.get("title") or "").strip()[:160],
                    "category": str(item.get("category") or "Property").strip()[:60],
                }
            )

    clean_amenities: list[str] | None = None
    if "amenities" in payload:
        clean_amenities = [
            str(a).strip()[:80]
            for a in (payload.get("amenities") or [])
            if str(a).strip()
        ][:40]

    clean_rooms: dict[str, dict[str, Any]] | None = None
    if "room_content" in payload:
        raw_rooms = payload.get("room_content") or {}
        clean_rooms = {}
        if isinstance(raw_rooms, dict):
            for rt_key, rt_val in raw_rooms.items():
                if str(rt_key) not in valid_room_ids or not isinstance(rt_val, dict):
                    continue
                rt_obj = valid_room_ids[str(rt_key)]
                clean_rooms[str(rt_key)] = {
                    "description": str(rt_val.get("description") or "").strip()[:1000],
                    "image_url": str(rt_val.get("image_url") or "").strip()[:500],
                    "size": str(rt_val.get("size") or "").strip()[:40],
                    "bed_type": str(rt_val.get("bed_type") or "").strip()[:80],
                    "max_adults": max(1, min(20, int(rt_val.get("max_adults") or rt_obj.max_guests or 2))),
                    "max_children": max(0, min(20, int(rt_val.get("max_children") or 0))),
                    "amenities": [
                        str(a).strip()[:60]
                        for a in (rt_val.get("amenities") or [])
                        if str(a).strip()
                    ][:20],
                }

    row = db.scalar(
        select(BookingEngineSettings).where(BookingEngineSettings.property_id == prop.id)
    )
    if row is None:
        row = BookingEngineSettings(property_id=prop.id)
        db.add(row)

    if "hotel_name_override" in payload:
        row.hotel_name_override = str(payload.get("hotel_name_override") or "").strip()[:160]
    if "tagline" in payload:
        row.tagline = str(payload.get("tagline") or "").strip()[:200]
    if "description" in payload:
        row.description = str(payload.get("description") or "").strip()[:4000]
    if "about_text" in payload:
        row.about_text = str(payload.get("about_text") or "").strip()[:4000]
    if "logo_url" in payload:
        row.logo_url = str(payload.get("logo_url") or "").strip()[:500]
    if "banner_image_url" in payload:
        row.banner_image_url = str(payload.get("banner_image_url") or "").strip()[:500]
    if "banner_title" in payload:
        row.banner_title = str(payload.get("banner_title") or "").strip()[:200]
    if "banner_subtitle" in payload:
        row.banner_subtitle = str(payload.get("banner_subtitle") or "").strip()[:300]
    if "banner_cta_text" in payload:
        row.banner_cta_text = str(payload.get("banner_cta_text") or "Book Now").strip()[:80]
    if clean_gallery is not None:
        row.gallery_json = clean_gallery
    if clean_amenities is not None:
        row.amenities_json = clean_amenities
    if clean_rooms is not None:
        existing_rooms = dict(row.room_content_json or {})
        existing_rooms.update(clean_rooms)
        row.room_content_json = existing_rooms
    if "contact_phone" in payload:
        row.contact_phone = str(payload.get("contact_phone") or "").strip()[:60]
    if "contact_email" in payload:
        row.contact_email = str(payload.get("contact_email") or "").strip()[:160]
    if "address_override" in payload:
        row.address_override = str(payload.get("address_override") or "").strip()[:300]
    if "location_notes" in payload:
        row.location_notes = str(payload.get("location_notes") or "").strip()[:300]
    if "check_in_time" in payload:
        row.check_in_time = str(payload.get("check_in_time") or "2:00 PM").strip()[:40]
    if "check_out_time" in payload:
        row.check_out_time = str(payload.get("check_out_time") or "12:00 PM").strip()[:40]
    if "cancellation_policy" in payload:
        row.cancellation_policy = str(payload.get("cancellation_policy") or "").strip()[:2000]
    if "hotel_policies" in payload:
        row.hotel_policies = str(payload.get("hotel_policies") or "").strip()[:2000]
    if theme_color is not None:
        row.theme_color = theme_color
    if "is_published" in payload:
        row.is_published = bool(payload.get("is_published", True))
    row.updated_by_user_id = user.id

    db.commit()
    db.refresh(row)

    from app.services.booking_engine_service import invalidate_hotel_metadata_cache

    invalidate_hotel_metadata_cache(prop.id)
    return serialize_cms_settings(prop, room_types, row, table_ready=True)


def save_property_media_base64(
    property_id: int,
    *,
    content_type: str,
    data_base64: str,
) -> dict[str, str]:
    ct = (content_type or "").lower().strip()
    ext = ALLOWED_MIME_EXT.get(ct)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported image format. Allowed: JPG, PNG, WebP.",
        )

    b64 = (data_base64 or "").strip()
    if "," in b64 and b64.startswith("data:"):
        b64 = b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid base64 image payload.",
        ) from exc

    if not raw:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded file is empty.",
        )
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Image size must not exceed 5 MB.",
        )

    prop_dir = get_upload_root() / str(property_id)
    prop_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (prop_dir / filename).write_bytes(raw)
    return {
        "filename": filename,
        "url": f"/api/booking-engine/media/{property_id}/{filename}",
    }


def resolve_property_media_path(property_id: int, filename: str) -> Path:
    if not _SAFE_FILENAME_RE.match(filename) or "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
    root_resolved = (get_upload_root() / str(property_id)).resolve()
    target = (root_resolved / filename).resolve()
    if not str(target).startswith(str(root_resolved)) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
    return target


def delete_property_media_file(property_id: int, filename: str) -> None:
    target = resolve_property_media_path(property_id, filename)
    target.unlink(missing_ok=True)
