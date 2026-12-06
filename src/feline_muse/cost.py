"""Usage-based cost estimation and budget warnings (estimates, never bills)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

BEIJING = ZoneInfo("Asia/Shanghai")
TOKENS_PER_CNY_UNIT = 1_000_000

RATES_IDLE = {"cache_hit": 0.02, "cache_miss": 1.00, "output": 4.00}
RATES_PEAK = {"cache_hit": 0.04, "cache_miss": 2.00, "output": 8.00}

SINGLE_LIMIT_CNY = 0.1
DAILY_LIMIT_CNY = 1.0
MONTHLY_LIMIT_CNY = 10.0

USAGE_KEYS = (
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "prompt_cache_hit_tokens",
    "prompt_cache_miss_tokens",
    "cached_tokens",
)


def parse_usage(data: dict[str, Any]) -> dict[str, Any] | None:
    """Extract token counters from an API response; return None when absent."""

    usage = data.get("usage")
    if not isinstance(usage, dict):
        return None
    result: dict[str, Any] = {}
    for key in USAGE_KEYS:
        if key == "cached_tokens":
            continue
        value = usage.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            result[key] = value
    details = usage.get("prompt_tokens_details")
    if isinstance(details, dict):
        cached = details.get("cached_tokens")
        if isinstance(cached, int) and not isinstance(cached, bool) and cached >= 0:
            result["cached_tokens"] = cached
    return result or None


def is_peak(created_at: str) -> bool:
    """Beijing weekday 9:00-12:00 / 14:00-18:00 is peak (holidays not encoded)."""

    moment = datetime.fromisoformat(created_at.replace("Z", "+00:00")).astimezone(BEIJING)
    if moment.weekday() >= 5:
        return False
    return 9 <= moment.hour < 12 or 14 <= moment.hour < 18


def estimate_cost_cny(usage: dict[str, Any], created_at: str) -> float:
    """Estimate cost from token counters. Missing cache detail is billed as a miss."""

    rates = RATES_PEAK if is_peak(created_at) else RATES_IDLE
    prompt = usage.get("prompt_tokens", 0)
    details = usage.get("prompt_tokens_details")
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    hit = usage.get(
        "prompt_cache_hit_tokens", usage.get("cached_tokens", cached or 0)
    )
    miss = usage.get("prompt_cache_miss_tokens")
    if miss is None:
        miss = max(prompt - hit, 0)
    completion = usage.get("completion_tokens", 0)
    amount = (
        hit * rates["cache_hit"] + miss * rates["cache_miss"] + completion * rates["output"]
    ) / TOKENS_PER_CNY_UNIT
    return round(amount, 10)


def iter_records(runs_dir: str | Path) -> list[dict[str, Any]]:
    """Read observation records from a runs directory for cost aggregation."""

    folder = Path(runs_dir) / "observations"
    if not folder.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def summarize_costs(
    records: list[dict[str, Any]], *, now: datetime | None = None
) -> dict[str, Any]:
    """Sum estimated cost for today, this month and all records (Beijing time)."""

    moment = now.astimezone(BEIJING) if now is not None else datetime.now(BEIJING)
    today = moment.date().isoformat()
    month = today[:7]
    buckets = {
        name: {"calls": 0, "estimated_cny": 0.0} for name in ("today", "month", "all")
    }
    for record in records:
        amount = record.get("estimated_cost_cny")
        if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount < 0:
            continue
        all_bucket = buckets["all"]
        all_bucket["calls"] += 1
        all_bucket["estimated_cny"] += amount
        created_at = record.get("created_at")
        if not isinstance(created_at, str):
            continue
        try:
            local_day = (
                datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                .astimezone(BEIJING)
                .date()
                .isoformat()
            )
        except ValueError:
            continue
        if local_day == today:
            buckets["today"]["calls"] += 1
            buckets["today"]["estimated_cny"] += amount
        if local_day.startswith(month):
            buckets["month"]["calls"] += 1
            buckets["month"]["estimated_cny"] += amount
    for bucket in buckets.values():
        bucket["estimated_cny"] = round(bucket["estimated_cny"], 10)
    return buckets


def budget_warnings(
    record: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    now: datetime | None = None,
) -> list[str]:
    """Return English, non-blocking reminders; estimates are never bills."""

    warnings: list[str] = []
    single = record.get("estimated_cost_cny")
    if (
        isinstance(single, (int, float))
        and not isinstance(single, bool)
        and single > SINGLE_LIMIT_CNY
    ):
        warnings.append(
            f"warning: single-call estimated cost {single:.4f} CNY exceeds "
            f"{SINGLE_LIMIT_CNY:.1f} CNY (estimate, not a bill)"
        )
    summary = summarize_costs(records, now=now)
    for name, limit in (
        ("today", DAILY_LIMIT_CNY),
        ("month", MONTHLY_LIMIT_CNY),
    ):
        amount = summary[name]["estimated_cny"]
        if amount > limit:
            warnings.append(
                f"warning: {name} estimated cost {amount:.4f} CNY exceeds "
                f"{limit:.1f} CNY (estimate, not a bill)"
            )
    return warnings
