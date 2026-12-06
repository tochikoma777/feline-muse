"""Usage parsing, cost estimation and budget warning tests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from feline_muse.cost import (
    BEIJING,
    budget_warnings,
    estimate_cost_cny,
    is_peak,
    parse_usage,
    summarize_costs,
)
from helpers import observation_record


def test_parse_usage_extracts_token_counters() -> None:
    data = {
        "usage": {
            "prompt_tokens": 568,
            "completion_tokens": 289,
            "total_tokens": 857,
            "prompt_cache_hit_tokens": 384,
            "prompt_cache_miss_tokens": 184,
            "prompt_tokens_details": {"cached_tokens": 384},
        }
    }

    assert parse_usage(data) == {
        "prompt_tokens": 568,
        "completion_tokens": 289,
        "total_tokens": 857,
        "prompt_cache_hit_tokens": 384,
        "prompt_cache_miss_tokens": 184,
        "cached_tokens": 384,
    }


def test_parse_usage_ignores_invalid_values_and_absence() -> None:
    assert parse_usage({}) is None
    assert parse_usage({"usage": "not an object"}) is None
    assert parse_usage({"usage": {"prompt_tokens": -1, "completion_tokens": True}}) is None


def test_peak_hours_use_beijing_weekday_calendar() -> None:
    assert is_peak("2026-12-04T10:00:00+08:00") is True
    assert is_peak("2026-12-04T15:00:00+08:00") is True
    assert is_peak("2026-12-04T13:00:00+08:00") is False
    assert is_peak("2026-12-04T20:00:00+08:00") is False
    assert is_peak("2026-12-06T10:00:00+08:00") is False


def test_estimate_idle_and_peak_prices() -> None:
    usage = {
        "prompt_tokens": 568,
        "prompt_cache_hit_tokens": 384,
        "prompt_cache_miss_tokens": 184,
        "completion_tokens": 289,
    }
    idle = estimate_cost_cny(usage, "2026-12-02T15:40:23Z")
    peak = estimate_cost_cny(usage, "2026-12-04T10:00:00+08:00")

    assert idle == 0.00134768
    assert peak == 0.00269536


def test_missing_cache_detail_is_billed_as_miss() -> None:
    usage = {
        "prompt_tokens": 568,
        "prompt_cache_hit_tokens": 384,
        "completion_tokens": 289,
    }
    from_details = {
        "prompt_tokens": 568,
        "prompt_tokens_details": {"cached_tokens": 384},
        "completion_tokens": 289,
    }

    assert estimate_cost_cny(usage, "2026-12-02T15:40:23Z") == 0.00134768
    assert estimate_cost_cny(from_details, "2026-12-02T15:40:23Z") == 0.00134768


def test_summarize_costs_buckets_by_beijing_today_month_all() -> None:
    records: list[dict[str, Any]] = [
        observation_record(created_at="2026-12-06T02:00:00Z", estimated_cost_cny=0.2),
        observation_record(created_at="2026-12-05T02:00:00Z", estimated_cost_cny=0.3),
        observation_record(created_at="2026-11-05T02:00:00Z", estimated_cost_cny=0.5),
        observation_record(created_at="2026-12-06T02:00:00Z"),
    ]
    now = datetime(2026, 12, 6, 12, 0, tzinfo=BEIJING)

    summary = summarize_costs(records, now=now)

    assert summary["today"] == {"calls": 1, "estimated_cny": 0.2}
    assert summary["month"] == {"calls": 2, "estimated_cny": 0.5}
    assert summary["all"] == {"calls": 3, "estimated_cny": 1.0}


def test_single_call_warning_does_not_block() -> None:
    record = observation_record(
        created_at="2026-12-06T02:00:00Z", estimated_cost_cny=0.2
    )

    warnings = budget_warnings(
        record, [record], now=datetime(2026, 12, 6, 12, 0, tzinfo=BEIJING)
    )

    assert len(warnings) == 1
    assert "single-call" in warnings[0]
    assert "0.1000" in warnings[0] or "0.1 CNY" in warnings[0]
    assert "estimate, not a bill" in warnings[0]


def test_daily_and_monthly_warnings() -> None:
    now = datetime(2026, 12, 6, 12, 0, tzinfo=BEIJING)
    cheap = observation_record(created_at="2026-12-06T02:00:00Z", estimated_cost_cny=0.05)
    daily = [observation_record(created_at="2026-12-06T02:00:00Z", estimated_cost_cny=0.5) for _ in range(3)]
    monthly = [observation_record(created_at="2026-12-05T02:00:00Z", estimated_cost_cny=4.0) for _ in range(3)]

    daily_warnings = budget_warnings(cheap, daily + [cheap], now=now)
    monthly_warnings = budget_warnings(cheap, monthly + [cheap], now=now)

    assert any("today" in warning for warning in daily_warnings)
    assert any("month" in warning for warning in monthly_warnings)
    assert summarize_costs(daily + [cheap], now=now)["today"]["estimated_cny"] == 1.55
