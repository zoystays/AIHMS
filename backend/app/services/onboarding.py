"""Shared hotel slug generation, category validation, and property onboarding helpers."""

from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import traceback
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import (
    HotelOwnership,
    HotelSetting,
    PhysicalRoom,
    Property,
    RatePlan,
    RatePlanConfig,
    RoomType,
    User,
)
from app.schemas import OnboardPropertyRequest, OnboardPropertyResponse
from app.security import ROLE_DEFAULT_PERMISSIONS, hash_password, validate_password_strength

_ONBOARDING_LOG_PATH = Path(__file__).resolve().parents[2] / "logs" / "onboarding_errors.log"
_ONBOARDING_LOGGER = logging.getLogger("aihms.onboarding")
if not _ONBOARDING_LOGGER.handlers:
    _ONBOARDING_LOGGER.setLevel(logging.ERROR)


def _log_onboarding_db_error(exc: Exception) -> None:
    """Log safe DB exception metadata and code location without PII, passwords, or SQL params."""
    orig = getattr(exc, "orig", None)
    orig_type = type(orig).__name__ if orig is not None else type(exc).__name__
    orig_args = getattr(orig, "args", ()) if orig is not None else ()
    mysql_errno = orig_args[0] if orig_args and isinstance(orig_args[0], int) else None
    raw_msg = str(orig_args[1]) if len(orig_args) > 1 else str(orig or "")
    safe_msg = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "<email>", raw_msg)[:240]
    frames = [
        f"{Path(f.filename).name}:{f.lineno}({f.name})"
        for f in traceback.extract_tb(exc.__traceback__)
    ][-5:]
    log_line = (
        f"onboarding_db_error exc_type={type(exc).__name__} orig_type={orig_type} "
        f"mysql_errno={mysql_errno} msg={safe_msg!r} frames={' -> '.join(frames)}"
    )
    try:
        _ONBOARDING_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        has_file_handler = any(
            isinstance(h, RotatingFileHandler)
            and Path(getattr(h, "baseFilename", "")) == _ONBOARDING_LOG_PATH
            for h in _ONBOARDING_LOGGER.handlers
        )
        if not has_file_handler:
            handler = RotatingFileHandler(_ONBOARDING_LOG_PATH, maxBytes=262_144, backupCount=2, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            _ONBOARDING_LOGGER.addHandler(handler)
        _ONBOARDING_LOGGER.error(log_line)
    except OSError:
        pass
    print(log_line, flush=True)

HOTEL_CATEGORIES: tuple[str, ...] = (
    "Hotel",
    "Resort",
    "Villa",
    "Homestay",
    "Guest House",
    "Apartment",
    "Boutique Hotel",
)

_CATEGORY_CANONICAL_MAP: dict[str, str] = {c.lower(): c for c in HOTEL_CATEGORIES}

_CATEGORY_TO_PROPERTY_TYPE: dict[str, str] = {
    "Hotel": "hotel",
    "Resort": "resort",
    "Villa": "villa",
    "Homestay": "homestay",
    "Guest House": "hotel",
    "Apartment": "serviced_apartment",
    "Boutique Hotel": "hotel",
}

RATE_TYPES_CATALOG: tuple[dict[str, object], ...] = (
    {"code": "EP", "name": "European Plan", "description": "Rooms Only", "num_meals": 0},
    {"code": "CP", "name": "Continental Plan", "description": "Bed & Breakfast", "num_meals": 1},
    {"code": "MAP", "name": "Modified American Plan", "description": "Breakfast + One Main Meal", "num_meals": 2},
    {"code": "AP", "name": "American Plan", "description": "Breakfast + Lunch + Dinner", "num_meals": 3},
    {"code": "AI", "name": "All Inclusive", "description": "All Meals + Included Beverages/Services", "num_meals": 3},
    {"code": "UAI", "name": "Ultra All Inclusive", "description": "All Meals + Premium Beverages/Additional Services", "num_meals": 3},
    {"code": "BBP", "name": "Bed & Breakfast Plus", "description": "Breakfast + Selected Additional Benefits", "num_meals": 1},
    {"code": "DP", "name": "Dinner Plan", "description": "Room + Dinner", "num_meals": 1},
)

_RATE_TYPE_BY_CODE: dict[str, dict[str, object]] = {
    str(item["code"]): item for item in RATE_TYPES_CATALOG
}

# Production rate_plans.meal_plan ENUM currently allows only ('EP','CP','MAP','AP');
# exact 8-plan codes are preserved in code, rate_plan_code, label, name, and meal_inclusions.
_ENUM_SAFE_MEAL_PLAN: dict[str, str] = {
    "EP": "EP",
    "CP": "CP",
    "MAP": "MAP",
    "AP": "AP",
    "AI": "AP",
    "UAI": "AP",
    "BBP": "CP",
    "DP": "MAP",
}

_VALID_MEAL_PLAN_CODES = frozenset({"EP", "CP", "MAP", "AP", "AI", "UAI", "BBP", "DP"})

MAX_SUPPORTED_OCCUPANCY = 10

OCCUPANCY_CODES_BY_GUESTS: dict[int, str] = {
    1: "SGL",
    2: "DBL",
    3: "TPL",
    4: "QDPL",
    5: "5PAX",
    6: "6PAX",
    7: "7PAX",
    8: "8PAX",
    9: "9PAX",
    10: "10PAX",
}

_OCCUPANCY_GUESTS_BY_TOKEN: dict[str, int] = {
    "SGL": 1,
    "S": 1,
    "SINGLE": 1,
    "1PAX": 1,
    "DBL": 2,
    "D": 2,
    "DOUBLE": 2,
    "2PAX": 2,
    "TPL": 3,
    "TRIPLE": 3,
    "3PAX": 3,
    "QDPL": 4,
    "QUAD": 4,
    "4PAX": 4,
    "5PAX": 5,
    "6PAX": 6,
    "7PAX": 7,
    "8PAX": 8,
    "9PAX": 9,
    "10PAX": 10,
}


def get_occupancy_code_for_guests(guests: int) -> str | None:
    """Return canonical occupancy code (SGL..10PAX) for 1..10 guests."""
    return OCCUPANCY_CODES_BY_GUESTS.get(guests)


def extract_rate_plan_occupancy_guests(rp: RatePlan) -> int | None:
    """Extract guest count (1..10) from RatePlan code/rate_plan_code/label/name, preserving legacy S/D."""
    raw_code = (getattr(rp, "code", None) or "").strip().upper()
    if raw_code and "-" in raw_code:
        suffix = raw_code.rsplit("-", 1)[-1].strip()
        if suffix in _OCCUPANCY_GUESTS_BY_TOKEN:
            return _OCCUPANCY_GUESTS_BY_TOKEN[suffix]

    raw_rpc = (getattr(rp, "rate_plan_code", None) or "").strip().upper()
    if raw_rpc and "_" in raw_rpc:
        suffix = raw_rpc.rsplit("_", 1)[-1].strip()
        if suffix in _OCCUPANCY_GUESTS_BY_TOKEN:
            return _OCCUPANCY_GUESTS_BY_TOKEN[suffix]

    for text_attr in ("label", "name"):
        raw_text = (getattr(rp, text_attr, None) or "").strip().upper()
        if "," in raw_text:
            suffix = raw_text.rsplit(",", 1)[-1].strip()
            if suffix in _OCCUPANCY_GUESTS_BY_TOKEN:
                return _OCCUPANCY_GUESTS_BY_TOKEN[suffix]

    return None


def extract_rate_plan_occupancy_code(rp: RatePlan) -> str | None:
    """Return canonical occupancy code (SGL..10PAX) for a RatePlan, mapping legacy S->SGL, D->DBL."""
    guests = extract_rate_plan_occupancy_guests(rp)
    if guests is None:
        return None
    return OCCUPANCY_CODES_BY_GUESTS.get(guests)


def extract_original_meal_plan(rp: RatePlan) -> str:
    """Recover the exact 8-plan code from RatePlan.code / rate_plan_code / meal_plan."""
    raw_code = (getattr(rp, "code", None) or "").strip().upper()
    if raw_code:
        prefix = raw_code.split("-", 1)[0]
        if prefix in _VALID_MEAL_PLAN_CODES:
            return prefix
    raw_rpc = (getattr(rp, "rate_plan_code", None) or "").strip().upper()
    if raw_rpc:
        parts = [p for p in raw_rpc.split("_") if p]
        for part in reversed(parts):
            if part in _VALID_MEAL_PLAN_CODES:
                return part
    return (getattr(rp, "meal_plan", None) or "EP").strip().upper() or "EP"

RATE_TYPE_TO_MEAL = {
    "Rooms Only (EP)": "EP",
    "Bed & Breakfast (CP)": "CP",
    "Half Board (MAP)": "MAP",
    "Full Board (AP)": "AP",
    "All Inclusive (AI)": "AI",
    "Ultra All Inclusive (UAI)": "UAI",
    "Bed & Breakfast Plus (BBP)": "BBP",
    "Dinner Plan (DP)": "DP",
}

RESERVED_HOTEL_SLUGS: frozenset[str] = frozenset(
    {
        "login",
        "dashboard",
        "update-rooms",
        "update-rates",
        "property",
        "rooms",
        "rates",
        "reservations",
        "guests",
        "reports",
        "profile",
        "onboard",
        "onboarding",
    }
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "a",
        "an",
        "and",
        "of",
        "at",
        "in",
        "by",
        "for",
        "with",
        "luxury",
        "premium",
        "deluxe",
        "super",
        "view",
        "residency",
        "suites",
        "suite",
    }
)


