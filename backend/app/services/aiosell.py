
"""Aiosell Channel Manager API v2 client using HTTP Basic Authentication."""

import base64
from datetime import date, timedelta
import json
import logging
import os
import socket
import ssl
from typing import Any
import urllib.error
import urllib.request

import certifi

from app.config import settings

logger = logging.getLogger("aiosell")


def check_sandbox_property_guard(property_id: int) -> dict[str, Any] | None:
    """Allow outbound Aiosell writes only for explicitly permitted properties."""
    allowed_raw = os.environ.get(
        "AIOSELL_ALLOWED_PROPERTY_IDS", "108,101"
    ).strip()

    allowed_ids = {
        int(value.strip())
        for value in allowed_raw.split(",")
        if value.strip().isdigit()
    }

    if property_id not in allowed_ids:
        logger.warning(
            "Sandbox guard blocked outbound Aiosell push for property_id=%s (allowed=%s)",
            property_id,
            sorted(allowed_ids),
        )
        return {
            "pushed": False,
            "skipped": True,
            "blocked_by_sandbox_guard": True,
            "message": (
                f"Sandbox guard: outbound Aiosell sync blocked for "
                f"property {property_id} (not in allowed list)."
            ),
        }

    return None


def get_aiosell_status() -> dict[str, Any]:
    """Return safe configuration status without exposing credentials."""
    return {
        "configured": settings.aiosell_is_configured,
        "missing_fields": settings.aiosell_missing_fields,
        "channels": settings.aiosell_channels_list,
    }


def group_contiguous_date_ranges(dates: list[date]) -> list[tuple[date, date]]:
    """Collapse sorted dates into contiguous (startDate, endDate) intervals."""
    if not dates:
        return []
    ordered = sorted(set(dates))
    ranges: list[tuple[date, date]] = []
    start = ordered[0]
    prev = ordered[0]
    for d in ordered[1:]:
        if d == prev + timedelta(days=1):
            prev = d
        else:
            ranges.append((start, prev))
            start = d
            prev = d
    ranges.append((start, prev))
    return ranges


