"""L0–L3 orchestration for one image / method / recipe run."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .canonical import compute_observation_id
from .cost import estimate_cost_cny
from .inference.client import DeepSeekClient, InferenceOutcome
from .inference.recipe import Recipe, load_recipe
from .input.image import InputAsset, load_image
from .methods.library import MethodLibrary
from .methods.model import MethodEntry
from .records.model import validate_observation_record
from .records.store import ObservationStore, StoredObservation


@dataclass(frozen=True)
class AnalysisResult:
    """The stored record plus whether this call created it."""

    record: dict[str, Any]
    path: Path
    created: bool


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _method_block(method: MethodEntry) -> str:
    clues = "；".join(method.applicable_clues)
    steps = "\n".join(f"{index}. {step}" for index, step in enumerate(method.steps, 1))
    return (
        f"方法：{method.name}\n"
        f"来源：{method.source_ref}\n"
        f"适用线索：{clues}\n"
        f"步骤：\n{steps}\n"
        f"输出模板：{method.output_template}\n"
        f"置信度口径：{method.confidence_scale}"
    )


def build_user_prompt(recipe: Recipe, method: MethodEntry) -> str:
    """Fill the recipe template with the selected method."""

    return recipe.user_prompt_template.replace("{method_block}", _method_block(method))


def build_observation_record(
    asset: InputAsset,
    method: MethodEntry,
    recipe: Recipe,
    outcome: InferenceOutcome,
) -> dict[str, Any]:
    """Build and validate the record for a success or failure outcome."""

    status = "success" if outcome.ok else "failure"
    error = None if outcome.ok else (outcome.error or "unknown inference failure")
    created_at = _utc_now()
    record: dict[str, Any] = {
        "observation_id": compute_observation_id(
            image_sha256=asset.image_sha256,
            method_id=method.method_id,
            api_response_sha256=outcome.api_response_sha256,
            config_hash=recipe.config_hash,
        ),
        "image_sha256": asset.image_sha256,
        "method_id": method.method_id,
        "api_model": outcome.api_model or recipe.model,
        "api_response_sha256": outcome.api_response_sha256,
        "config_hash": recipe.config_hash,
        "claims": [claim.to_dict() for claim in outcome.claims],
        "created_at": created_at,
        "status": status,
        "error": error,
    }
    if outcome.ok and outcome.usage:
        record["usage"] = outcome.usage
        record["estimated_cost_cny"] = estimate_cost_cny(outcome.usage, created_at)
    validate_observation_record(record)
    return record


def analyze_asset(
    *,
    asset: InputAsset,
    method: MethodEntry,
    recipe: Recipe,
    runs_dir: str | Path = "runs",
) -> AnalysisResult:
    """Run L2 and L3 for an already-loaded image, method and recipe."""

    outcome = DeepSeekClient(recipe).analyze(
        asset.data,
        asset.media_type,
        build_user_prompt(recipe, method),
    )
    record = build_observation_record(asset, method, recipe, outcome)
    stored: StoredObservation = ObservationStore(runs_dir).append(record)
    return AnalysisResult(record=stored.record, path=stored.path, created=stored.created)


def analyze_image(
    *,
    image_path: str | Path,
    method_id: str,
    recipe_path: str | Path,
    methods_dir: str | Path = "methods",
    runs_dir: str | Path = "runs",
) -> AnalysisResult:
    """Run the L0–L3 pipeline and append the resulting observation."""

    asset = load_image(image_path)
    method = MethodLibrary.from_directory(methods_dir).select(method_id)
    base_url = os.environ.get("DEEPSEEK_BASE_URL") or None
    recipe = load_recipe(recipe_path, base_url=base_url)
    return analyze_asset(asset=asset, method=method, recipe=recipe, runs_dir=runs_dir)
