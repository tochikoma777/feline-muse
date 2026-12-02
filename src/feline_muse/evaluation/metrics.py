"""L4 metric computation and manual-review loading."""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..errors import EvaluationError
from ..records.model import validate_observation_record
from .dataset import FixedSet

HEX64 = re.compile(r"^[0-9a-f]{64}$")
REVIEW_VERDICTS = frozenset({"hit", "miss", "unreviewed"})

CLAIMS_PER_IMAGE = "claims_per_image"
EVIDENCE_TRACEABILITY = "evidence_traceability_rate"
CONFIDENCE_COMPLETENESS = "confidence_completeness_rate"
MANUAL_HIT_RATE = "manual_hit_rate"


@dataclass(frozen=True)
class Metric:
    """A metric that distinguishes a zero denominator from a real zero."""

    name: str
    description: str
    numerator: int
    denominator: int
    unit: str

    @property
    def value(self) -> float | None:
        if self.denominator == 0:
            return None
        return self.numerator / self.denominator

    @property
    def display(self) -> str:
        if self.value is None:
            return "N/A"
        if self.unit == "ratio":
            return f"{self.value * 100:.1f}%"
        return f"{self.value:.2f}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "numerator": self.numerator,
            "denominator": self.denominator,
            "unit": self.unit,
            "value": self.value,
            "display": self.display,
        }