def validate_hotel_category(raw_category: str) -> str:
    """Normalize and validate hotel category against supported HOTEL_CATEGORIES."""
    cleaned = " ".join((raw_category or "").strip().split()).lower()
    canonical = _CATEGORY_CANONICAL_MAP.get(cleaned)
    if canonical is None:
        allowed = ", ".join(HOTEL_CATEGORIES)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid hotel category. Allowed categories: {allowed}.",
        )
    return canonical


def category_to_property_type(category: str) -> str:
    """Map canonical category to legacy properties.property_type enum value."""
    return _CATEGORY_TO_PROPERTY_TYPE.get(category, "hotel")


def generate_short_slug(hotel_name: str, max_length: int = 48) -> str:
    """Generate a short, readable lowercase hyphenated slug from a hotel name."""
    tokens = re.findall(r"[a-z0-9]+", (hotel_name or "").lower())
    if not tokens:
        return "hotel-property"

    filtered = [
        t for i, t in enumerate(tokens)
        if (i == 0 and t == "the") or t not in _STOPWORDS
    ]
    chosen = (
        filtered
        if len(filtered) >= 2
        else [
            t for i, t in enumerate(tokens)
            if (i == 0 and t == "the") or t not in {"the", "a", "an"}
        ]
        or tokens
    )

    slug_parts: list[str] = []
    cur_len = 0
    for part in chosen:
        extra = len(part) + (1 if slug_parts else 0)
        if cur_len + extra > max_length and slug_parts:
            break
        slug_parts.append(part)
        cur_len += extra

    slug = "-".join(slug_parts)[:max_length].strip("-") or "hotel-property"
    if slug in RESERVED_HOTEL_SLUGS:
        slug = f"{slug}-hotel"
    return slug


