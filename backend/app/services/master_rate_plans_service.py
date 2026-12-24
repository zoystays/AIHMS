"""Centralized Master Rate Plan service (read-only GET from external API)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

MASTER_RATE_PLANS_URL = "https://api.aihms.co.in/api/reateplans.php"

FALLBACK_MASTER_RATE_PLANS: list[dict[str, str]] = [
    {"rate_plan_id": "1", "rate_plan_code": "EP", "rate_plan_name": "Room Only"},
    {"rate_plan_id": "2", "rate_plan_code": "CP", "rate_plan_name": "Room + Breakfast"},
    {"rate_plan_id": "3", "rate_plan_code": "MAP", "rate_plan_name": "Rooms + Two Meals"},
    {"rate_plan_id": "4", "rate_plan_code": "AP", "rate_plan_name": "Rooms + All Meals"},
]


def _normalize_items(raw_items: Any) -> list[dict[str, str]]:
    if not isinstance(raw_items, list):
        return []
    normalized: list[dict[str, str]] = []
    seen_codes: set[str] = set()
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        code = str(item.get("rate_plan_code") or "").strip().upper()
        name = str(item.get("rate_plan_name") or "").strip()
        rp_id = str(item.get("rate_plan_id") or "").strip()
        if not code or code in seen_codes:
            continue
        seen_codes.add(code)
        normalized.append(
            {
                "rate_plan_id": rp_id,
                "rate_plan_code": code,
                "rate_plan_name": name or code,
            }
        )
    return normalized


def fetch_master_rate_plans(timeout_seconds: float = 5.0) -> dict[str, Any]:
    """Fetch master rate plans from the external GET API with safe fallback."""
    req = urllib.request.Request(
        MASTER_RATE_PLANS_URL,
        headers={"User-Agent": "AIHMS-Backend/1.0", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            body = resp.read().decode("utf-8", errors="replace")
        payload = json.loads(body)
        if isinstance(payload, dict) and payload.get("status") == "success":
            items = _normalize_items(payload.get("results"))
            if items:
                return {
                    "source": "external",
                    "url": MASTER_RATE_PLANS_URL,
                    "read_only": True,
                    "rate_plans": items,
                }
        return {
            "source": "fallback",
            "url": MASTER_RATE_PLANS_URL,
            "read_only": True,
            "error": "Unexpected external API response format.",
            "rate_plans": list(FALLBACK_MASTER_RATE_PLANS),
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "source": "fallback",
            "url": MASTER_RATE_PLANS_URL,
            "read_only": True,
            "error": str(exc),
            "rate_plans": list(FALLBACK_MASTER_RATE_PLANS),
        }
