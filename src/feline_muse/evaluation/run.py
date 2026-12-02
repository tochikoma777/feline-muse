"""L4 orchestration: run a fixed image set and write an EvaluationRun."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..analyze import AnalysisResult, analyze_asset
from ..canonical import content_hash, sha256_bytes
from ..errors import DatasetValidationError, EvaluationError, RecordError
from ..inference.recipe import Recipe, load_recipe
from ..input.image import load_image
from ..methods.library import MethodLibrary
from ..methods.model import MethodEntry
from ..records.store import ObservationStore
from .dataset import FixedSet, load_fixed_set
from .metrics import build_failures, compute_metrics, load_review, per_image_summary
from .model import RUN_SCHEMA_VERSION, validate_evaluation_run
from .store import EvaluationStore, StoredEvaluation


@dataclass(frozen=True)
class EvaluationResult:
    """The stored run plus the observation records it covers."""

    record: dict[str, Any]
    path: Path
    created: bool
    records: tuple[dict[str, Any], ...]
    review_template: Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def method_library_hash(library: MethodLibrary) -> str:
    """Hash the registered method identifiers, not their file order."""

    return content_hash(sorted(method.method_id for method in library.enumerate()))


def _prompt_hash(recipe: Recipe) -> str:
    return content_hash(
        {
            "system_prompt": recipe.system_prompt,
            "user_prompt_template": recipe.user_prompt_template,
        }
    )


def _run_id(
    *,
    dataset_sha256: str,
    method_id: str,
    config_hash: str,
    observation_ids: list[str],
    review_sha256: str | None,
) -> str:
    return content_hash(
        {
            "dataset_sha256": dataset_sha256,
            "method_id": method_id,
            "config_hash": config_hash,
            "observation_ids": observation_ids,
            "review_sha256": review_sha256,
        }
    )


def build_evaluation_run(
    *,
    fixed_set: FixedSet,
    library_hash: str,
    method: MethodEntry,
    recipe: Recipe,
    records: list[dict[str, Any]],
    metrics_bundle: dict[str, Any],
    review_path: str | Path | None,
    review_sha256: str | None,
    generated_at: str,
) -> dict[str, Any]:
    """Assemble a validated EvaluationRun from one fixed-set pass."""

    observation_ids = sorted(record["observation_id"] for record in records)
    if len(set(observation_ids)) != len(observation_ids):
        raise EvaluationError("a fixed-set pass produced duplicate observation ids")

    run_id = _run_id(
        dataset_sha256=fixed_set.dataset_sha256,
        method_id=method.method_id,
        config_hash=recipe.config_hash,
        observation_ids=observation_ids,
        review_sha256=review_sha256,
    )

    success_records = [record for record in records if record["status"] == "success"]
    model_observed = sorted({record["api_model"] for record in success_records})
    per_image = per_image_summary(records, fixed_set)
    failures = build_failures(records, fixed_set)

    record = {
        "run_id": run_id,
        "run_schema_version": RUN_SCHEMA_VERSION,
        "dataset_id": fixed_set.dataset_id,
        "dataset_version": fixed_set.version,
        "dataset_license": fixed_set.license,
        "dataset_sha256": fixed_set.dataset_sha256,
        "manifest_path": str(fixed_set.manifest_path),
        "method_id": method.method_id,
        "method_library_hash": library_hash,
        "recipe_name": recipe.name,
        "config_hash": recipe.config_hash,
        "model_requested": recipe.model,
        "model_observed": model_observed,
        "parameters": dict(recipe.parameters),
        "prompt_sha256": _prompt_hash(recipe),
        "observation_ids": observation_ids,
        "per_image": per_image,
        "failures": failures,
        "total_runs": metrics_bundle["total_runs"],
        "success_count": metrics_bundle["success_count"],
        "failure_count": metrics_bundle["failure_count"],
        "total_claims": metrics_bundle["total_claims"],
        "image_count": metrics_bundle["image_count"],
        "metrics": metrics_bundle["metrics"],
        "comparability": {
            "fixed_factors": {
                "dataset_sha256": fixed_set.dataset_sha256,
                "method_library_hash": library_hash,
                "model_observed": model_observed,
                "config_hash": recipe.config_hash,
            },
            "comparable_when": (
                "same dataset_sha256 + method_library_hash + model_observed"
            ),
            "note": (
                "Only runs sharing all fixed factors are comparable; "
                "otherwise show them side by side without ranking."
            ),
        },
        "review_template": f"evaluations/{run_id}-review.csv",
        "review_sha256": review_sha256,
        "review_source": str(review_path) if review_path is not None else None,
        "generated_at": generated_at,
    }
    validate_evaluation_run(record)
    return record


def write_review_template(records: list[dict[str, Any]], path: str | Path) -> bool:
    """Write a claim-level review CSV if it does not already exist."""

    review_path = Path(path)
    if review_path.exists():
        return False
    review_path.parent.mkdir(parents=True, exist_ok=True)
    with review_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["observation_id", "claim_index", "claim_text", "verdict"])
        for record in sorted(records, key=lambda item: item["observation_id"]):
            for index, claim in enumerate(record["claims"], start=1):
                writer.writerow(
                    [record["observation_id"], index, claim["text"], "unreviewed"]
                )
    return True


def _review_bytes(path: str | Path) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        raise EvaluationError(f"cannot read review file: {path}: {exc}") from exc


def _load_records_for_run(
    original: dict[str, Any], runs_dir: str | Path
) -> list[dict[str, Any]]:
    store = ObservationStore(runs_dir)
    records: list[dict[str, Any]] = []
    for observation_id in original["observation_ids"]:
        try:
            records.append(store.read(observation_id))
        except RecordError as exc:
            raise EvaluationError(
                f"cannot load observation {observation_id} from run "
                f"{original['run_id']}: {exc}"
            ) from exc
    return records


def _build_report_run(
    *,
    original: dict[str, Any],
    fixed_set: FixedSet,
    records: list[dict[str, Any]],
    review_path: str | Path,
    review_sha256: str,
    metrics_bundle: dict[str, Any],
    generated_at: str,
) -> dict[str, Any]:
    observation_ids = sorted(record["observation_id"] for record in records)
    if len(set(observation_ids)) != len(observation_ids):
        raise EvaluationError("a report pass produced duplicate observation ids")

    run_id = _run_id(
        dataset_sha256=original["dataset_sha256"],
        method_id=original["method_id"],
        config_hash=original["config_hash"],
        observation_ids=observation_ids,
        review_sha256=review_sha256,
    )
    success_records = [record for record in records if record["status"] == "success"]
    model_observed = sorted({record["api_model"] for record in success_records})
    record = {
        **original,
        "run_id": run_id,
        "observation_ids": observation_ids,
        "per_image": per_image_summary(records, fixed_set),
        "failures": build_failures(records, fixed_set),
        "total_runs": metrics_bundle["total_runs"],
        "success_count": metrics_bundle["success_count"],
        "failure_count": metrics_bundle["failure_count"],
        "total_claims": metrics_bundle["total_claims"],
        "image_count": metrics_bundle["image_count"],
        "model_observed": model_observed,
        "metrics": metrics_bundle["metrics"],
        "comparability": {
            **original["comparability"],
            "fixed_factors": {
                "dataset_sha256": original["dataset_sha256"],
                "method_library_hash": original["method_library_hash"],
                "model_observed": model_observed,
                "config_hash": original["config_hash"],
            },
        },
        "review_sha256": review_sha256,
        "review_source": str(review_path),
        "generated_at": generated_at,
    }
    validate_evaluation_run(record)
    return record


def report_evaluation(
    *,
    run_id: str,
    review_path: str | Path,
    runs_dir: str | Path = "runs",
) -> EvaluationResult:
    """Recompute metrics for an existing run using a claim-level review file.

    The original run is never modified; the reviewed metrics are appended as a
    new run whose id includes ``review_sha256``.
    """

    store = EvaluationStore(runs_dir)
    original = store.read(run_id)
    fixed_set = load_fixed_set(original["manifest_path"])
    if fixed_set.dataset_sha256 != original["dataset_sha256"]:
        raise EvaluationError(
            "fixed set hash changed since the original run; cannot compare"
        )

    records = _load_records_for_run(original, runs_dir)
    review_sha256 = sha256_bytes(_review_bytes(review_path))
    review = load_review(review_path)
    metrics_bundle = compute_metrics(records, fixed_set, review)
    report = _build_report_run(
        original=original,
        fixed_set=fixed_set,
        records=records,
        review_path=review_path,
        review_sha256=review_sha256,
        metrics_bundle=metrics_bundle,
        generated_at=_utc_now(),
    )
    stored: StoredEvaluation = store.append(report)
    template = Path(runs_dir) / original["review_template"]
    return EvaluationResult(
        record=stored.record,
        path=stored.path,
        created=stored.created,
        records=tuple(records),
        review_template=template,
    )


def run_evaluation(
    *,
    dataset_path: str | Path,
    method_id: str,
    recipe_path: str | Path,
    methods_dir: str | Path = "methods",
    runs_dir: str | Path = "runs",
    review_path: str | Path | None = None,
    base_url: str | None = None,
) -> EvaluationResult:
    """Run one fixed image set through L0–L3, then compute and store L4 metrics."""

    fixed_set = load_fixed_set(dataset_path)
    library = MethodLibrary.from_directory(methods_dir)
    method = library.select(method_id)
    effective_base_url = (
        base_url
        if base_url is not None
        else (os.environ.get("DEEPSEEK_BASE_URL") or None)
    )
    recipe = load_recipe(recipe_path, base_url=effective_base_url)

    records: list[dict[str, Any]] = []
    for image in fixed_set.images:
        asset = load_image(image.path)
        if asset.image_sha256 != image.sha256:
            raise DatasetValidationError(
                f"{fixed_set.manifest_path}: {image.image_id} hash changed after loading"
            )
        result: AnalysisResult = analyze_asset(
            asset=asset,
            method=method,
            recipe=recipe,
            runs_dir=runs_dir,
        )
        records.append(result.record)

    review = None
    review_sha256 = None
    if review_path is not None:
        review_sha256 = sha256_bytes(_review_bytes(review_path))
        review = load_review(review_path)

    metrics_bundle = compute_metrics(records, fixed_set, review)
    generated_at = _utc_now()
    run = build_evaluation_run(
        fixed_set=fixed_set,
        library_hash=method_library_hash(library),
        method=method,
        recipe=recipe,
        records=records,
        metrics_bundle=metrics_bundle,
        review_path=review_path,
        review_sha256=review_sha256,
        generated_at=generated_at,
    )

    store = EvaluationStore(runs_dir)
    stored: StoredEvaluation = store.append(run)
    template = store.review_template_path(run["run_id"])
    write_review_template(records, template)
    return EvaluationResult(
        record=stored.record,
        path=stored.path,
        created=stored.created,
        records=tuple(records),
        review_template=template,
    )