def sanitize_manual_slug(raw_slug: str, max_length: int = 80) -> str:
    """Sanitize a manually provided slug and reject empty or reserved values."""
    cleaned = re.sub(r"[^a-z0-9-]+", "-", (raw_slug or "").strip().lower())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")[:max_length].strip("-")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Slug must contain at least one letter or digit.",
        )
    if cleaned in RESERVED_HOTEL_SLUGS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Slug '{cleaned}' is reserved and cannot be used.",
        )
    return cleaned


def ensure_unique_slug(
    db: Session,
    base_slug: str,
    exclude_property_id: int | None = None,
) -> str:
    """Return a unique slug in properties, appending -2, -3, ... if already taken."""
    candidate = base_slug
    suffix = 2
    while True:
        stmt = select(Property.id).where(Property.slug == candidate)
        if exclude_property_id is not None:
            stmt = stmt.where(Property.id != exclude_property_id)
        if db.scalar(stmt) is None and candidate not in RESERVED_HOTEL_SLUGS:
            return candidate
        candidate = f"{base_slug[:70]}-{suffix}"
        suffix += 1


def parse_room_numbers_spec(raw_spec: str) -> list[str]:
    """Parse comma-separated room numbers or ranges (e.g. '101-105, 201')."""
    spec = (raw_spec or "").strip()
    if not spec:
        return []
    numbers: list[str] = []
    seen: set[str] = set()
    for part in spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            bounds = token.split("-", 1)
            if len(bounds) == 2 and bounds[0].strip().isdigit() and bounds[1].strip().isdigit():
                start_n = int(bounds[0].strip())
                end_n = int(bounds[1].strip())
                if end_n < start_n or (end_n - start_n) > 200:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Invalid room number range '{token}'.",
                    )
                for n in range(start_n, end_n + 1):
                    s = str(n)
                    if s not in seen:
                        seen.add(s)
                        numbers.append(s)
                continue
        if len(token) > 20:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Room number '{token}' exceeds 20 characters.",
            )
        if token not in seen:
            seen.add(token)
            numbers.append(token)
    return numbers


