"""Capacity-based room rate and extra-adult pricing helpers."""

from decimal import Decimal
from fastapi import HTTPException, status


def calculate_room_rate_with_extra_adults(
    *,
    base_rate: int | float | Decimal,
    total_adults: int,
    included_adults: int,
    extra_adult_rate: int | float | Decimal = 0,
    max_guests: int = 0,
    num_children: int = 0,
    child_rate: int | float | Decimal = 0,
) -> Decimal:
    """Compute final per-night room rate adding extra adults beyond included capacity."""
    base_dec = Decimal(str(base_rate))
    extra_dec = Decimal(str(extra_adult_rate or 0))
    child_dec = Decimal(str(child_rate or 0))

    if base_dec < 0 or extra_dec < 0 or child_dec < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rates and extra guest charges cannot be negative.",
        )
    if total_adults < 1 or num_children < 0 or included_adults < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Guest counts and included adult capacity must be valid non-negative numbers.",
        )

    total_guests = total_adults + num_children
    if max_guests > 0 and total_guests > max_guests:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Total guests ({total_guests}) exceeds maximum room capacity ({max_guests}).",
        )

    extra_adults = max(0, total_adults - included_adults)
    return (base_dec + (Decimal(extra_adults) * extra_dec) + (Decimal(num_children) * child_dec)).quantize(
        Decimal("0.01")
    )
