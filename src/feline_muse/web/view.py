"""L5 ViewInference derivation from observation records."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Sequence

from ..canonical import canonical_json, content_hash
from ..errors import RecordError, ViewError, ViewNotFoundError
from ..records.model import validate_observation_record
from ..records.store import ObservationStore

HEX64 = re.compile(r"^[0-9a-f]{64}$")
VIEW_SCHEMA_VERSION = "1"
VIEW_FIELDS = frozenset(
    {
        "view_id",
        "observation_ids",
        "claims",
        "method_coverage",
        "view_schema_version",
        "generated_at",
        "summary",
    }
)
SUMMARY_FIELDS = frozenset(
    {
        "claim_count",
        "method_count",
        "confidence_min",
        "confidence_max",
        "high_confidence_count",
        "top_claims",
        "methods",
    }
)
TOP_CLAIM_FIELDS = frozenset({"text", "evidence", "confidence"})
SUMMARY_METHOD_FIELDS = frozenset({"method_id", "claim_count"})
CLAIM_FIELDS = frozenset(
    {
        "text",
        "evidence",
        "confidence",
        "observation_id",
        "method_id",
        "image_sha256",
        "claim_index",
    }
)
COVERAGE_FIELDS = frozenset(
    {
        "method_id",
        "claim_count",
        "observation_count",
        "success_count",
        "failure_count",
    }
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _without_created_at(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "created_at"}


def _view_id(observation_ids: list[str]) -> str:
    return content_hash(
        {
            "observation_ids": observation_ids,
            "view_schema_version": VIEW_SCHEMA_VERSION,
        }
    )


def _build_summary(
    claims: list[dict[str, Any]], coverage: list[dict[str, Any]]
) -> dict[str, Any]:
    """Derive a deterministic overview from existing claims only (no new facts)."""

    methods = [
        {"method_id": item["method_id"], "claim_count": item["claim_count"]}
        for item in coverage
        if item["claim_count"] > 0
    ]
    methods.sort(key=lambda item: (-item["claim_count"], item["method_id"]))

    if claims:
        confidences = [claim["confidence"] for claim in claims]
        confidence_min: float | int | None = min(confidences)
        confidence_max: float | int | None = max(confidences)
    else:
        confidence_min = None
        confidence_max = None

    top_claims: list[dict[str, Any]] = []
    seen_texts: set[str] = set()
    ordered = sorted(
        claims,
        key=lambda claim: (-claim["confidence"], claim["observation_id"], claim["claim_index"]),
    )
    for claim in ordered:
        if claim["text"] in seen_texts:
            continue
        seen_texts.add(claim["text"])
        top_claims.append(
            {
                "text": claim["text"],
                "evidence": claim["evidence"],
                "confidence": claim["confidence"],
            }
        )
        if len(top_claims) == 3:
            break

    return {
        "claim_count": len(claims),
        "method_count": len(methods),
        "confidence_min": confidence_min,
        "confidence_max": confidence_max,
        "high_confidence_count": sum(
            1 for claim in claims if claim["confidence"] >= 0.8
        ),
        "top_claims": top_claims,
        "methods": methods,
    }


def build_view_from_records(
    records: Sequence[dict[str, Any]],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Derive a ViewInference; never writes back to the record store."""

    if not records:
        raise ViewError("at least one observation record is required")

    by_id: dict[str, dict[str, Any]] = {}
    for record in records:
        validate_observation_record(record)
        observation_id = record["observation_id"]
        existing = by_id.get(observation_id)
        if existing is not None:
            if canonical_json(_without_created_at(existing)) != canonical_json(
                _without_created_at(record)
            ):
                raise ViewError(
                    f"observation {observation_id} appears with different payloads"
                )
            continue
        by_id[observation_id] = record

    observation_ids = sorted(by_id)
    claims: list[dict[str, Any]] = []
    coverage: dict[str, dict[str, Any]] = {}

    for observation_id in observation_ids:
        record = by_id[observation_id]
        method_id = record["method_id"]
        method_coverage = coverage.setdefault(
            method_id,
            {
                "method_id": method_id,
                "claim_count": 0,
                "observation_count": 0,
                "success_count": 0,
                "failure_count": 0,
            },
        )
        method_coverage["observation_count"] += 1
        method_coverage["success_count"] += 1 if record["status"] == "success" else 0
        method_coverage["failure_count"] += 1 if record["status"] == "failure" else 0

        for claim_index, claim in enumerate(record["claims"], start=1):
            method_coverage["claim_count"] += 1
            claims.append(
                {
                    "text": claim["text"],
                    "evidence": claim["evidence"],
                    "confidence": claim["confidence"],
                    "observation_id": observation_id,
                    "method_id": method_id,
                    "image_sha256": record["image_sha256"],
                    "claim_index": claim_index,
                }
            )

    method_coverage = [coverage[key] for key in sorted(coverage)]
    return {
        "view_id": _view_id(observation_ids),
        "observation_ids": observation_ids,
        "claims": claims,
        "method_coverage": method_coverage,
        "view_schema_version": VIEW_SCHEMA_VERSION,
        "generated_at": generated_at or _utc_now(),
        "summary": _build_summary(claims, method_coverage),
    }