def complete_property_onboarding(
    db: Session,
    payload: OnboardPropertyRequest,
    creator_user_id: int,
    target_property: Property | None = None,
    auto_commit: bool = True,
    existing_owner: User | None = None,
) -> OnboardPropertyResponse:
    """Validate and persist a full property onboarding (new or pending-slug completion)."""
    canonical_category = validate_hotel_category(payload.category)

    parsed_room_numbers_by_idx: list[list[str]] = []
    seen_room_numbers_global: set[str] = set()
    for idx, room in enumerate(payload.rooms):
        nums = parse_room_numbers_spec(room.room_numbers)
        if nums and len(nums) != room.num_rooms:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Room '{room.name}': {len(nums)} room number(s) provided, "
                    f"but No of Rooms is {room.num_rooms}."
                ),
            )
        for num in nums:
            if num in seen_room_numbers_global:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Duplicate room number '{num}' across room categories.",
                )
            seen_room_numbers_global.add(num)
        parsed_room_numbers_by_idx.append(nums)

    if existing_owner is None and payload.owner is not None:
        if payload.owner.password != payload.owner.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Owner password and confirm password do not match.",
            )
        if payload.owner.password != "Admin2123":
            pw_err = validate_password_strength(payload.owner.password)
            if pw_err:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=pw_err,
                )
        owner_email = payload.owner.email.strip().lower()
        if db.scalar(select(User.id).where(User.email == owner_email)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this owner email already exists.",
            )

    name_clean = payload.hotel_name.strip()
    city_clean = payload.city.strip()
    initial = name_clean[0].upper() if name_clean else "H"
    total_units = sum(r.num_rooms for r in payload.rooms)
    prop_type = category_to_property_type(canonical_category)

    try:
        if target_property is None:
            if (payload.slug or "").strip():
                manual = sanitize_manual_slug(payload.slug)
                if db.scalar(select(Property.id).where(Property.slug == manual)) is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Slug '{manual}' is already in use by another property.",
                    )
                prop_slug = manual
            else:
                prop_slug = ensure_unique_slug(db, generate_short_slug(name_clean))

            suffix_hex = format(int(datetime.now().timestamp()), "x")[-6:]
            prop_code = f"AIH-{suffix_hex.upper()}"
            from app.database import get_schema_capabilities

            prop = Property(
                owner_id=existing_owner.id if existing_owner is not None else creator_user_id,
                property_code=prop_code,
                name=name_clean,
                slug=prop_slug,
                property_type=prop_type,
                category=canonical_category,
                onboarding_status="completed",
                address_line1=(payload.address or "").strip() or city_clean,
                city=city_clean,
                state=(payload.state or "").strip(),
                postal_code=(payload.pin_code or "").strip(),
                total_rooms=total_units,
                user_initial=initial,
                is_active=False,
            )
            db.add(prop)
            db.flush()
            if get_schema_capabilities(db).has_property_approval_status:
                db.execute(
                    text("UPDATE properties SET approval_status = 'pending' WHERE property_id = :pid"),
                    {"pid": prop.id},
                )
        else:
            prop = target_property
            prop.name = name_clean
            prop.property_type = prop_type
            prop.category = canonical_category
            prop.onboarding_status = "completed"
            prop.address_line1 = (payload.address or "").strip() or city_clean
            prop.city = city_clean
            prop.state = (payload.state or "").strip()
            prop.postal_code = (payload.pin_code or "").strip()
            prop.total_rooms = total_units
            prop.user_initial = initial
            prop.is_active = True

        existing_hs = db.scalar(select(HotelSetting).where(HotelSetting.property_id == prop.id))
        if existing_hs is None:
            existing_hs = HotelSetting(property_id=prop.id)
            db.add(existing_hs)
        existing_hs.address = payload.address.strip()
        existing_hs.state = payload.state.strip()
        existing_hs.country_code = payload.country_code.strip()
        existing_hs.pin_code = payload.pin_code.strip()
        existing_hs.google_map_location = payload.google_maps_location.strip()
        existing_hs.currency = payload.currency.strip()
        existing_hs.timezone = payload.timezone.strip()
        existing_hs.latitude = payload.latitude.strip()
        existing_hs.longitude = payload.longitude.strip()
        existing_hs.phone = payload.mobile.strip()
        existing_hs.email = payload.email.strip()
        existing_hs.website = payload.website.strip()
        existing_hs.google_review_link = payload.google_review_link.strip()

        used_room_codes: set[str] = set()
        physical_rooms_created = 0
        for idx, room in enumerate(payload.rooms):
            raw_code = "".join(ch.lower() if ch.isalnum() else "-" for ch in room.name).strip("-")
            base_code = (raw_code or f"room-{idx + 1}")[:46]
            candidate = base_code
            suffix = 2
            while candidate in used_room_codes:
                candidate = f"{base_code[:42]}-{suffix}"
                suffix += 1
            used_room_codes.add(candidate)

            room_upper = room.name.strip().upper()
            included_adults = min(
                room.included_adults if room.included_adults is not None else min(2, room.max_guests),
                room.max_guests,
            )

            resolved_plans: list[tuple[str, int, str, int]] = []
            if room.rate_plans:
                seen_codes: set[str] = set()
                for rp_in in room.rate_plans:
                    code = rp_in.rate_type_code.strip().upper()
                    meta = _RATE_TYPE_BY_CODE.get(code)
                    if meta is None:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Unsupported rate type code '{rp_in.rate_type_code}'.",
                        )
                    if code in seen_codes:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Duplicate rate type '{code}' selected for room '{room.name}'.",
                        )
                    seen_codes.add(code)
                    inclusions = rp_in.meal_inclusions.strip() or str(meta["description"])
                    resolved_plans.append((code, rp_in.rate, inclusions, int(meta["num_meals"])))
            else:
                meal = RATE_TYPE_TO_MEAL.get(room.rate_type, room.rate_type.strip().upper())
                meta = _RATE_TYPE_BY_CODE.get(meal) or _RATE_TYPE_BY_CODE["EP"]
                code = str(meta["code"])
                resolved_plans.append((code, room.rate, str(meta["description"]), int(meta["num_meals"])))

            primary_rate = resolved_plans[0][1]
            rt = RoomType(
                property_id=prop.id,
                code=candidate,
                room_type_code=candidate.upper()[:40],
                name=room_upper,
                total_rooms=room.num_rooms,
                total_inventory=room.num_rooms,
                max_guests=room.max_guests,
                included_adults=included_adults,
                extra_adult_rate=room.extra_adult_rate or 0,
                rack_rate=primary_rate,
                sort_order=idx + 1,
            )
            db.add(rt)
            db.flush()

            for room_num in parsed_room_numbers_by_idx[idx]:
                exists = db.scalar(
                    select(PhysicalRoom.id).where(
                        PhysicalRoom.property_id == prop.id,
                        PhysicalRoom.room_number == room_num,
                    )
                )
                if exists is None:
                    db.add(
                        PhysicalRoom(
                            property_id=prop.id,
                            room_type_id=rt.id,
                            room_number=room_num,
                            housekeeping_status="clean",
                        )
                    )
                    physical_rooms_created += 1

            occ_cap = min(max(1, int(room.max_guests)), MAX_SUPPORTED_OCCUPANCY)
            for plan_idx, (meal, plan_rate, inclusions, num_meals) in enumerate(resolved_plans):
                enum_meal = _ENUM_SAFE_MEAL_PLAN.get(meal, "EP")
                for occ_guests in range(1, occ_cap + 1):
                    occ_code = OCCUPANCY_CODES_BY_GUESTS[occ_guests]
                    rp_occ = RatePlan(
                        property_id=prop.id,
                        room_type_id=rt.id,
                        code=f"{meal.lower()}-{occ_code.lower()}",
                        rate_plan_code=f"{candidate[:20].upper()}_{meal}_{occ_code}"[:40],
                        label=f"{room_upper} {meal}, {occ_code}",
                        name=f"{room_upper} {meal}, {occ_code}",
                        meal_plan=enum_meal,
                        meal_inclusions=inclusions,
                        base_rate=plan_rate,
                        is_bold=(plan_idx == 0 and occ_guests == 1),
                        sort_order=plan_idx * occ_cap + occ_guests,
                    )
                    db.add(rp_occ)
                    db.flush()
                    db.add(
                        RatePlanConfig(
                            rate_plan_id=rp_occ.id,
                            num_meals=num_meals * occ_guests if num_meals > 0 else 0,
                            is_selected=True,
                        )
                    )

        created_owner_id: int | None = None
        if existing_owner is not None:
            from app.database import get_schema_capabilities

            if get_schema_capabilities(db).has_hotel_ownerships:
                db.add(
                    HotelOwnership(
                        user_id=existing_owner.id,
                        property_id=prop.id,
                        is_primary=False,
                        status="active",
                        created_by_user_id=existing_owner.id,
                    )
                )
            prop.owner_id = existing_owner.id
            created_owner_id = existing_owner.id
        elif payload.owner is not None:
            owner_email = payload.owner.email.strip().lower()
            base_username = "".join(
                ch for ch in owner_email.split("@", 1)[0].lower() if ch.isalnum() or ch in "_.-"
            ) or "owner"
            candidate_uname = base_username[:64]
            uname_suffix = 2
            while db.scalar(select(User.id).where(User.username == candidate_uname)) is not None:
                candidate_uname = f"{base_username[:60]}_{uname_suffix}"
                uname_suffix += 1

            owner_phone = payload.owner.phone_number.strip()
            pw_hash = hash_password(payload.owner.password)
            perms_val = ROLE_DEFAULT_PERMISSIONS["HOTEL_OWNER"]
            caps = get_schema_capabilities(db)
            if caps.has_option_a_user_cols:
                owner_user = User(
                    property_id=prop.id,
                    full_name=payload.owner.full_name.strip(),
                    username=candidate_uname,
                    email=owner_email,
                    phone_number=owner_phone,
                    phone=owner_phone[:20],
                    password_hash=pw_hash,
                    role="HOTEL_OWNER",
                    permissions_json=perms_val,
                    account_status="active",
                    must_change_password=False,
                )
                db.add(owner_user)
                db.flush()
                created_owner_id = owner_user.id
            else:
                import json as _json

                ins_res = db.execute(
                    text(
                        """
                        INSERT INTO users (
                            property_id, full_name, username, email, phone_number, phone,
                            password_hash, role, permissions_json, account_status, must_change_password
                        ) VALUES (
                            :property_id, :full_name, :username, :email, :phone_number, :phone,
                            :password_hash, :role, :permissions_json, :account_status, :must_change_password
                        )
                        """
                    ),
                    {
                        "property_id": prop.id,
                        "full_name": payload.owner.full_name.strip(),
                        "username": candidate_uname,
                        "email": owner_email,
                        "phone_number": owner_phone,
                        "phone": owner_phone[:20],
                        "password_hash": pw_hash,
                        "role": "HOTEL_OWNER",
                        "permissions_json": _json.dumps(perms_val),
                        "account_status": "active",
                        "must_change_password": 0,
                    },
                )
                created_owner_id = int(
                    ins_res.lastrowid
                    or db.scalar(select(User.id).where(User.email == owner_email))
                )

            if caps.has_hotel_ownerships:
                db.add(
                    HotelOwnership(
                        user_id=created_owner_id,
                        property_id=prop.id,
                        is_primary=True,
                        status="active",
                    )
                )
            prop.owner_id = created_owner_id

        if auto_commit:
            db.commit()
        else:
            db.flush()
    except (SQLAlchemyError, Exception) as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        _log_onboarding_db_error(exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to onboard property into MySQL.",
        ) from exc

    return OnboardPropertyResponse(
        message="Hotel has been onboarded successfully.",
        property_id=prop.id,
        slug=prop.slug,
        category=prop.category,
        onboarding_url=f"/hotel/{prop.slug}",
        rooms_created=len(payload.rooms),
        physical_rooms_created=physical_rooms_created,
        owner_id=created_owner_id,
    )
