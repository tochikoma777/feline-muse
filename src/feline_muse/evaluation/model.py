"""EvaluationRun contract validation."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..errors import EvaluationError

HEX64 = re.compile(r"^[0-9a-f]{64}$")
RUN_SCHEMA_VERSION = "1"
STATUSES = frozenset({"success", "failure", "mixed", "missing"})
METRIC_NAMES = frozenset(
    {
        "claims_per_image",
        "evidence_traceability_rate",
        "confidence_completeness_rate",
        "manual_hit_rate",
    }
)

REQUIRED_FIELDS = frozenset(
    {
        "run_id",
        "run_schema_version",
        "dataset_id",
        "dataset_version",
        "dataset_license",
        "dataset_sha256",
        "manifest_path",
        "method_id",
        "method_library_hash",
        "recipe_name",
        "config_hash",
        "model_requested",
        "model_observed",
        "parameters",
        "prompt_sha256",
        "observation_ids",
        "per_image",
        "failures",
        "total_runs",
        "success_count",
        "failure_count",
        "total_claims",
        "image_count",
        "metrics",
        "comparability",
        "review_template",
        "review_sha256",
        "review_source",
        "generated_at",
    }
)

PER_IMAGE_FIELDS = frozenset(
    {
        "image_id",
        "image_sha256",
        "observation_ids",
        "status",
        "claims_count",
        "success_count",
        "failure_count",
    }
)
FAILURE_FIELDS = frozenset({"image_id", "image_sha256", "observation_id", "error"})
METRIC_FIELDS = frozenset(
    {"name", "description", "numerator", "denominator", "unit", "value", "display"}
)


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EvaluationError(f"evaluation field '{field}' must be a non-empty string")
    return value


def _hex(value: Any, field: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise EvaluationError(
            f"evaluation field '{field}' must be a 64-character hex hash"
        )
    return value


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise EvaluationError(
            f"evaluation field '{field}' must be a non-negative integer"
        )
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise EvaluationError(f"evaluation field '{field}' must be a positive integer")
    return value


def _validate_claim_count(value: Any, field: str, status: str) -> None:
    count = _non_negative_int(value, field)
    if status == "success" and count == 0:
        raise EvaluationError(
            f"evaluation field '{field}' must be > 0 for a successful image"
        )


def _validate_per_image(records: Any) -> None:
    if not isinstance(records, list):
        raise EvaluationError("evaluation field 'per_image' must be an array")
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            raise EvaluationError(f"per_image[{index}] must be an object")
        missing = sorted(PER_IMAGE_FIELDS - set(item))
        if missing:
            raise EvaluationError(
                f"per_image[{index}] missing field(s): {', '.join(missing)}"
            )
        unknown = sorted(set(item) - PER_IMAGE_FIELDS)
        if unknown:
            raise EvaluationError(
                f"per_image[{index}] has unknown field(s): {', '.join(unknown)}"
            )
        _non_empty_string(item["image_id"], f"per_image[{index}].image_id")
        _hex(item["image_sha256"], f"per_image[{index}].image_sha256")
        if not isinstance(item["observation_ids"], list):
            raise EvaluationError(f"per_image[{index}].observation_ids must be an array")
        for obs_index, observation_id in enumerate(item["observation_ids"]):
            _hex(observation_id, f"per_image[{index}].observation_ids[{obs_index}]")
        status = item["status"]
        if status not in STATUSES:
            raise EvaluationError(f"per_image[{index}].status is not supported: {status}")
        _validate_claim_count(item["claims_count"], f"per_image[{index}].claims_count", status)
        success_count = _non_negative_int(
            item["success_count"], f"per_image[{index}].success_count"
        )
        failure_count = _non_negative_int(
            item["failure_count"], f"per_image[{index}].failure_count"
        )
        if len(item["observation_ids"]) != success_count + failure_count:
            raise EvaluationError(
                f"per_image[{index}] observation count does not match success+failure"
            )


def _validate_failures(records: Any) -> None:
    if not isinstance(records, list):
        raise EvaluationError("evaluation field 'failures' must be an array")
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            raise EvaluationError(f"failures[{index}] must be an object")
        missing = sorted(FAILURE_FIELDS - set(item))
        if missing:
            raise EvaluationError(
                f"failures[{index}] missing field(s): {', '.join(missing)}"
            )
        unknown = sorted(set(item) - FAILURE_FIELDS)
        if unknown:
            raise EvaluationError(
                f"failures[{index}] has unknown field(s): {', '.join(unknown)}"
            )
        if item["image_id"] is not None:
            _non_empty_string(item["image_id"], f"failures[{index}].image_id")
        _hex(item["image_sha256"], f"failures[{index}].image_sha256")
        _hex(item["observation_id"], f"failures[{index}].observation_id")
        _non_empty_string(item["error"], f"failures[{index}].error")


def _validate_metrics(metrics: Any) -> None:
    if not isinstance(metrics, dict):
        raise EvaluationError("evaluation field 'metrics' must be an object")
    if set(metrics) != METRIC_NAMES:
        raise EvaluationError(
            "evaluation metrics must contain exactly: " + ", ".join(sorted(METRIC_NAMES))
        )
    for name, value in metrics.items():
        if not isinstance(value, dict):
            raise EvaluationError(f"metric '{name}' must be an object")
        missing = sorted(METRIC_FIELDS - set(value))
        if missing:
            raise EvaluationError(f"metric '{name}' missing field(s): {', '.join(missing)}")
        unknown = sorted(set(value) - METRIC_FIELDS)
        if unknown:
            raise EvaluationError(f"metric '{name}' has unknown field(s): {', '.join(unknown)}")
        if value["name"] != name:
            raise EvaluationError(f"metric '{name}' name field does not match its key")
        _non_empty_string(value["description"], f"metric '{name}' description")
        numerator = _non_negative_int(value["numerator"], f"metric '{name}' numerator")
        denominator = _non_negative_int(
            value["denominator"], f"metric '{name}' denominator"
        )
        unit = value["unit"]
        if unit not in {"ratio", "claims/image"}:
            raise EvaluationError(f"metric '{name}' has unsupported unit: {unit}")
        numeric = value["value"]
        if denominator == 0:
            if numeric is not None:
                raise EvaluationError(
                    f"metric '{name}' must use null when the denominator is 0"
                )
        else:
            if isinstance(numeric, bool) or not isinstance(numeric, (int, float)):
                raise EvaluationError(f"metric '{name}' value must be a number or null")
            if unit == "ratio" and not 0.0 <= float(numeric) <= 1.0:
                raise EvaluationError(f"metric '{name}' ratio must be between 0 and 1")
            if unit == "claims/image" and float(numeric) < 0:
                raise EvaluationError(f"metric '{name}' value must be >= 0")
        _non_empty_string(value["display"], f"metric '{name}' display")


def _validate_comparability(value: Any, record: dict[str, Any]) -> None:
    if not isinstance(value, dict):
        raise EvaluationError("evaluation field 'comparability' must be an object")
    required = {"fixed_factors", "comparable_when", "note"}
    missing = sorted(required - set(value))
    if missing:
        raise EvaluationError(
            f"comparability missing field(s): {', '.join(missing)}"
        )
    unknown = sorted(set(value) - required)
    if unknown:
        raise EvaluationError(
            f"comparability has unknown field(s): {', '.join(unknown)}"
        )
    factors = value["fixed_factors"]
    if not isinstance(factors, dict):
        raise EvaluationError("comparability.fixed_factors must be an object")
    expected = {
        "dataset_sha256": record["dataset_sha256"],
        "method_library_hash": record["method_library_hash"],
        "model_observed": record["model_observed"],
        "config_hash": record["config_hash"],
    }
    if factors != expected:
        raise EvaluationError(
            "comparability.fixed_factors must match the run's fixed factors"
        )
    _non_empty_string(value["comparable_when"], "comparability.comparable_when")
    _non_empty_string(value["note"], "comparability.note")


def validate_evaluation_run(record: Any) -> None:
    """Raise when an evaluation run does not satisfy the L4 contract."""

    if not isinstance(record, dict):
        raise EvaluationError("evaluation run must be a JSON object")

    missing = sorted(REQUIRED_FIELDS - set(record))
    if missing:
        raise EvaluationError(f"evaluation run missing field(s): {', '.join(missing)}")
    unknown = sorted(set(record) - REQUIRED_FIELDS)
    if unknown:
        raise EvaluationError(f"evaluation run has unknown field(s): {', '.join(unknown)}")

    if record["run_schema_version"] != RUN_SCHEMA_VERSION:
        raise EvaluationError(
            f"unsupported run_schema_version: {record['run_schema_version']}"
        )

    for field in (
        "run_id",
        "dataset_sha256",
        "method_id",
        "method_library_hash",
        "config_hash",
        "prompt_sha256",
    ):
        _hex(record[field], field)

    for field in (
        "dataset_id",
        "dataset_version",
        "dataset_license",
        "manifest_path",
        "recipe_name",
        "model_requested",
        "review_template",
    ):
        _non_empty_string(record[field], field)

    model_observed = record["model_observed"]
    if not isinstance(model_observed, list):
        raise EvaluationError("evaluation field 'model_observed' must be an array")
    for index, model in enumerate(model_observed):
        _non_empty_string(model, f"model_observed[{index}]")

    if not isinstance(record["parameters"], dict):
        raise EvaluationError("evaluation field 'parameters' must be an object")

    observation_ids = record["observation_ids"]
    if not isinstance(observation_ids, list):
        raise EvaluationError("evaluation field 'observation_ids' must be an array")
    for index, observation_id in enumerate(observation_ids):
        _hex(observation_id, f"observation_ids[{index}]")
    if len(set(observation_ids)) != len(observation_ids):
        raise EvaluationError("evaluation field 'observation_ids' must be unique")

    _validate_per_image(record["per_image"])
    _validate_failures(record["failures"])

    total_runs = _non_negative_int(record["total_runs"], "total_runs")
    success_count = _non_negative_int(record["success_count"], "success_count")
    failure_count = _non_negative_int(record["failure_count"], "failure_count")
    total_claims = _non_negative_int(record["total_claims"], "total_claims")
    _positive_int(record["image_count"], "image_count")

    if total_runs != len(observation_ids):
        raise EvaluationError("total_runs must equal len(observation_ids)")
    if success_count + failure_count != total_runs:
        raise EvaluationError("success_count + failure_count must equal total_runs")
    if len(record["failures"]) != failure_count:
        raise EvaluationError("failures length must equal failure_count")
    if total_claims < 0:
        raise EvaluationError("total_claims must be >= 0")

    _validate_metrics(record["metrics"])
    _validate_comparability(record["comparability"], record)

    review_source = record["review_source"]
    review_sha256 = record["review_sha256"]
    if review_source is None:
        if review_sha256 is not None:
            raise EvaluationError("review_sha256 must be null when review_source is null")
    else:
        _non_empty_string(review_source, "review_source")
        _hex(review_sha256, "review_sha256")

    generated_at = _non_empty_string(record["generated_at"], "generated_at")
    try:
        datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvaluationError(
            f"evaluation field 'generated_at' is not an ISO 8601 timestamp: {generated_at}"
        ) from exc