def build_view_from_store(
    store: ObservationStore,
    observation_ids: Sequence[str],
) -> dict[str, Any]:
    """Load records by id and derive a view; any missing id rejects the whole view."""

    unique_ids = sorted(set(observation_ids))
    if not unique_ids:
        raise ViewError("at least one observation id is required")

    records: list[dict[str, Any]] = []
    for observation_id in unique_ids:
        if not HEX64.fullmatch(observation_id):
            raise ViewError(f"invalid observation_id: {observation_id}")
        try:
            records.append(store.read(observation_id))
        except RecordError as exc:
            raise ViewNotFoundError(
                f"observation not found or unreadable: {observation_id}: {exc}"
            ) from exc
    return build_view_from_records(records)


def validate_view(view: Any) -> None:
    """Raise when a ViewInference does not satisfy the L5 contract."""

    if not isinstance(view, dict):
        raise ViewError("view must be a JSON object")
    missing = sorted(VIEW_FIELDS - set(view))
    if missing:
        raise ViewError(f"view missing field(s): {', '.join(missing)}")
    unknown = sorted(set(view) - VIEW_FIELDS)
    if unknown:
        raise ViewError(f"view has unknown field(s): {', '.join(unknown)}")

    if view["view_schema_version"] != VIEW_SCHEMA_VERSION:
        raise ViewError(f"unsupported view_schema_version: {view['view_schema_version']}")

    observation_ids = view["observation_ids"]
    if not isinstance(observation_ids, list) or not observation_ids:
        raise ViewError("view.observation_ids must be a non-empty array")
    for index, observation_id in enumerate(observation_ids):
        if not isinstance(observation_id, str) or not HEX64.fullmatch(observation_id):
            raise ViewError(f"view.observation_ids[{index}] is not a hex hash")
    if len(set(observation_ids)) != len(observation_ids) or observation_ids != sorted(
        observation_ids
    ):
        raise ViewError("view.observation_ids must be unique and sorted")

    if view["view_id"] != _view_id(observation_ids):
        raise ViewError("view.view_id does not match observation_ids and schema version")

    claims = view["claims"]
    if not isinstance(claims, list):
        raise ViewError("view.claims must be an array")
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise ViewError(f"view.claims[{index}] must be an object")
        missing_claim = sorted(CLAIM_FIELDS - set(claim))
        if missing_claim:
            raise ViewError(
                f"view.claims[{index}] missing field(s): {', '.join(missing_claim)}"
            )
        unknown_claim = sorted(set(claim) - CLAIM_FIELDS)
        if unknown_claim:
            raise ViewError(
                f"view.claims[{index}] has unknown field(s): {', '.join(unknown_claim)}"
            )
        for field in ("text", "evidence"):
            if not isinstance(claim[field], str) or not claim[field].strip():
                raise ViewError(f"view.claims[{index}].{field} must be non-empty")
        if not isinstance(claim["observation_id"], str) or not HEX64.fullmatch(
            claim["observation_id"]
        ):
            raise ViewError(f"view.claims[{index}].observation_id is not a hex hash")
        if not isinstance(claim["method_id"], str) or not HEX64.fullmatch(claim["method_id"]):
            raise ViewError(f"view.claims[{index}].method_id is not a hex hash")
        if not isinstance(claim["image_sha256"], str) or not HEX64.fullmatch(
            claim["image_sha256"]
        ):
            raise ViewError(f"view.claims[{index}].image_sha256 is not a hex hash")
        confidence = claim["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ViewError(f"view.claims[{index}].confidence must be a number")
        if not 0.0 <= float(confidence) <= 1.0:
            raise ViewError(f"view.claims[{index}].confidence must be between 0 and 1")
        claim_index = claim["claim_index"]
        if isinstance(claim_index, bool) or not isinstance(claim_index, int) or claim_index < 1:
            raise ViewError(f"view.claims[{index}].claim_index must be >= 1")

    coverage = view["method_coverage"]
    if not isinstance(coverage, list):
        raise ViewError("view.method_coverage must be an array")
    for index, item in enumerate(coverage):
        if not isinstance(item, dict):
            raise ViewError(f"view.method_coverage[{index}] must be an object")
        missing_coverage = sorted(COVERAGE_FIELDS - set(item))
        if missing_coverage:
            raise ViewError(
                f"view.method_coverage[{index}] missing field(s): "
                f"{', '.join(missing_coverage)}"
            )
        unknown_coverage = sorted(set(item) - COVERAGE_FIELDS)
        if unknown_coverage:
            raise ViewError(
                f"view.method_coverage[{index}] has unknown field(s): "
                f"{', '.join(unknown_coverage)}"
            )
        if not isinstance(item["method_id"], str) or not HEX64.fullmatch(item["method_id"]):
            raise ViewError(f"view.method_coverage[{index}].method_id is not a hex hash")
        for field in ("claim_count", "observation_count", "success_count", "failure_count"):
            value = item[field]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ViewError(
                    f"view.method_coverage[{index}].{field} must be a non-negative integer"
                )

    summary = view["summary"]
    if not isinstance(summary, dict):
        raise ViewError("view.summary must be an object")
    missing_summary = sorted(SUMMARY_FIELDS - set(summary))
    if missing_summary:
        raise ViewError(
            f"view.summary missing field(s): {', '.join(missing_summary)}"
        )
    unknown_summary = sorted(set(summary) - SUMMARY_FIELDS)
    if unknown_summary:
        raise ViewError(f"view.summary has unknown field(s): {', '.join(unknown_summary)}")
    for field in ("claim_count", "method_count", "high_confidence_count"):
        value = summary[field]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ViewError(f"view.summary.{field} must be a non-negative integer")
    if summary["claim_count"] != len(claims):
        raise ViewError("view.summary.claim_count does not match view.claims")
    for field in ("confidence_min", "confidence_max"):
        value = summary[field]
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0.0 <= float(value) <= 1.0
        ):
            raise ViewError(f"view.summary.{field} must be between 0 and 1 or null")
    if (summary["confidence_min"] is None) != (summary["confidence_max"] is None):
        raise ViewError("view.summary confidence bounds must both be null or both numbers")
    top_claims = summary["top_claims"]
    if not isinstance(top_claims, list) or len(top_claims) > 3:
        raise ViewError("view.summary.top_claims must be an array of at most 3 items")
    for index, item in enumerate(top_claims):
        if not isinstance(item, dict):
            raise ViewError(f"view.summary.top_claims[{index}] must be an object")
        if set(item) != TOP_CLAIM_FIELDS:
            raise ViewError(f"view.summary.top_claims[{index}] has invalid fields")
        for field in ("text", "evidence"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ViewError(
                    f"view.summary.top_claims[{index}].{field} must be non-empty"
                )
        confidence = item["confidence"]
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0.0 <= float(confidence) <= 1.0
        ):
            raise ViewError(
                f"view.summary.top_claims[{index}].confidence must be between 0 and 1"
            )
    methods = summary["methods"]
    if not isinstance(methods, list):
        raise ViewError("view.summary.methods must be an array")
    for index, item in enumerate(methods):
        if not isinstance(item, dict) or set(item) != SUMMARY_METHOD_FIELDS:
            raise ViewError(f"view.summary.methods[{index}] has invalid fields")
        if not isinstance(item["method_id"], str) or not HEX64.fullmatch(
            item["method_id"]
        ):
            raise ViewError(f"view.summary.methods[{index}].method_id is not a hex hash")
        value = item["claim_count"]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ViewError(
                f"view.summary.methods[{index}].claim_count must be a non-negative integer"
            )

    generated_at = view["generated_at"]
    if not isinstance(generated_at, str) or not generated_at:
        raise ViewError("view.generated_at must be a non-empty string")
    try:
        datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ViewError(
            f"view.generated_at is not an ISO 8601 timestamp: {generated_at}"
        ) from exc
