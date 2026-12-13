"""API endpoints for Settings (Hotel Details, Bookings, RatePlans, WhatsApp)."""

import hashlib
import hmac
import os
import re
from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.security import (
    ROLE_DEFAULT_PERMISSIONS,
    get_current_user,
    hash_password,
    require_permission,
    require_roles,
    validate_password_strength,
)
from app.models import (
    HotelSetting,
    PhysicalRoom,
    Property,
    RatePlan,
    RatePlanConfig,
    RoomType,
    User,
    UserAccount,
)
from app.schemas import (
    BookingsSettingUpdateRequest,
    ChangePasswordRequest,
    HotelDetailsUpdateRequest,
    HotelSettingsOut,
    OnboardPropertyRequest,
    OnboardPropertyResponse,
    RateplanConfigUpdateRequest,
    RoomInventoryTypeOut,
    RateplanSettingRow,
    SaveRateplansRequest,
    SettingsMessageResponse,
    SettingsResponse,
    UserProfileOut,
)

router = APIRouter(prefix="/api/settings", tags=["Settings"])

OCC_FULL_TO_CODE = {
    "Single": "S",
    "Double": "D",
    "Triple": "T",
    "Quad": "Q",
    "S": "S",
    "D": "D",
    "T": "T",
    "Q": "Q",
}

OCC_CODE_TO_FULL = {
    "S": "Single",
    "D": "Double",
    "T": "Triple",
    "Q": "Quad",
}


