"""Phase A PMS Enhancements: Remarks, Occupied Guests, Guest Photos, ID Documents, and Booking Through."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Booking, GuestIdDocument, PhysicalRoom, Property, ReservationGuest, ReservationRemark, RoomType, User
from app.security import get_current_session, require_permission
from app.services.private_storage import (
    ALLOWED_DOC_MIMES,
    ALLOWED_PHOTO_MIMES,
    delete_private_file,
    resolve_private_file,
    save_private_file,
)
from app.services.sub_users import resolve_hotel_context

router = APIRouter(prefix="/api/hotel-admin", tags=["PMS Enhancements"])

VALID_BOOKING_THROUGH = {
    "walk_in",
    "whatsapp",
    "phone",
    "booking_engine",
    "ota",
    "travel_agent",
    "corporate",
    "other",
}
VALID_DOC_TYPES = {"aadhaar_masked", "passport", "driving_licence", "voter_id", "other"}


def _resolve_prop_and_booking(
    db: Session,
    session_ctx: tuple[User, Any],
    booking_id: int | str,
    property_id: int | None,
) -> tuple[User, Property, Booking]:
    user, session_row = session_ctx
    prop = resolve_hotel_context(db, user, session_row, property_id)
    bid_str = str(booking_id).strip()
    numeric_id = (
        int(bid_str[3:])
        if bid_str.lower().startswith("bk-") and bid_str[3:].isdigit()
        else (int(bid_str) if bid_str.isdigit() else None)
    )
    if numeric_id is not None:
        booking = db.scalar(
            select(Booking).where(Booking.id == numeric_id, Booking.property_id == prop.id)
        )
    else:
        booking = db.scalar(
            select(Booking).where(Booking.booking_id == bid_str, Booking.property_id == prop.id)
        )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reservation not found.")
    return user, prop, booking


class RemarkCreateIn(BaseModel):
    remark_text: str = Field(..., min_length=1, max_length=2000)
    parent_remark_id: int | None = None


class GuestUpsertIn(BaseModel):
    is_primary: bool = False
    guest_type: str = Field(default="adult", pattern="^(adult|child)$")
    full_name: str = Field(..., min_length=1, max_length=150)
    age: int | None = Field(default=None, ge=0, le=120)
    date_of_birth: date | None = None
    phone_number: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=1000)


class BookingThroughIn(BaseModel):
    booking_through: str = Field(..., min_length=1, max_length=40)


@router.get("/bookings/{booking_id}/confirmation")
def get_booking_confirmation(
    booking_id: str,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("live_bookings")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    rt = db.get(RoomType, booking.room_type_id) if getattr(booking, "room_type_id", None) else None
    rm = db.get(PhysicalRoom, booking.assigned_room_id) if getattr(booking, "assigned_room_id", None) else None
    nights = 1
    if booking.checkin_date and booking.checkout_date:
        nights = max(1, (booking.checkout_date - booking.checkin_date).days)
    total = float(booking.amount_after_tax or 0)
    tax = float(getattr(booking, "tax_amount", 0) or 0)
    room_amt = max(0.0, total - tax) if tax > 0 else total
    return {
        "id": booking.id,
        "booking_id": booking.booking_id,
        "guest_name": getattr(booking, "customer_name", None),
        "customer_email": getattr(booking, "customer_email", None),
        "customer_phone": getattr(booking, "customer_phone", None),
        "checkin_date": booking.checkin_date.isoformat() if booking.checkin_date else None,
        "checkout_date": booking.checkout_date.isoformat() if booking.checkout_date else None,
        "nights": nights,
        "num_adults": getattr(booking, "num_adults", None),
        "num_children": getattr(booking, "num_children", None),
        "num_rooms": getattr(booking, "num_rooms", None) or 1,
        "room_type_name": rt.name if rt else None,
        "room_number": rm.room_number if rm else None,
        "room_amount": room_amt,
        "tax_amount": tax,
        "amount_after_tax": total,
        "payment_mode": getattr(booking, "payment_mode", None),
        "state": booking.state,
        "booking_through": getattr(booking, "booking_through", None) or getattr(booking, "channel", None),
        "property": {
            "id": prop.id,
            "name": prop.name,
            "city": prop.city,
            "logo_url": getattr(prop, "logo_url", None),
            "checkin_time": getattr(prop, "checkin_time", None),
            "checkout_time": getattr(prop, "checkout_time", None),
        },
    }


@router.get("/bookings/{booking_id}/remarks")
def list_reservation_remarks(
    booking_id: str,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("live_bookings")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    rows = list(
        db.scalars(
            select(ReservationRemark)
            .where(ReservationRemark.booking_id == booking.id, ReservationRemark.property_id == prop.id)
            .order_by(ReservationRemark.id.desc())
        )
    )
    return {
        "booking_id": booking.id,
        "booking_through": getattr(booking, "booking_through", None),
        "remarks": [
            {
                "id": r.id,
                "parent_remark_id": r.parent_remark_id,
                "remark_text": r.remark_text,
                "is_active": bool(r.is_active),
                "created_by_name": r.created_by_name,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ],
    }


@router.post("/bookings/{booking_id}/remarks", status_code=status.HTTP_201_CREATED)
def add_reservation_remark(
    booking_id: str,
    payload: RemarkCreateIn,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    if payload.parent_remark_id is not None:
        parent = db.scalar(
            select(ReservationRemark).where(
                ReservationRemark.id == payload.parent_remark_id,
                ReservationRemark.booking_id == booking.id,
                ReservationRemark.property_id == prop.id,
            )
        )
        if parent is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent remark not found.")
        parent.is_active = False

    row = ReservationRemark(
        property_id=prop.id,
        booking_id=booking.id,
        parent_remark_id=payload.parent_remark_id,
        remark_text=payload.remark_text.strip(),
        is_active=True,
        created_by_user_id=getattr(user, "legacy_user_id", None)
        if user.__class__.__name__ == "SuperAdminUser"
        else getattr(user, "id", None),
        created_by_name=getattr(user, "full_name", None) or getattr(user, "email", ""),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "parent_remark_id": row.parent_remark_id,
        "remark_text": row.remark_text,
        "is_active": bool(row.is_active),
        "created_by_name": row.created_by_name,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.patch("/bookings/{booking_id}/booking-through")
def update_booking_through(
    booking_id: str,
    payload: BookingThroughIn,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, _prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    val = payload.booking_through.strip().lower()
    if val not in VALID_BOOKING_THROUGH:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid booking_through value.")
    booking.booking_through = val
    db.commit()
    return {"booking_id": booking.id, "booking_through": booking.booking_through}


def _serialize_guest(g: ReservationGuest, docs: list[GuestIdDocument]) -> dict[str, Any]:
    return {
        "id": g.id,
        "booking_id": g.booking_id,
        "is_primary": bool(g.is_primary),
        "guest_type": g.guest_type,
        "full_name": g.full_name,
        "age": g.age,
        "date_of_birth": g.date_of_birth.isoformat() if g.date_of_birth else None,
        "phone_number": g.phone_number,
        "address": g.address,
        "has_photo": bool(g.photo_path),
        "photo_consent": bool(g.photo_consent),
        "documents": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "doc_number_masked": d.doc_number_masked,
                "mime_type": d.mime_type,
                "file_size": d.file_size,
                "consent_given": bool(d.consent_given),
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
    }


@router.get("/bookings/{booking_id}/guests")
def list_reservation_guests(
    booking_id: str,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("live_bookings")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guests = list(
        db.scalars(
            select(ReservationGuest)
            .where(ReservationGuest.booking_id == booking.id, ReservationGuest.property_id == prop.id)
            .order_by(ReservationGuest.is_primary.desc(), ReservationGuest.id.asc())
        )
    )
    docs = list(
        db.scalars(
            select(GuestIdDocument).where(
                GuestIdDocument.booking_id == booking.id, GuestIdDocument.property_id == prop.id
            )
        )
    )
    docs_by_guest: dict[int, list[GuestIdDocument]] = {}
    for d in docs:
        docs_by_guest.setdefault(d.guest_id, []).append(d)
    return {
        "booking_id": booking.id,
        "total_guests": len(guests),
        "adults_count": sum(1 for g in guests if g.guest_type == "adult"),
        "children_count": sum(1 for g in guests if g.guest_type == "child"),
        "guests": [_serialize_guest(g, docs_by_guest.get(g.id, [])) for g in guests],
    }


@router.post("/bookings/{booking_id}/guests", status_code=status.HTTP_201_CREATED)
def add_reservation_guest(
    booking_id: str,
    payload: GuestUpsertIn,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    if payload.is_primary:
        for existing in db.scalars(
            select(ReservationGuest).where(
                ReservationGuest.booking_id == booking.id, ReservationGuest.property_id == prop.id
            )
        ):
            existing.is_primary = False
    guest = ReservationGuest(
        property_id=prop.id,
        booking_id=booking.id,
        is_primary=payload.is_primary,
        guest_type=payload.guest_type,
        full_name=payload.full_name.strip(),
        age=payload.age,
        date_of_birth=payload.date_of_birth,
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        address=payload.address.strip() if payload.address else None,
    )
    db.add(guest)
    db.commit()
    db.refresh(guest)
    return _serialize_guest(guest, [])


@router.put("/bookings/{booking_id}/guests/{guest_id}")
def update_reservation_guest(
    booking_id: str,
    guest_id: int,
    payload: GuestUpsertIn,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guest = db.scalar(
        select(ReservationGuest).where(
            ReservationGuest.id == guest_id,
            ReservationGuest.booking_id == booking.id,
            ReservationGuest.property_id == prop.id,
        )
    )
    if guest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found.")
    guest.is_primary = payload.is_primary
    guest.guest_type = payload.guest_type
    guest.full_name = payload.full_name.strip()
    guest.age = payload.age
    guest.date_of_birth = payload.date_of_birth
    guest.phone_number = payload.phone_number.strip() if payload.phone_number else None
    guest.address = payload.address.strip() if payload.address else None
    db.commit()
    db.refresh(guest)
    docs = list(db.scalars(select(GuestIdDocument).where(GuestIdDocument.guest_id == guest.id)))
    return _serialize_guest(guest, docs)


@router.delete("/bookings/{booking_id}/guests/{guest_id}")
def delete_reservation_guest(
    booking_id: str,
    guest_id: int,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guest = db.scalar(
        select(ReservationGuest).where(
            ReservationGuest.id == guest_id,
            ReservationGuest.booking_id == booking.id,
            ReservationGuest.property_id == prop.id,
        )
    )
    if guest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found.")
    delete_private_file(guest.photo_path)
    for d in db.scalars(select(GuestIdDocument).where(GuestIdDocument.guest_id == guest.id)):
        delete_private_file(d.file_path)
    db.delete(guest)
    db.commit()
    return {"message": "Guest deleted."}


@router.post("/bookings/{booking_id}/guests/{guest_id}/photo")
async def upload_guest_photo(
    booking_id: str,
    guest_id: int,
    file: UploadFile = File(...),
    consent: bool = Form(...),
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not consent:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Guest photo consent is required.")
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guest = db.scalar(
        select(ReservationGuest).where(
            ReservationGuest.id == guest_id,
            ReservationGuest.booking_id == booking.id,
            ReservationGuest.property_id == prop.id,
        )
    )
    if guest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found.")
    rel_path, _mime, _size = await save_private_file(
        file, property_id=prop.id, booking_id=booking.id, category="photos", allowed_mimes=ALLOWED_PHOTO_MIMES
    )
    delete_private_file(guest.photo_path)
    guest.photo_path = rel_path
    guest.photo_consent = True
    guest.photo_consent_at = datetime.utcnow()
    db.commit()
    return {"guest_id": guest.id, "has_photo": True, "photo_consent": True}


@router.get("/bookings/{booking_id}/guests/{guest_id}/photo")
def get_guest_photo(
    booking_id: str,
    guest_id: int,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("live_bookings")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guest = db.scalar(
        select(ReservationGuest).where(
            ReservationGuest.id == guest_id,
            ReservationGuest.booking_id == booking.id,
            ReservationGuest.property_id == prop.id,
        )
    )
    if guest is None or not guest.photo_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest photo not found.")
    path = resolve_private_file(guest.photo_path)
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@router.delete("/bookings/{booking_id}/guests/{guest_id}/photo")
def delete_guest_photo(
    booking_id: str,
    guest_id: int,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guest = db.scalar(
        select(ReservationGuest).where(
            ReservationGuest.id == guest_id,
            ReservationGuest.booking_id == booking.id,
            ReservationGuest.property_id == prop.id,
        )
    )
    if guest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found.")
    delete_private_file(guest.photo_path)
    guest.photo_path = None
    db.commit()
    return {"message": "Guest photo deleted."}


@router.post("/bookings/{booking_id}/guests/{guest_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_guest_document(
    booking_id: str,
    guest_id: int,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    consent: bool = Form(...),
    doc_number_masked: str | None = Form(default=None),
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not consent:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Document consent is required.")
    dtype = doc_type.strip().lower()
    if dtype not in VALID_DOC_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid document type.")
    user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    guest = db.scalar(
        select(ReservationGuest).where(
            ReservationGuest.id == guest_id,
            ReservationGuest.booking_id == booking.id,
            ReservationGuest.property_id == prop.id,
        )
    )
    if guest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found.")
    rel_path, mime, size = await save_private_file(
        file, property_id=prop.id, booking_id=booking.id, category="documents", allowed_mimes=ALLOWED_DOC_MIMES
    )
    doc = GuestIdDocument(
        property_id=prop.id,
        booking_id=booking.id,
        guest_id=guest.id,
        doc_type=dtype,
        doc_number_masked=doc_number_masked.strip()[:64] if doc_number_masked else None,
        file_path=rel_path,
        mime_type=mime,
        file_size=size,
        consent_given=True,
        consent_at=datetime.utcnow(),
        uploaded_by_name=getattr(user, "full_name", None) or getattr(user, "email", ""),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {
        "id": doc.id,
        "doc_type": doc.doc_type,
        "doc_number_masked": doc.doc_number_masked,
        "mime_type": doc.mime_type,
        "file_size": doc.file_size,
        "consent_given": True,
    }


@router.get("/bookings/{booking_id}/guests/{guest_id}/documents/{doc_id}")
def get_guest_document(
    booking_id: str,
    guest_id: int,
    doc_id: int,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("live_bookings")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    doc = db.scalar(
        select(GuestIdDocument).where(
            GuestIdDocument.id == doc_id,
            GuestIdDocument.guest_id == guest_id,
            GuestIdDocument.booking_id == booking.id,
            GuestIdDocument.property_id == prop.id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    path = resolve_private_file(doc.file_path)
    return FileResponse(path, media_type=doc.mime_type, headers={"Cache-Control": "no-store"})


@router.delete("/bookings/{booking_id}/guests/{guest_id}/documents/{doc_id}")
def delete_guest_document(
    booking_id: str,
    guest_id: int,
    doc_id: int,
    property_id: int | None = Query(default=None, ge=1),
    _perm: User = Depends(require_permission("create_reservation")),
    session_ctx: tuple[User, Any] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    _user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    doc = db.scalar(
        select(GuestIdDocument).where(
            GuestIdDocument.id == doc_id,
            GuestIdDocument.guest_id == guest_id,
            GuestIdDocument.booking_id == booking.id,
            GuestIdDocument.property_id == prop.id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    delete_private_file(doc.file_path)
    db.delete(doc)
    db.commit()
    return {"message": "Document deleted."}


@router.delete("/bookings/{booking_id}/remarks/{remark_id}")
def delete_booking_remark(
    booking_id: str,
    remark_id: int,
    request: Request,
    property_id: int | None = Query(default=None, ge=1),
    session_ctx: tuple[User, AuthSession] = Depends(get_current_session),
    _perm_user: User = Depends(require_permission("live_bookings")),
    db: Session = Depends(get_db),
):
    """Delete a single reservation remark belonging to the authorized property and booking."""
    _user, session_row = session_ctx
    _resolved_user, prop, booking = _resolve_prop_and_booking(db, session_ctx, booking_id, property_id)
    remark = db.scalar(
        select(ReservationRemark).where(
            ReservationRemark.id == remark_id,
            ReservationRemark.booking_id == booking.id,
            ReservationRemark.property_id == prop.id,
        )
    )
    if remark is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Remark not found.")
    db.delete(remark)
    db.commit()
    return {"deleted": True, "id": remark_id}
