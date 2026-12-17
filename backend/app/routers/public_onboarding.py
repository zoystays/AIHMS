"""Public standalone hotel onboarding and public hotel page APIs."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Property
from app.schemas import OnboardPropertyRequest, OnboardPropertyResponse
from app.services.onboarding import (
    HOTEL_CATEGORIES,
    RATE_TYPES_CATALOG,
    complete_property_onboarding,
    ensure_unique_slug,
    generate_short_slug,
)

router = APIRouter(prefix="/api/public/onboarding", tags=["Public Onboarding"])


@router.get("/categories")
def list_hotel_categories() -> dict[str, list[str]]:
    """Return supported hotel categories for the public onboarding form."""
    return {"categories": list(HOTEL_CATEGORIES)}


@router.get("/rate-types")
def list_rate_types() -> dict[str, list[dict[str, object]]]:
    """Return the 8 supported meal-plan rate types for onboarding."""
    return {"rate_types": list(RATE_TYPES_CATALOG)}


@router.get("/slug-preview")
def preview_hotel_slug(
    hotel_name: str = Query(..., min_length=1, max_length=120),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Generate a live unique short slug preview from the owner-entered hotel name."""
    base_slug = generate_short_slug(hotel_name)
    unique_slug = ensure_unique_slug(db, base_slug)
    return {"slug": unique_slug}


@router.post("", response_model=OnboardPropertyResponse, status_code=status.HTTP_201_CREATED)
def submit_public_onboarding(
    payload: OnboardPropertyRequest,
    db: Session = Depends(get_db),
) -> OnboardPropertyResponse:
    """Complete standalone public hotel onboarding without requiring Super Admin authentication."""
    if payload.owner is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Owner account details are required for hotel onboarding.",
        )
    country = (payload.country_code or "IN").strip().upper()
    if country != "IN":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only India (IN) is supported for hotel onboarding.",
        )
    currency = (payload.currency or "INR").strip().upper()
    if currency != "INR":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only INR currency is supported for hotel onboarding.",
        )
    timezone_val = (payload.timezone or "Asia/Kolkata").strip()
    if timezone_val != "Asia/Kolkata":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only Asia/Kolkata timezone is supported for hotel onboarding.",
        )
    payload.country_code = "IN"
    payload.currency = "INR"
    payload.timezone = "Asia/Kolkata"
    return complete_property_onboarding(
        db=db,
        payload=payload,
        creator_user_id=1,
        target_property=None,
        auto_commit=True,
    )


@router.get("/hotel/{slug}")
def get_public_hotel_by_slug(
    slug: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return safe public summary for a completed hotel URL (/hotel/:slug)."""
    prop = db.scalar(
        select(Property).where(
            Property.slug == slug.strip().lower(),
            Property.onboarding_status == "completed",
            Property.is_active.is_(True),
        )
    )
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel not found.",
        )
    return {
        "name": prop.name,
        "slug": prop.slug,
        "category": getattr(prop, "category", "") or "Hotel",
        "city": prop.city,
        "state": prop.state,
    }