def _get_or_create_settings(db: Session) -> tuple[Property, HotelSetting]:
    """Fetch active property and lazily initialize its hotel_settings row."""
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No property configured in database.",
        )

    cfg = db.scalar(select(HotelSetting).where(HotelSetting.property_id == prop.id))
    if cfg is None:
        cfg = HotelSetting(
            property_id=prop.id,
            address="94 PWD ROAD BEHIND ADITHYA HOSPITAL CHETTIKULAM",
            state="Kerala",
            country_code="IN",
            pin_code="695526",
            google_map_location="",
            currency="INR",
            timezone="Asia/Kolkata",
            latitude="",
            longitude="",
            phone="+919094777723",
            email="sreedevgroups@gmail.com",
            website="",
            google_review_link="",
            bank_name="",
            account_name="",
            account_no="",
            ifsc_code="",
            show_ota_breakup=True,
            delink_base_rate=False,
            whatsapp_connected=False,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return prop, cfg


def _serialize_hotel(prop: Property, cfg: HotelSetting) -> HotelSettingsOut:
    return HotelSettingsOut(
        property_id=prop.id,
        name=prop.name,
        city=prop.city,
        user_initial=prop.user_initial or "H",
        address=cfg.address,
        state=cfg.state,
        country_code=cfg.country_code,
        pin_code=cfg.pin_code,
        google_map_location=cfg.google_map_location,
        currency=cfg.currency,
        timezone=cfg.timezone,
        latitude=cfg.latitude,
        longitude=cfg.longitude,
        phone=cfg.phone,
        email=cfg.email,
        website=cfg.website,
        google_review_link=cfg.google_review_link,
        bank_name=cfg.bank_name,
        account_name=cfg.account_name,
        account_no=cfg.account_no,
        ifsc_code=cfg.ifsc_code,
        show_ota_breakup=cfg.show_ota_breakup,
        delink_base_rate=cfg.delink_base_rate,
        whatsapp_connected=cfg.whatsapp_connected,
    )


def _parse_plan_label(label: str, room_name: str, code: str) -> tuple[str, str]:
    suffix = label
    if suffix.upper().startswith(room_name.upper()):
        suffix = suffix[len(room_name):].strip()
    if "," in suffix:
        meal, occ = suffix.split(",", 1)
        return meal.strip() or code.upper(), occ.strip() or "S"
    parts = code.split("-")
    if len(parts) == 2:
        return parts[0].upper(), parts[1].upper()
    return suffix or code.upper(), "S"


@router.get("", response_model=SettingsResponse)
def get_settings(
    _user: User = Depends(require_permission("settings")),
    db: Session = Depends(get_db),
) -> SettingsResponse:
    """Load Hotel Details, Bookings config, Rooms, and RatePlans from MySQL."""
    prop, cfg = _get_or_create_settings(db)

    room_types = list(
        db.scalars(
            select(RoomType)
            .where(RoomType.property_id == prop.id)
            .options(selectinload(RoomType.rate_plans))
            .order_by(RoomType.sort_order, RoomType.id)
        )
    )

    plan_ids = [rp.id for rt in room_types for rp in rt.rate_plans]
    config_map: dict[int, RatePlanConfig] = {}
    if plan_ids:
        for rc in db.scalars(
            select(RatePlanConfig).where(RatePlanConfig.rate_plan_id.in_(plan_ids))
        ):
            config_map[rc.rate_plan_id] = rc

    room_outputs: list[RoomInventoryTypeOut] = []
    plan_rows: list[RateplanSettingRow] = []

    all_plans: list[tuple[RoomType, RatePlan]] = []
    for rt in room_types:
        rt_code = rt.code or rt.room_type_code or f"RT-{rt.id}"
        rt_total = rt.total_rooms if rt.total_rooms is not None else (rt.total_inventory or 0)
        room_outputs.append(
            RoomInventoryTypeOut(id=rt_code, name=rt.name, total_rooms=rt_total)
        )
        for rp in rt.rate_plans:
            all_plans.append((rt, rp))

    all_plans.sort(key=lambda pair: (pair[1].sort_order or 0, pair[1].id))
    master_rate = (
        (all_plans[0][1].base_rate if all_plans[0][1].base_rate is not None else int(all_plans[0][0].rack_rate or 0))
        if all_plans
        else 0
    )

    for idx, (rt, rp) in enumerate(all_plans):
        rt_code = rt.code or rt.room_type_code or f"RT-{rt.id}"
        rp_code = rp.code or rp.rate_plan_code or f"RP-{rp.id}"
        rp_label = rp.label or rp.name or rp.meal_plan or rp_code
        rp_base_rate = rp.base_rate if rp.base_rate is not None else int(rt.rack_rate or 0)
        meal_id, occ_code = _parse_plan_label(rp_label, rt.name, rp_code)
        rc = config_map.get(rp.id)
        inc = rc.increment_amt if rc else (0 if idx == 0 else rp_base_rate - master_rate)
        ratio_val = float(rc.ratio) if rc else 1.0
        plan_rows.append(
            RateplanSettingRow(
                id=rp.id,
                code=rp_code,
                room_id=rt_code,
                occupancy=OCC_CODE_TO_FULL.get(occ_code.upper(), "Single"),
                mealplan_id=meal_id,
                colour_code=rc.colour_code if rc else "",
                num_meals=rc.num_meals if rc else (1 if occ_code.upper() == "S" else 2),
                base_rate=rp_base_rate,
                increment_amt=inc,
                ratio=ratio_val,
                is_selected=rc.is_selected if rc else True,
            )
        )

    return SettingsResponse(
        hotel=_serialize_hotel(prop, cfg),
        rooms=room_outputs,
        rateplans=plan_rows,
    )


@router.put("/hotel", response_model=SettingsMessageResponse)
def update_hotel_details(
    payload: HotelDetailsUpdateRequest,
    _user: User = Depends(require_permission("settings")),
    db: Session = Depends(get_db),
) -> SettingsMessageResponse:
    """Save Hotel Details to MySQL properties and hotel_settings tables."""
    prop, cfg = _get_or_create_settings(db)

    prop.name = payload.name.strip()
    prop.city = payload.city.strip()

    cfg.address = payload.address.strip()
    cfg.state = payload.state.strip()
    cfg.country_code = payload.country_code.strip()
    cfg.pin_code = payload.pin_code.strip()
    cfg.google_map_location = payload.google_map_location.strip()
    cfg.currency = payload.currency.strip()
    cfg.timezone = payload.timezone.strip()
    cfg.latitude = payload.latitude.strip()
    cfg.longitude = payload.longitude.strip()
    cfg.phone = payload.phone.strip()
    cfg.email = payload.email.strip()
    cfg.website = payload.website.strip()
    cfg.google_review_link = payload.google_review_link.strip()
    cfg.bank_name = payload.bank_name.strip()
    cfg.account_name = payload.account_name.strip()
    cfg.account_no = payload.account_no.strip()
    cfg.ifsc_code = payload.ifsc_code.strip()

    try:
        db.commit()
        db.refresh(prop)
        db.refresh(cfg)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save hotel details.",
        ) from exc

    return SettingsMessageResponse(
        message="Hotel details saved successfully",
        hotel=_serialize_hotel(prop, cfg),
    )