def build_rate_restrictions_payload(
    *,
    hotel_code: str,
    to_channels: list[str],
    date_ranges: list[tuple[date, date]],
    rate_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build official Aiosell v2 payload for POST /api/v2/cm/update-rates/{partnerId}."""
    updates = []
    for start_d, end_d in date_ranges:
        rates_block = []
        for item in rate_items:
            rates_block.append(
                {
                    "roomCode": item["room_code"],
                    "rateplanCode": item["rateplan_code"],
                    "restrictions": item["restrictions"],
                }
            )
        updates.append(
            {
                "startDate": start_d.isoformat(),
                "endDate": end_d.isoformat(),
                "rates": rates_block,
            }
        )

    payload: dict[str, Any] = {
        "hotelCode": hotel_code,
        "updates": updates,
    }
    if to_channels:
        payload["toChannels"] = to_channels
    return payload


def build_rates_update_payload(
    *,
    hotel_code: str,
    date_ranges: list[tuple[date, date]],
    rate_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build official Aiosell v2 Rates Update payload for POST /api/v2/cm/update-rates/{partnerId}."""
    updates = []
    for start_d, end_d in date_ranges:
        rates_block = []
        for item in rate_items:
            rates_block.append(
                {
                    "roomCode": item["room_code"],
                    "rate": float(item["rate"]),
                    "rateplanCode": item["rateplan_code"],
                }
            )
        updates.append(
            {
                "startDate": start_d.isoformat(),
                "endDate": end_d.isoformat(),
                "rates": rates_block,
            }
        )

    return {
        "hotelCode": hotel_code,
        "updates": updates,
    }


def build_inventory_push_payload(
    *,
    hotel_code: str,
    date_ranges: list[tuple[date, date]],
    room_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build official Aiosell v2 Inventory Push payload for POST /api/v2/cm/update/{partnerId}."""
    updates = []
    for start_d, end_d in date_ranges:
        rooms_block = []
        for item in room_items:
            rooms_block.append(
                {
                    "roomCode": item["room_code"],
                    "available": int(item["available"]),
                }
            )
        updates.append(
            {
                "startDate": start_d.isoformat(),
                "endDate": end_d.isoformat(),
                "rooms": rooms_block,
            }
        )

    return {
        "hotelCode": hotel_code,
        "updates": updates,
    }


def build_inventory_restrictions_payload(
    *,
    hotel_code: str,
    to_channels: list[str],
    date_ranges: list[tuple[date, date]],
    room_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build official Aiosell v2 payload for POST /api/v2/cm/update/{partnerId}."""
    updates = []
    for start_d, end_d in date_ranges:
        rooms_block = []
        for item in room_items:
            rooms_block.append(
                {
                    "roomCode": item["room_code"],
                    "restrictions": item["restrictions"],
                }
            )
        updates.append(
            {
                "startDate": start_d.isoformat(),
                "endDate": end_d.isoformat(),
                "rooms": rooms_block,
            }
        )

    payload: dict[str, Any] = {
        "hotelCode": hotel_code,
        "updates": updates,
    }
    if to_channels:
        payload["toChannels"] = to_channels
    return payload


def _post_aiosell(endpoint_path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Send an authenticated POST request to Aiosell, or skip safely if unconfigured."""
    missing = list(settings.aiosell_missing_fields)
    if str(payload.get("hotelCode") or "").strip() and "AIOSELL_HOTEL_CODE" in missing:
        missing.remove("AIOSELL_HOTEL_CODE")
    if missing:
        logger.info(
            "Skipping Aiosell %s push; missing configuration: %s",
            endpoint_path,
            ", ".join(missing),
        )
        return {
            "pushed": False,
            "skipped": True,
            "missing_fields": missing,
            "message": f"Saved locally. Aiosell sync pending configuration of: {', '.join(missing)}.",
        }

    base = settings.aiosell_base_url.rstrip("/")
    partner = settings.aiosell_partner_id.strip()
    url = f"{base}/{endpoint_path.lstrip('/')}/{partner}"
    timeout_sec = max(1, int(settings.aiosell_timeout_seconds or 20))

    raw_creds = f"{settings.aiosell_api_username}:{settings.aiosell_api_password}".encode("utf-8")
    auth_header = "Basic " + base64.b64encode(raw_creds).decode("ascii")

    req = urllib.request.Request(
        url=url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": auth_header,
        },
    )
    ssl_context = ssl.create_default_context(cafile=certifi.where())

    try:
        with urllib.request.urlopen(req, timeout=timeout_sec, context=ssl_context) as resp:
            body_text = resp.read().decode("utf-8", errors="replace")
            try:
                body_json = json.loads(body_text) if body_text else {}
            except json.JSONDecodeError:
                logger.warning("Aiosell %s returned non-JSON response (HTTP %s)", endpoint_path, resp.status)
                return {
                    "pushed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "error": "Invalid JSON response from Aiosell.",
                    "message": "Aiosell API returned an invalid JSON response.",
                }

            if not isinstance(body_json, dict):
                return {
                    "pushed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "error": "Unexpected response format from Aiosell.",
                    "message": "Aiosell API returned an unexpected response format.",
                }

            if body_json.get("success") is False:
                msg = body_json.get("message") or "Aiosell API returned success=false."
                logger.warning("Aiosell %s rejected payload: %s", endpoint_path, msg)
                return {
                    "pushed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "response": body_json,
                    "message": msg,
                }

            raw_warnings = body_json.get("warnings")
            warnings = (
                [str(w) for w in raw_warnings if w]
                if isinstance(raw_warnings, list)
                else ([str(raw_warnings)] if raw_warnings else [])
            )
            has_code_warning = any(
                "INVALID_ROOM_CODE" in w or "INVALID_RATEPLAN_CODE" in w for w in warnings
            )

            if has_code_warning:
                warn_text = "; ".join(warnings)
                logger.warning("Aiosell %s returned code warnings: %s", endpoint_path, warn_text)
                return {
                    "pushed": False,
                    "skipped": False,
                    "has_warnings": True,
                    "warnings": warnings,
                    "status_code": resp.status,
                    "response": body_json,
                    "message": f"Aiosell returned warning(s): {warn_text}",
                }

            msg = body_json.get("message") or "Pushed to Aiosell successfully."
            if warnings:
                logger.warning("Aiosell %s succeeded with warnings (HTTP %s): %s", endpoint_path, resp.status, "; ".join(warnings))
            else:
                logger.info("Aiosell %s succeeded (HTTP %s): %s", endpoint_path, resp.status, msg)
            return {
                "pushed": True,
                "skipped": False,
                "has_warnings": bool(warnings),
                "warnings": warnings,
                "status_code": resp.status,
                "response": body_json,
                "message": msg,
            }
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        logger.warning("Aiosell %s HTTP error %s", endpoint_path, exc.code)
        return {
            "pushed": False,
            "skipped": False,
            "status_code": exc.code,
            "error": err_text or str(exc),
            "message": f"Aiosell API returned HTTP {exc.code}.",
        }
    except (TimeoutError, socket.timeout):
        logger.warning("Aiosell %s request timed out after %ss", endpoint_path, timeout_sec)
        return {
            "pushed": False,
            "skipped": False,
            "error": f"Request timed out after {timeout_sec}s.",
            "message": f"Aiosell API request timed out after {timeout_sec}s.",
        }
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            logger.warning("Aiosell %s request timed out after %ss", endpoint_path, timeout_sec)
            return {
                "pushed": False,
                "skipped": False,
                "error": f"Request timed out after {timeout_sec}s.",
                "message": f"Aiosell API request timed out after {timeout_sec}s.",
            }
        logger.warning("Aiosell %s connection error: %s", endpoint_path, exc.reason)
        return {
            "pushed": False,
            "skipped": False,
            "error": str(exc.reason),
            "message": f"Failed to reach Aiosell API: {exc.reason}",
        }


def map_room_code(internal_room_code: str) -> str:
    """Map an AIHMS RoomType.code to Aiosell roomCode via AIOSELL_ROOM_MAP (fallback to internal)."""
    return settings.aiosell_room_map_dict.get(internal_room_code, internal_room_code)


def map_rateplan_code(
    internal_rateplan_code: str,
    internal_room_code: str | None = None,
) -> str:
    """Map an AIHMS RatePlan.code to Aiosell rateplanCode using room-specific key first, then generic fallback."""
    rate_map = settings.aiosell_rateplan_map_dict
    if internal_room_code:
        for sep in (":", "|"):
            composite_key = f"{internal_room_code}{sep}{internal_rateplan_code}"
            if composite_key in rate_map:
                return rate_map[composite_key]
    return rate_map.get(internal_rateplan_code, internal_rateplan_code)


def _resolve_hotel_code(hotel_code: str | None = None) -> str:
    """Use property-specific external_hotel_id when provided, falling back to global AIOSELL_HOTEL_CODE."""
    return (hotel_code or settings.aiosell_hotel_code or "").strip()


def _map_rate_items(rate_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            **item,
            "room_code": map_room_code(item["room_code"]),
            "rateplan_code": map_rateplan_code(item["rateplan_code"], item.get("room_code")),
        }
        for item in rate_items
    ]


def _map_room_items(room_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**item, "room_code": map_room_code(item["room_code"])} for item in room_items]


def push_rate_restrictions(
    *,
    to_channels: list[str],
    target_dates: list[date],
    rate_items: list[dict[str, Any]],
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Push rate-plan restrictions to Aiosell POST /api/v2/cm/update-rates/{partnerId}."""
    hc = _resolve_hotel_code(hotel_code)
    date_ranges = group_contiguous_date_ranges(target_dates)
    payload = build_rate_restrictions_payload(
        hotel_code=hc,
        to_channels=to_channels,
        date_ranges=date_ranges,
        rate_items=_map_rate_items(rate_items),
    )
    return _post_aiosell("update-rates", payload)


def push_rates_update(
    *,
    target_dates: list[date],
    rate_items: list[dict[str, Any]],
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Push rate values to Aiosell POST /api/v2/cm/update-rates/{partnerId}."""
    hc = _resolve_hotel_code(hotel_code)
    date_ranges = group_contiguous_date_ranges(target_dates)
    payload = build_rates_update_payload(
        hotel_code=hc,
        date_ranges=date_ranges,
        rate_items=_map_rate_items(rate_items),
    )
    return _post_aiosell("update-rates", payload)


def push_inventory_update(
    *,
    target_dates: list[date],
    room_items: list[dict[str, Any]],
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Push room availability counts to Aiosell POST /api/v2/cm/update/{partnerId}."""
    hc = _resolve_hotel_code(hotel_code)
    date_ranges = group_contiguous_date_ranges(target_dates)
    payload = build_inventory_push_payload(
        hotel_code=hc,
        date_ranges=date_ranges,
        room_items=_map_room_items(room_items),
    )
    return _post_aiosell("update", payload)


def push_dated_rates_updates(
    *,
    updates_by_date: dict[date, list[dict[str, Any]]],
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Push per-date rate updates to Aiosell POST /api/v2/cm/update-rates/{partnerId}."""
    hc = _resolve_hotel_code(hotel_code)
    updates = []
    for stay_date in sorted(updates_by_date.keys()):
        rates_block = [
            {
                "roomCode": map_room_code(item["room_code"]),
                "rate": float(item["rate"]),
                "rateplanCode": map_rateplan_code(item["rateplan_code"], item.get("room_code")),
            }
            for item in updates_by_date[stay_date]
        ]
        if rates_block:
            updates.append(
                {
                    "startDate": stay_date.isoformat(),
                    "endDate": stay_date.isoformat(),
                    "rates": rates_block,
                }
            )
    payload = {
        "hotelCode": hc,
        "updates": updates,
    }
    return _post_aiosell("update-rates", payload)


def push_dated_inventory_updates(
    *,
    updates_by_date: dict[date, list[dict[str, Any]]],
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Push per-date room availability updates to Aiosell POST /api/v2/cm/update/{partnerId}."""
    hc = _resolve_hotel_code(hotel_code)
    updates = []
    for stay_date in sorted(updates_by_date.keys()):
        rooms_block = [
            {
                "roomCode": map_room_code(item["room_code"]),
                "available": int(item["available"]),
            }
            for item in updates_by_date[stay_date]
        ]
        if rooms_block:
            updates.append(
                {
                    "startDate": stay_date.isoformat(),
                    "endDate": stay_date.isoformat(),
                    "rooms": rooms_block,
                }
            )
    payload = {
        "hotelCode": hc,
        "updates": updates,
    }
    return _post_aiosell("update", payload)


def push_inventory_restrictions(
    *,
    to_channels: list[str],
    target_dates: list[date],
    room_items: list[dict[str, Any]],
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Push room-type inventory restrictions to Aiosell POST /api/v2/cm/update/{partnerId}."""
    hc = _resolve_hotel_code(hotel_code)
    date_ranges = group_contiguous_date_ranges(target_dates)
    payload = build_inventory_restrictions_payload(
        hotel_code=hc,
        to_channels=to_channels,
        date_ranges=date_ranges,
        room_items=_map_room_items(room_items),
    )
    return _post_aiosell("update", payload)


def fetch_aiosell_reservations(
    *,
    start_date: date,
    end_date: date,
    hotel_code: str | None = None,
) -> dict[str, Any]:
    """Read-only fallback helper to fetch reservations from POST /api/v2/cm/data/{partnerId}."""
    if end_date < start_date:
        return {
            "pushed": False,
            "skipped": True,
            "reservations": [],
            "message": "end_date cannot be earlier than start_date.",
        }
    hc = (hotel_code or settings.aiosell_hotel_code).strip()
    res = _post_aiosell(
        "data",
        {
            "type": "reservation",
            "hotelCode": hc,
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
        },
    )
    if not res.get("pushed"):
        return {**res, "reservations": []}

    raw_body = res.get("response") or {}
    raw_list = raw_body.get("reservations") or raw_body.get("data") or []
    if not isinstance(raw_list, list):
        raw_list = []

    reverse_room_map = {v: k for k, v in settings.aiosell_room_map_dict.items()}
    reverse_plan_map = {v: k for k, v in settings.aiosell_rateplan_map_dict.items()}

    mapped: list[dict[str, Any]] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        guest = item.get("guest") if isinstance(item.get("guest"), dict) else {}
        addr = guest.get("address") if isinstance(guest.get("address"), dict) else {}
        amt = item.get("amount") if isinstance(item.get("amount"), dict) else {}
        rooms = item.get("rooms") if isinstance(item.get("rooms"), list) else []
        first_room = rooms[0] if rooms and isinstance(rooms[0], dict) else {}
        ext_room = str(first_room.get("roomCode", ""))
        ext_plan = str(first_room.get("rateplanCode", ""))
        full_name = " ".join(
            p for p in [guest.get("firstName"), guest.get("lastName")] if p
        ).strip() or str(first_room.get("guestName") or "OTA Guest")
        mapped.append(
            {
                "booking_id": item.get("bookingId"),
                "action": item.get("action") or "book",
                "hotel_code": item.get("hotelCode") or hc,
                "channel": item.get("channel") or "OTA",
                "checkin_date": item.get("checkin"),
                "checkout_date": item.get("checkout"),
                "customer_name": full_name,
                "customer_email": guest.get("email") or "",
                "customer_phone": guest.get("phone") or "",
                "address_line1": addr.get("line1"),
                "city": addr.get("city"),
                "state_name": addr.get("state"),
                "country": addr.get("country"),
                "zip_code": addr.get("zipCode"),
                "room_code": reverse_room_map.get(ext_room, ext_room),
                "rateplan_code": reverse_plan_map.get(ext_plan, ext_plan),
                "num_rooms": len(rooms) or 1,
                "amount_before_tax": amt.get("amountBeforeTax", 0),
                "tax": amt.get("tax", 0),
                "amount_after_tax": amt.get("amountAfterTax", 0),
                "payment_mode": "Postpaid" if item.get("pah") else "Prepaid",
            }
        )
    return {**res, "reservations": mapped}
