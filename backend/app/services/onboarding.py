"""Shared hotel slug generation, category validation, and property onboarding helpers."""

from datetime import datetime
import re
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import (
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

RATE_TYPE_TO_MEAL = {
    "Rooms Only (EP)": "EP",
    "Bed & Breakfast (CP)": "CP",
    "Half Board (MAP)": "MAP",
    "Full Board (AP)": "AP",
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

    filtered = [t for t in tokens if t not in _STOPWORDS]
    chosen = filtered if len(filtered) >= 2 else [t for t in tokens if t not in {"the", "a", "an"}] or tokens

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

    if payload.owner is not None:
        if payload.owner.password != payload.owner.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Owner password and confirm password do not match.",
            )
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
            prop = Property(
                owner_id=creator_user_id,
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
                is_active=True,
            )
            db.add(prop)
            db.flush()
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
            base_code = raw_code or f"room-{idx + 1}"
            candidate = base_code
            suffix = 2
            while candidate in used_room_codes:
                candidate = f"{base_code}-{suffix}"
                suffix += 1
            used_room_codes.add(candidate)

            room_upper = room.name.strip().upper()
            rt = RoomType(
                property_id=prop.id,
                code=candidate,
                room_type_code=candidate.upper()[:40],
                name=room_upper,
                total_rooms=room.num_rooms,
                total_inventory=room.num_rooms,
                rack_rate=room.rate,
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

            meal = RATE_TYPE_TO_MEAL.get(room.rate_type, "EP")
            rp_single = RatePlan(
                property_id=prop.id,
                room_type_id=rt.id,
                code=f"{meal.lower()}-s",
                rate_plan_code=f"{candidate[:20].upper()}_{meal}_S",
                label=f"{room_upper} {meal}, S",
                name=f"{room_upper} {meal}, S",
                meal_plan=meal,
                base_rate=room.rate,
                is_bold=True,
                sort_order=1,
            )
            db.add(rp_single)
            db.flush()
            db.add(RatePlanConfig(rate_plan_id=rp_single.id, num_meals=1 if meal == "CP" else 0))

            if room.max_guests >= 2:
                double_rate = room.rate + (room.extra_adult_rate or 0)
                rp_double = RatePlan(
                    property_id=prop.id,
                    room_type_id=rt.id,
                    code=f"{meal.lower()}-d",
                    rate_plan_code=f"{candidate[:20].upper()}_{meal}_D",
                    label=f"{room_upper} {meal}, D",
                    name=f"{room_upper} {meal}, D",
                    meal_plan=meal,
                    base_rate=double_rate,
                    is_bold=False,
                    sort_order=2,
                )
                db.add(rp_double)
                db.flush()
                db.add(
                    RatePlanConfig(
                        rate_plan_id=rp_double.id,
                        num_meals=2 if meal == "CP" else 0,
                        increment_amt=room.extra_adult_rate or 0,
                    )
                )

        created_owner_id: int | None = None
        if payload.owner is not None:
            owner_email = payload.owner.email.strip().lower()
            base_username = "".join(
                ch for ch in owner_email.split("@", 1)[0].lower() if ch.isalnum() or ch in "_.-"
            ) or "owner"
            candidate_uname = base_username[:64]
            uname_suffix = 2
            while db.scalar(select(User.id).where(User.username == candidate_uname)) is not None:
                candidate_uname = f"{base_username[:60]}_{uname_suffix}"
                uname_suffix += 1

            owner_user = User(
                property_id=prop.id,
                full_name=payload.owner.full_name.strip(),
                username=candidate_uname,
                email=owner_email,
                phone_number=payload.owner.phone_number.strip(),
                password_hash=hash_password(payload.owner.password),
                role="hotel_owner",
                permissions_json=ROLE_DEFAULT_PERMISSIONS["hotel_owner"],
                account_status="active",
            )
            db.add(owner_user)
            db.flush()
            prop.owner_id = owner_user.id
            created_owner_id = owner_user.id

        if auto_commit:
            db.commit()
        else:
            db.flush()
    except SQLAlchemyError as exc:
        db.rollback()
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