@router.put("/bookings", response_model=SettingsMessageResponse)
def update_bookings_settings(
    payload: BookingsSettingUpdateRequest,
    _user: User = Depends(require_permission("settings")),
    db: Session = Depends(get_db),
) -> SettingsMessageResponse:
    """Save Bookings settings (Show OTA Breakup) to MySQL."""
    prop, cfg = _get_or_create_settings(db)
    cfg.show_ota_breakup = payload.show_ota_breakup
    db.commit()
    db.refresh(cfg)
    return SettingsMessageResponse(
        message="Bookings settings saved successfully",
        hotel=_serialize_hotel(prop, cfg),
    )


@router.put("/rateplan-config", response_model=SettingsMessageResponse)
def update_rateplan_config(
    payload: RateplanConfigUpdateRequest,
    _user: User = Depends(require_permission("settings")),
    db: Session = Depends(get_db),
) -> SettingsMessageResponse:
    """Save Configure Rateplan Setting (Delink from Base Rate) to MySQL."""
    prop, cfg = _get_or_create_settings(db)
    cfg.delink_base_rate = payload.delink_base_rate
    db.commit()
    db.refresh(cfg)
    return SettingsMessageResponse(
        message="Rateplan configuration saved successfully",
        hotel=_serialize_hotel(prop, cfg),
    )


@router.put("/rateplans", response_model=SettingsMessageResponse)
def save_rateplans(
    payload: SaveRateplansRequest,
    _user: User = Depends(require_permission("settings")),
    db: Session = Depends(get_db),
) -> SettingsMessageResponse:
    """Save ordered rate plans and rate plan metadata into MySQL."""
    prop, cfg = _get_or_create_settings(db)

    room_types = list(
        db.scalars(select(RoomType).where(RoomType.property_id == prop.id))
    )
    rooms_by_code = {rt.code: rt for rt in room_types}
    room_ids = [rt.id for rt in room_types]

    existing_plans = list(
        db.scalars(select(RatePlan).where(RatePlan.room_type_id.in_(room_ids)))
    )
    existing_by_id = {rp.id: rp for rp in existing_plans}

    seen_codes: set[tuple[int, str]] = set()
    kept_ids: set[int] = set()

    try:
        # Delete removed rows first and assign temporary unique codes on kept existing rows
        # so reordering or swapping codes within the same room type cannot collide mid-batch.
        requested_existing_ids = {
            row.id for row in payload.rateplans if row.id is not None and row.id in existing_by_id
        }
        for old_id, old_rp in existing_by_id.items():
            if old_id not in requested_existing_ids:
                db.delete(old_rp)
        db.flush()

        for old_id in requested_existing_ids:
            existing_by_id[old_id].code = f"__tmp_{old_id}"
        db.flush()

        for idx, row in enumerate(payload.rateplans):
            rt = rooms_by_code.get(row.room_id)
            if rt is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Unknown room type '{row.room_id}'.",
                )

            occ_code = OCC_FULL_TO_CODE.get(row.occupancy, row.occupancy[:1].upper())
            meal_clean = row.mealplan_id.strip().upper()
            label = f"{rt.name} {meal_clean}, {occ_code}"

            base_code = f"{meal_clean.lower()}-{occ_code.lower()}"
            candidate_code = base_code
            suffix_num = 2
            while (rt.id, candidate_code) in seen_codes:
                candidate_code = f"{base_code}-{suffix_num}"
                suffix_num += 1
            seen_codes.add((rt.id, candidate_code))

            rp = existing_by_id.get(row.id) if row.id else None
            if rp is not None:
                rp.room_type_id = rt.id
                rp.code = candidate_code
                rp.label = label
                rp.base_rate = row.base_rate
                rp.is_bold = idx == 0
                rp.sort_order = idx + 1
            else:
                rp = RatePlan(
                    room_type_id=rt.id,
                    code=candidate_code,
                    label=label,
                    base_rate=row.base_rate,
                    is_bold=idx == 0,
                    sort_order=idx + 1,
                )
                db.add(rp)
                db.flush()

            kept_ids.add(rp.id)

            rc = db.scalar(
                select(RatePlanConfig).where(RatePlanConfig.rate_plan_id == rp.id)
            )
            if rc is None:
                rc = RatePlanConfig(rate_plan_id=rp.id)
                db.add(rc)
            rc.colour_code = row.colour_code.strip()
            rc.num_meals = row.num_meals
            rc.increment_amt = row.increment_amt
            rc.ratio = Decimal(str(row.ratio))
            rc.is_selected = row.is_selected

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot delete a rate plan that is referenced by existing bookings or duplicate plan codes.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save rate plans to MySQL.",
        ) from exc

    return SettingsMessageResponse(
        message="Rate plans saved successfully",
        hotel=_serialize_hotel(prop, cfg),
    )