def load_review(path: str | Path) -> dict[tuple[str, int], str]:
    """Load a claim-level review CSV keyed by (observation_id, 1-based index)."""

    review_path = Path(path)
    try:
        handle = review_path.open(encoding="utf-8", newline="")
    except OSError as exc:
        raise EvaluationError(f"cannot read review file: {review_path}: {exc}") from exc

    with handle:
        reader = csv.DictReader(handle)
        required = {"observation_id", "claim_index", "verdict"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise EvaluationError(
                f"{review_path}: review CSV must contain columns: "
                f"{', '.join(sorted(required))}"
            )

        review: dict[tuple[str, int], str] = {}
        for row_number, row in enumerate(reader, start=2):
            observation_id = (row.get("observation_id") or "").strip()
            if not HEX64.fullmatch(observation_id):
                raise EvaluationError(
                    f"{review_path}: row {row_number}: invalid observation_id"
                )
            raw_index = (row.get("claim_index") or "").strip()
            try:
                claim_index = int(raw_index)
            except ValueError as exc:
                raise EvaluationError(
                    f"{review_path}: row {row_number}: claim_index must be an integer"
                ) from exc
            if claim_index < 1:
                raise EvaluationError(
                    f"{review_path}: row {row_number}: claim_index must be >= 1"
                )
            verdict = (row.get("verdict") or "").strip().lower()
            if verdict not in REVIEW_VERDICTS:
                raise EvaluationError(
                    f"{review_path}: row {row_number}: verdict must be hit, miss or unreviewed"
                )
            key = (observation_id, claim_index)
            if key in review:
                raise EvaluationError(
                    f"{review_path}: row {row_number}: duplicate review key {key}"
                )
            review[key] = verdict

    return review


def _manual_hit_rate(
    records: list[dict[str, Any]],
    review: dict[tuple[str, int], str] | None,
) -> Metric:
    records_by_id = {record["observation_id"]: record for record in records}
    reviewed = 0
    hits = 0
    if review:
        for (observation_id, claim_index), verdict in review.items():
            record = records_by_id.get(observation_id)
            if record is None:
                raise EvaluationError(
                    f"review references unknown observation_id: {observation_id}"
                )
            claims = record["claims"]
            if claim_index > len(claims):
                raise EvaluationError(
                    f"review references missing claim {claim_index} "
                    f"for observation {observation_id}"
                )
            if verdict not in REVIEW_VERDICTS:
                raise EvaluationError(f"unsupported review verdict: {verdict}")
            if verdict == "unreviewed":
                continue
            reviewed += 1
            hits += 1 if verdict == "hit" else 0

    return Metric(
        name=MANUAL_HIT_RATE,
        description="人工判定命中的 claims 数 ÷ 已核对 claims 数",
        numerator=hits,
        denominator=reviewed,
        unit="ratio",
    )


def compute_metrics(
    records: list[dict[str, Any]],
    fixed_set: FixedSet,
    review: dict[tuple[str, int], str] | None = None,
) -> dict[str, Any]:
    """Compute the four L4 metrics from validated observation records."""

    for record in records:
        validate_observation_record(record)

    image_count = len(fixed_set.images)
    total_claims = sum(len(record["claims"]) for record in records)
    success_count = sum(1 for record in records if record["status"] == "success")
    failure_count = sum(1 for record in records if record["status"] == "failure")

    traceable = 0
    confidence_complete = 0
    for record in records:
        lineage_complete = bool(
            record["method_id"]
            and record["api_response_sha256"]
            and record["config_hash"]
        )
        for claim in record["claims"]:
            if lineage_complete and bool(claim["evidence"].strip()):
                traceable += 1
            confidence = claim["confidence"]
            if (
                not isinstance(confidence, bool)
                and isinstance(confidence, (int, float))
                and 0.0 <= float(confidence) <= 1.0
            ):
                confidence_complete += 1

    metrics = {
        CLAIMS_PER_IMAGE: Metric(
            name=CLAIMS_PER_IMAGE,
            description="固定图片集上的 claims 总数 ÷ 图片数",
            numerator=total_claims,
            denominator=image_count,
            unit="claims/image",
        ),
        EVIDENCE_TRACEABILITY: Metric(
            name=EVIDENCE_TRACEABILITY,
            description="可回溯到方法 + API 响应哈希的 claims 数 ÷ claims 总数",
            numerator=traceable,
            denominator=total_claims,
            unit="ratio",
        ),
        CONFIDENCE_COMPLETENESS: Metric(
            name=CONFIDENCE_COMPLETENESS,
            description="含合法 confidence 的 claims 数 ÷ claims 总数",
            numerator=confidence_complete,
            denominator=total_claims,
            unit="ratio",
        ),
        MANUAL_HIT_RATE: _manual_hit_rate(records, review),
    }

    return {
        "metrics": {name: metric.to_dict() for name, metric in metrics.items()},
        "image_count": image_count,
        "total_runs": len(records),
        "success_count": success_count,
        "failure_count": failure_count,
        "total_claims": total_claims,
    }


def per_image_summary(
    records: list[dict[str, Any]], fixed_set: FixedSet
) -> list[dict[str, Any]]:
    """Summarize observations by fixed-set image."""

    by_sha: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_sha[record["image_sha256"]].append(record)

    rows: list[dict[str, Any]] = []
    for image in sorted(fixed_set.images, key=lambda item: item.image_id):
        matches = by_sha.get(image.sha256, [])
        statuses = [record["status"] for record in matches]
        if not matches:
            status = "missing"
        elif all(item == "success" for item in statuses):
            status = "success"
        elif all(item == "failure" for item in statuses):
            status = "failure"
        else:
            status = "mixed"
        rows.append(
            {
                "image_id": image.image_id,
                "image_sha256": image.sha256,
                "observation_ids": sorted(record["observation_id"] for record in matches),
                "status": status,
                "claims_count": sum(len(record["claims"]) for record in matches),
                "success_count": statuses.count("success"),
                "failure_count": statuses.count("failure"),
            }
        )
    return rows


def build_failures(
    records: list[dict[str, Any]], fixed_set: FixedSet
) -> list[dict[str, Any]]:
    """List failed observations with their fixed-set image id."""

    image_ids = {image.sha256: image.image_id for image in fixed_set.images}
    failures = [
        {
            "image_id": image_ids.get(record["image_sha256"]),
            "image_sha256": record["image_sha256"],
            "observation_id": record["observation_id"],
            "error": record["error"],
        }
        for record in records
        if record["status"] == "failure"
    ]
    return sorted(failures, key=lambda item: (item["image_id"] or "", item["observation_id"]))
