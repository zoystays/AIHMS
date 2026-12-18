"""Separate custom PHP inventory synchronization client (https://api.aihms.co.in/cm/update.php)."""

from datetime import date, timedelta
import json
import logging
import socket
import ssl
from typing import Any
import urllib.error
import urllib.request

import certifi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import DailyInventory, RatePlan, RoomType
from app.services.inventory_service import compute_room_inventory_metrics, room_total_count

logger = logging.getLogger("php_inventory_sync")


def _rt_code(rt: RoomType) -> str:
    return (rt.code or rt.room_type_code or str(rt.id)).strip()


def resolve_php_rateplan_code(rp: RatePlan) -> str:
    """Return the full database Rate Plan Code (rate_plans.rate_plan_code) for PHP sync."""
    return (rp.rate_plan_code or rp.code or str(rp.id)).strip()


def group_updates_by_date_snapshot(
    updates_by_date: dict[date, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Collapse contiguous dates with identical room availability snapshots into startDate/endDate blocks."""
    if not updates_by_date:
        return []

    ordered_dates = sorted(updates_by_date.keys())
    grouped: list[dict[str, Any]] = []

    current_start: date | None = None
    current_end: date | None = None
    current_rooms: list[dict[str, Any]] = []
    current_sig: tuple[tuple[str, int], ...] = ()

    for d in ordered_dates:
        raw_items = updates_by_date[d]
        normalized_rooms = [
            {
                "available": int(item["available"]),
                "roomCode": str(item["room_code"]).strip(),
            }
            for item in raw_items
            if str(item.get("room_code") or "").strip()
        ]
        if not normalized_rooms:
            continue
        sig = tuple((r["roomCode"], r["available"]) for r in normalized_rooms)

        if (
            current_start is not None
            and current_end is not None
            and d == current_end + timedelta(days=1)
            and sig == current_sig
        ):
            current_end = d
        else:
            if current_start is not None and current_end is not None:
                grouped.append(
                    {
                        "startDate": current_start.isoformat(),
                        "endDate": current_end.isoformat(),
                        "rooms": current_rooms,
                    }
                )
            current_start = d
            current_end = d
            current_rooms = normalized_rooms
            current_sig = sig

    if current_start is not None and current_end is not None:
        grouped.append(
            {
                "startDate": current_start.isoformat(),
                "endDate": current_end.isoformat(),
                "rooms": current_rooms,
            }
        )

    return grouped


def build_php_inventory_payload(
    *,
    property_id: int,
    updates_by_date: dict[date, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Build JSON payload for the custom PHP inventory endpoint using str(property_id) as hotelCode."""
    return {
        "route": "update_inventory",
        "hotelCode": str(property_id),
        "updates": group_updates_by_date_snapshot(updates_by_date),
    }


def group_rate_updates_by_date_snapshot(
    updates_by_date: dict[date, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Collapse contiguous dates with identical rate snapshots into startDate/endDate blocks."""
    if not updates_by_date:
        return []

    ordered_dates = sorted(updates_by_date.keys())
    grouped: list[dict[str, Any]] = []

    current_start: date | None = None
    current_end: date | None = None
    current_rates: list[dict[str, Any]] = []
    current_sig: tuple[tuple[str, str, int], ...] = ()

    for d in ordered_dates:
        raw_items = updates_by_date[d]
        normalized_rates = [
            {
                "roomCode": str(item["room_code"]).strip(),
                "rateplanCode": str(item["rateplan_code"]).strip(),
                "rate": int(item["rate"]),
            }
            for item in raw_items
            if str(item.get("room_code") or "").strip() and str(item.get("rateplan_code") or "").strip()
        ]
        if not normalized_rates:
            continue
        sig = tuple((r["roomCode"], r["rateplanCode"], r["rate"]) for r in normalized_rates)

        if (
            current_start is not None
            and current_end is not None
            and d == current_end + timedelta(days=1)
            and sig == current_sig
        ):
            current_end = d
        else:
            if current_start is not None and current_end is not None:
                grouped.append(
                    {
                        "startDate": current_start.isoformat(),
                        "endDate": current_end.isoformat(),
                        "rates": current_rates,
                    }
                )
            current_start = d
            current_end = d
            current_rates = normalized_rates
            current_sig = sig

    if current_start is not None and current_end is not None:
        grouped.append(
            {
                "startDate": current_start.isoformat(),
                "endDate": current_end.isoformat(),
                "rates": current_rates,
            }
        )

    return grouped


def build_php_rates_payload(
    *,
    property_id: int,
    updates_by_date: dict[date, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Build JSON payload for route='update_rates' using str(property_id) as hotelCode."""
    return {
        "route": "update_rates",
        "hotelCode": str(property_id),
        "updates": group_rate_updates_by_date_snapshot(updates_by_date),
    }


def build_php_batch_payload(requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Wrap multiple per-property PHP sync payloads in the outer 'requests' array."""
    scoped_requests: list[dict[str, Any]] = []
    for item in requests:
        if not isinstance(item, dict):
            continue
        if not item.get("route") or not item.get("hotelCode") or not item.get("updates"):
            continue
        scoped_requests.append(item)
    return {"requests": scoped_requests}


def post_php_inventory_update(payload: dict[str, Any]) -> dict[str, Any]:
    """Send an inventory update JSON payload to the custom PHP endpoint."""
    if not settings.php_inventory_sync_enabled:
        return {
            "pushed": False,
            "skipped": True,
            "message": "Custom PHP inventory sync is disabled.",
        }

    url = (settings.php_inventory_sync_url or "").strip()
    if not url:
        return {
            "pushed": False,
            "skipped": True,
            "message": "Custom PHP inventory sync URL is not configured.",
        }

    updates = payload.get("updates") or []
    batch_requests = payload.get("requests") or []
    if not updates and not batch_requests:
        return {
            "pushed": False,
            "skipped": True,
            "message": "No room inventory updates to sync.",
        }

    log_target = (
        payload.get("hotelCode")
        if payload.get("hotelCode") is not None
        else f"batch({len(batch_requests)})"
    )

    timeout_sec = max(1, int(settings.php_inventory_sync_timeout_seconds or 20))
    req = urllib.request.Request(
        url=url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    ssl_context = ssl.create_default_context(cafile=certifi.where())

    try:
        with urllib.request.urlopen(req, timeout=timeout_sec, context=ssl_context) as resp:
            body_text = resp.read().decode("utf-8", errors="replace").strip()
            body_json: Any = None
            if body_text:
                try:
                    body_json = json.loads(body_text)
                except json.JSONDecodeError:
                    body_json = None

            if not isinstance(body_json, dict):
                logger.warning(
                    "PHP inventory sync returned non-JSON or empty body for hotelCode=%s (HTTP %s)",
                    payload.get("hotelCode"),
                    resp.status,
                )
                return {
                    "pushed": False,
                    "remote_confirmed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "request_payload": payload,
                    "response": body_text,
                    "message": "PHP inventory endpoint returned HTTP 200 without a JSON confirmation object.",
                }

            if body_json.get("success") is False or str(body_json.get("status") or "").strip().lower() in ("error", "failed", "fail"):
                msg = str(body_json.get("message") or "PHP inventory endpoint rejected the update.")
                logger.warning(
                    "PHP inventory sync rejected for hotelCode=%s (HTTP %s): %s",
                    payload.get("hotelCode"),
                    resp.status,
                    msg,
                )
                return {
                    "pushed": False,
                    "remote_confirmed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "request_payload": payload,
                    "response": body_json,
                    "message": msg,
                }

            null_echo_keys = [
                k for k in ("hotelCode", "startDate", "endDate", "roomCode", "available")
                if k in body_json and body_json.get(k) is None
            ]
            if null_echo_keys:
                logger.warning(
                    "PHP inventory sync returned null field(s) %s for hotelCode=%s (HTTP %s)",
                    ",".join(null_echo_keys),
                    payload.get("hotelCode"),
                    resp.status,
                )
                return {
                    "pushed": False,
                    "remote_confirmed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "request_payload": payload,
                    "response": body_json,
                    "message": (
                        f"PHP endpoint returned null for {', '.join(null_echo_keys)}; "
                        "remote processing unconfirmed."
                    ),
                }

            explicit_ok = (
                body_json.get("success") is True
                or str(body_json.get("status") or "").strip().lower() in ("ok", "success", "updated")
            )
            if not explicit_ok:
                logger.warning(
                    "PHP inventory sync returned HTTP %s without explicit success flag for hotelCode=%s",
                    resp.status,
                    payload.get("hotelCode"),
                )
                return {
                    "pushed": False,
                    "remote_confirmed": False,
                    "skipped": False,
                    "status_code": resp.status,
                    "request_payload": payload,
                    "response": body_json,
                    "message": "PHP endpoint returned HTTP 200 without explicit confirmation.",
                }

            logger.info(
                "PHP inventory sync confirmed for hotelCode=%s (HTTP %s, blocks=%s)",
                log_target,
                resp.status,
                len(updates) or len(batch_requests),
            )
            return {
                "pushed": True,
                "remote_confirmed": True,
                "skipped": False,
                "status_code": resp.status,
                "request_payload": payload,
                "response": body_json,
                "message": "Pushed inventory update to PHP endpoint.",
            }
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace").strip()
        logger.warning(
            "PHP inventory sync HTTP error %s for hotelCode=%s",
            exc.code,
            payload.get("hotelCode"),
        )
        return {
            "pushed": False,
            "remote_confirmed": False,
            "skipped": False,
            "status_code": exc.code,
            "request_payload": payload,
            "error": err_text or str(exc),
            "message": f"PHP inventory endpoint returned HTTP {exc.code}.",
        }
    except (TimeoutError, socket.timeout):
        logger.warning(
            "PHP inventory sync timed out after %ss for hotelCode=%s",
            timeout_sec,
            payload.get("hotelCode"),
        )
        return {
            "pushed": False,
            "remote_confirmed": False,
            "skipped": False,
            "request_payload": payload,
            "error": f"Request timed out after {timeout_sec}s.",
            "message": f"PHP inventory endpoint timed out after {timeout_sec}s.",
        }
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            logger.warning(
                "PHP inventory sync timed out after %ss for hotelCode=%s",
                timeout_sec,
                payload.get("hotelCode"),
            )
            return {
                "pushed": False,
                "remote_confirmed": False,
                "skipped": False,
                "request_payload": payload,
                "error": f"Request timed out after {timeout_sec}s.",
                "message": f"PHP inventory endpoint timed out after {timeout_sec}s.",
            }
        logger.warning(
            "PHP inventory sync connection error for hotelCode=%s: %s",
            payload.get("hotelCode"),
            exc.reason,
        )
        return {
            "pushed": False,
            "remote_confirmed": False,
            "skipped": False,
            "request_payload": payload,
            "error": str(exc.reason),
            "message": f"Failed to reach PHP inventory endpoint: {exc.reason}",
        }
    except Exception as exc:
        logger.exception(
            "Unexpected error during PHP inventory sync for hotelCode=%s",
            payload.get("hotelCode"),
        )
        return {
            "pushed": False,
            "remote_confirmed": False,
            "skipped": False,
            "request_payload": payload,
            "error": str(exc),
            "message": "Unexpected error during PHP inventory sync.",
        }


def sync_property_inventory_to_php(
    db: Session,
    *,
    property_id: int,
    room_types: list[RoomType],
    target_dates: list[date],
) -> dict[str, Any]:
    """Fetch committed inventory for the given property's rooms/dates and POST to /cm/update.php."""
    scoped_rooms = [rt for rt in room_types if rt is not None and int(rt.property_id) == int(property_id)]
    ordered_dates = sorted(set(target_dates))
    if not scoped_rooms or not ordered_dates:
        return {
            "pushed": False,
            "skipped": True,
            "message": "No property-scoped rooms or dates to sync.",
        }

    room_ids = [rt.id for rt in scoped_rooms]
    inv_rows = db.scalars(
        select(DailyInventory).where(
            DailyInventory.room_type_id.in_(room_ids),
            DailyInventory.stay_date >= min(ordered_dates),
            DailyInventory.stay_date <= max(ordered_dates),
        )
    )
    inv_map = {(row.room_type_id, row.stay_date): row.available_rooms for row in inv_rows}
    metrics = compute_room_inventory_metrics(db, property_id, scoped_rooms, ordered_dates, inv_map)

    updates_by_date: dict[date, list[dict[str, Any]]] = {}
    for d in ordered_dates:
        day_items: list[dict[str, Any]] = []
        for rt in scoped_rooms:
            avail = metrics["available"].get((rt.id, d), room_total_count(rt))
            day_items.append(
                {
                    "room_code": _rt_code(rt),
                    "available": int(avail),
                }
            )
        if day_items:
            updates_by_date[d] = day_items

    payload = build_php_inventory_payload(
        property_id=property_id,
        updates_by_date=updates_by_date,
    )
    return post_php_inventory_update(payload)


def sync_property_rates_to_php(
    *,
    property_id: int,
    rate_updates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build and POST date-wise rate updates (route='update_rates') for one property."""
    updates_by_date: dict[date, list[dict[str, Any]]] = {}
    for item in rate_updates:
        item_prop_id = item.get("property_id")
        if item_prop_id is not None and int(item_prop_id) != int(property_id):
            continue
        stay_date = item.get("stay_date")
        room_code = str(item.get("room_code") or "").strip()
        rateplan_code = str(item.get("rateplan_code") or "").strip()
        if stay_date is None or not room_code or not rateplan_code:
            continue
        updates_by_date.setdefault(stay_date, []).append(
            {
                "room_code": room_code,
                "rateplan_code": rateplan_code,
                "rate": int(item["rate"]),
            }
        )

    if not updates_by_date:
        return {
            "pushed": False,
            "skipped": True,
            "message": "No property-scoped rate updates to sync.",
        }

    payload = build_php_rates_payload(
        property_id=property_id,
        updates_by_date=updates_by_date,
    )
    return post_php_inventory_update(payload)


def post_php_batch_update(requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Send multiple property-scoped payloads in one outer 'requests' array."""
    payload = build_php_batch_payload(requests)
    return post_php_inventory_update(payload)