RATE_TYPE_TO_MEAL = {
    "Rooms Only (EP)": "EP",
    "Bed & Breakfast (CP)": "CP",
    "Rooms + Breakfast (CP)": "CP",
    "Half Board (MAP)": "MAP",
    "Rooms + Two Meals (MAP)": "MAP",
    "Full Board (AP)": "AP",
    "Rooms + All Meals (AP)": "AP",
}


_ROOM_RANGE_RE = re.compile(r"^([A-Za-z-]*?)(\d+)\s*-\s*([A-Za-z-]*?)(\d+)$")


def _parse_room_numbers(raw: str) -> list[str]:
    """Parse comma-separated room numbers or ranges (e.g. '101-105, 201') without inventing values."""
    text_val = (raw or "").strip()
    if not text_val:
        return []

    parsed: list[str] = []
    for part in text_val.split(","):
        token = part.strip()
        if not token:
            continue
        m = _ROOM_RANGE_RE.match(token)
        if m:
            p1, d1, p2, d2 = m.groups()
            if p1 != p2:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid room number range '{token}'.",
                )
            start_num, end_num = int(d1), int(d2)
            if end_num < start_num or (end_num - start_num + 1) > 500:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid room number range '{token}'.",
                )
            width = len(d1) if (len(d1) == len(d2) and d1.startswith("0")) else 0
            for num in range(start_num, end_num + 1):
                formatted = f"{p1}{str(num).zfill(width) if width else num}"
                if len(formatted) > 20:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Room number '{formatted}' exceeds 20 characters.",
                    )
                parsed.append(formatted)
        else:
            if len(token) > 20:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Room number '{token}' exceeds 20 characters.",
                )
            parsed.append(token)
    return parsed


