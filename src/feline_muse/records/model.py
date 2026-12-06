"""ObservationRecord contract validation."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..cost import USAGE_KEYS
from ..errors import RecordValidationError

HEX64 = re.compile(r"^[0-9a-f]{64}$")
STATUSES = frozenset({"success", "failure"})
REQUIRED_FIELDS = frozenset(
    {
        "observation_id",
        "image_sha256",
        "method_id",
        "api_model",
        "api_response_sha256",
        "config_hash",
        "claims",
        "created_at",
        "status",
        "error",
    }
)
OPTIONAL_FIELDS = frozenset({"usage", "estimated_cost_cny"})
CLAIM_FIELDS = frozenset({"text", "evidence", "confidence"})


def _hex(value: Any, field: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise RecordValidationError(f"record field '{field}' must be a 64-character hex hash")
    return value


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RecordValidationError(f"record field '{field}' must be a non-empty string")
    return value


def validate_observation_record(record: Any) -> None:
    """Raise when a record does not satisfy the append-only contract."""

    if not isinstance(record, dict):
        raise RecordValidationError("observation record must be a JSON object")

    missing = sorted(REQUIRED_FIELDS - set(record))
    if missing:
        raise RecordValidationError(f"record missing required field(s): {', '.join(missing)}")
    unknown = sorted(set(record) - REQUIRED_FIELDS - OPTIONAL_FIELDS)
    if unknown:
        raise RecordValidationError(f"record has unknown field(s): {', '.join(unknown)}")

    _hex(record["observation_id"], "observation_id")
    _hex(record["image_sha256"], "image_sha256")
    _hex(record["method_id"], "method_id")
    _hex(record["config_hash"], "config_hash")
    _non_empty_string(record["api_model"], "api_model")

    response_hash = record["api_response_sha256"]
    if response_hash is not None:
        _hex(response_hash, "api_response_sha256")

    created_at = _non_empty_string(record["created_at"], "created_at")
    try:
        datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RecordValidationError(
            f"record field 'created_at' is not an ISO 8601 timestamp: {created_at}"
        ) from exc

    status = record["status"]
    if status not in STATUSES:
        raise RecordValidationError("record field 'status' must be 'success' or 'failure'")

    usage = record.get("usage")
    estimated = record.get("estimated_cost_cny")
    if status == "failure" and (usage is not None or estimated is not None):
        raise RecordValidationError("failure records cannot include usage or estimated cost")
    if usage is not None:
        if not isinstance(usage, dict):
            raise RecordValidationError("record field 'usage' must be an object")
        for key, value in usage.items():
            if key not in USAGE_KEYS:
                raise RecordValidationError(f"record field 'usage' has unknown key: {key}")
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise RecordValidationError(
                    f"record field 'usage.{key}' must be a non-negative integer"
                )
    if estimated is not None:
        if (
            isinstance(estimated, bool)
            or not isinstance(estimated, (int, float))
            or estimated < 0
        ):
            raise RecordValidationError(
                "record field 'estimated_cost_cny' must be a non-negative number"
            )

    claims = record["claims"]
    if not isinstance(claims, list):
        raise RecordValidationError("record field 'claims' must be an array")

    if status == "success" and not claims:
        raise RecordValidationError("successful records must contain at least one claim")
    if status == "success" and record["api_response_sha256"] is None:
        raise RecordValidationError("successful records must include an API response hash")
    if status == "failure" and claims:
        raise RecordValidationError("failure records must have an empty claims array")

    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise RecordValidationError(f"claims[{index}] must be an object")
        missing_claim = sorted(CLAIM_FIELDS - set(claim))
        if missing_claim:
            raise RecordValidationError(
                f"claims[{index}] missing field(s): {', '.join(missing_claim)}"
            )
        unknown_claim = sorted(set(claim) - CLAIM_FIELDS)
        if unknown_claim:
            raise RecordValidationError(
                f"claims[{index}] has unknown field(s): {', '.join(unknown_claim)}"
            )
        _non_empty_string(claim["text"], f"claims[{index}].text")
        _non_empty_string(claim["evidence"], f"claims[{index}].evidence")
        confidence = claim["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise RecordValidationError(f"claims[{index}].confidence must be a number")
        if not 0.0 <= float(confidence) <= 1.0:
            raise RecordValidationError(
                f"claims[{index}].confidence must be between 0 and 1"
            )

    error = record["error"]
    if status == "failure":
        if not isinstance(error, str) or not error.strip():
            raise RecordValidationError("failure records must include a non-empty error")
    elif error is not None:
        raise RecordValidationError("successful records must have error=null")