@router.post(
    "/onboard-property",
    response_model=OnboardPropertyResponse,
    status_code=status.HTTP_201_CREATED,
)
def onboard_new_property(
    payload: OnboardPropertyRequest,
    _user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> OnboardPropertyResponse:
    """Create a new hotel property, its settings, room types, physical rooms, and initial rate plans in MySQL."""
    # Pre-parse and validate room numbers across the entire property before opening writes.
    seen_room_numbers: set[str] = set()
    parsed_room_numbers_by_idx: list[list[str]] = []
    for room in payload.rooms:
        nums = _parse_room_numbers(room.room_numbers)
        for rn in nums:
            key = rn.lower()
            if key in seen_room_numbers:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Duplicate room number '{rn}' in onboarding payload.",
                )
            seen_room_numbers.add(key)
        parsed_room_numbers_by_idx.append(nums)
    if payload.owner is not None:
        owner_email = payload.owner.email.strip().lower()
        if payload.owner.password != payload.owner.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Owner Password and Confirm Password do not match.",
            )
        pw_err = validate_password_strength(payload.owner.password)
        if pw_err:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=pw_err,
            )
        if db.scalar(select(User.id).where(User.email == owner_email)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this owner email already exists.",
            )

    name_clean = payload.hotel_name.strip()
    city_clean = payload.city.strip()
    initial = name_clean[0].upper() if name_clean else "H"
    raw_slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name_clean).strip("-") or "property"
    suffix_hex = format(int(datetime.now().timestamp()), "x")[-6:]
    prop_slug = f"{raw_slug[:150]}-{suffix_hex}"
    prop_code = f"AIH-{suffix_hex.upper()}"
    total_units = sum(r.num_rooms for r in payload.rooms)

    try:
        new_prop = Property(
            owner_id=_user.id,
            property_code=prop_code,
            name=name_clean,
            slug=prop_slug,
            address_line1=(payload.address or "").strip() or city_clean,
            city=city_clean,
            state=(payload.state or "").strip(),
            postal_code=(payload.pin_code or "").strip(),
            total_rooms=total_units,
            user_initial=initial,
        )
        db.add(new_prop)
        db.flush()

        db.add(
            HotelSetting(
                property_id=new_prop.id,
                address=payload.address.strip(),
                state=payload.state.strip(),
                country_code=payload.country_code.strip(),
                pin_code=payload.pin_code.strip(),
                google_map_location=payload.google_maps_location.strip(),
                currency=payload.currency.strip(),
                timezone=payload.timezone.strip(),
                latitude=payload.latitude.strip(),
                longitude=payload.longitude.strip(),
                phone=payload.mobile.strip(),
                email=payload.email.strip(),
                website=payload.website.strip(),
                google_review_link=payload.google_review_link.strip(),
            )
        )

        used_room_codes: set[str] = set()
        physical_rooms_created = 0
        for idx, room in enumerate(payload.rooms):
            raw_slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in room.name).strip("-")
            slug = raw_slug or f"room-{idx + 1}"
            candidate = slug
            suffix = 2
            while candidate in used_room_codes:
                candidate = f"{slug}-{suffix}"
                suffix += 1
            used_room_codes.add(candidate)

            room_upper = room.name.strip().upper()
            rt = RoomType(
                property_id=new_prop.id,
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
                        PhysicalRoom.property_id == new_prop.id,
                        PhysicalRoom.room_number == room_num,
                    )
                )
                if exists is None:
                    db.add(
                        PhysicalRoom(
                            property_id=new_prop.id,
                            room_type_id=rt.id,
                            room_number=room_num,
                            housekeeping_status="clean",
                        )
                    )
                    physical_rooms_created += 1

            meal = RATE_TYPE_TO_MEAL.get(room.rate_type, "EP")
            rp_single = RatePlan(
                property_id=new_prop.id,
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
                    property_id=new_prop.id,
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
                property_id=new_prop.id,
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
            new_prop.owner_id = owner_user.id
            created_owner_id = owner_user.id

        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to onboard new property into MySQL.",
        ) from exc

    return OnboardPropertyResponse(
        message="Hotel has been onboarded successfully.",
        property_id=new_prop.id,
        rooms_created=len(payload.rooms),
        physical_rooms_created=physical_rooms_created,
        owner_id=created_owner_id,
    )


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    if ":" not in stored_hash:
        return False
    salt_hex, expected_hex = stored_hash.split(":", 1)
    candidate = _hash_password(password, salt_hex).split(":", 1)[1]
    return hmac.compare_digest(candidate, expected_hex)


def _get_or_create_user(db: Session, prop_id: int) -> UserAccount:
    user = db.scalar(select(UserAccount).where(UserAccount.property_id == prop_id))
    if user is None:
        user = UserAccount(property_id=prop_id, username="demo_aihms", password_hash="")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@router.get("/profile", response_model=UserProfileOut)
def get_user_profile(
    user: User = Depends(get_current_user),
) -> UserProfileOut:
    """Return active username for the Navbar profile dropdown."""
    return UserProfileOut(username=user.username)


@router.post("/change-password", response_model=SettingsMessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettingsMessageResponse:
    """Validate and update user password hash in MySQL."""
    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password and confirm password do not match.",
        )

    prop, _ = _get_or_create_settings(db)
    user = _get_or_create_user(db, prop.id)

    if user.password_hash and not _verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Current password is incorrect.",
        )

    user.password_hash = _hash_password(payload.new_password)
    db.commit()
    return SettingsMessageResponse(message="Password successfully changed.")
