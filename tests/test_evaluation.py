"""L4 fixed image set, metrics, run record and store tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import feline_muse.analyze as analyze_module
from feline_muse.canonical import sha256_bytes
from feline_muse.errors import (
    DatasetValidationError,
    EvaluationConflictError,
    EvaluationError,
)
from feline_muse.evaluation import (
    EvaluationStore,
    compute_metrics,
    load_fixed_set,
    load_review,
    report_evaluation,
    run_evaluation,
)
from feline_muse.evaluation.dataset import FixedSet
from feline_muse.inference.client import InferenceOutcome
from feline_muse.inference.parse import Claim
from feline_muse.methods.library import MethodLibrary
from helpers import PNG_1X1, observation_record, sha256

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets" / "fixed-set-v1" / "manifest.json"
RECIPE = ROOT / "recipes" / "deepseek-default.json"


def _load_repo_set():
    return load_fixed_set(DATASET)


def _write_manifest(tmp_path: Path, **overrides) -> Path:
    image = tmp_path / "one.png"
    image.write_bytes(PNG_1X1)
    image_record = {
        "image_id": "one",
        "file": "one.png",
        "width": 1,
        "height": 1,
        "sha256": sha256(PNG_1X1),
        "ground_truth": {"object_count": 1, "summary": "一个物体"},
    }
    image_record.update(overrides.pop("image", {}))
    data = {
        "schema_version": "1",
        "dataset_id": "test-set",
        "version": "1",
        "license": "CC0-1.0",
        "images": [image_record],
    }
    data.update(overrides)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return manifest


def _fake_success(self, image_bytes, media_type, user_prompt):
    body = b'{"model":"deepseek-flash"}'
    return InferenceOutcome(
        ok=True,
        raw_body=body,
        api_response_sha256=sha256_bytes(image_bytes + b"fake-response"),
        api_model="deepseek-flash",
        claims=(Claim(text="线索", evidence="依据", confidence=0.8),),
        error=None,
    )


def test_repo_fixed_set_loads_and_verifies_hashes() -> None:
    fixed_set = _load_repo_set()

    assert fixed_set.dataset_id == "feline-muse-fixed-set-v1"
    assert fixed_set.license == "CC0-1.0"
    assert len(fixed_set.images) == 8
    assert len(fixed_set.dataset_sha256) == 64
    assert (DATASET.parent / "manual-review.csv").is_file()
    for image in fixed_set.images:
        assert image.path.is_file()
        assert len(image.sha256) == 64


def test_fixed_set_rejects_hash_mismatch(tmp_path: Path) -> None:
    manifest = _write_manifest(tmp_path, image={"sha256": "0" * 64})

    with pytest.raises(DatasetValidationError, match="hash mismatch"):
        load_fixed_set(manifest)


def test_fixed_set_rejects_duplicate_image_id(tmp_path: Path) -> None:
    manifest = _write_manifest(tmp_path)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["images"].append(dict(data["images"][0]))
    manifest.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(DatasetValidationError, match="duplicate image_id"):
        load_fixed_set(manifest)


def test_fixed_set_rejects_unknown_field(tmp_path: Path) -> None:
    manifest = _write_manifest(tmp_path, extra=True)

    with pytest.raises(DatasetValidationError, match="unknown field"):
        load_fixed_set(manifest)


def test_fixed_set_rejects_missing_image(tmp_path: Path) -> None:
    manifest = _write_manifest(tmp_path)
    (tmp_path / "one.png").unlink()

    with pytest.raises(DatasetValidationError, match="image not found"):
        load_fixed_set(manifest)


def _records_for_images(images, claims_per_image: int = 1):
    records = []
    for index, image in enumerate(images, start=1):
        claims = [
            {"text": f"t{index}-{claim}", "evidence": "可见依据", "confidence": 0.8}
            for claim in range(claims_per_image)
        ]
        records.append(
            observation_record(
                observation_id=f"{index:064x}",
                image_sha256=image.sha256,
                method_id="a" * 64,
                claims=claims,
            )
        )
    return records


def test_metrics_use_claims_and_count_failures() -> None:
    fixed_set = _load_repo_set()
    images = fixed_set.images[:2]
    subset = FixedSet(
        manifest_path=fixed_set.manifest_path,
        schema_version=fixed_set.schema_version,
        dataset_id=fixed_set.dataset_id,
        version=fixed_set.version,
        license=fixed_set.license,
        images=tuple(images),
        manifest=fixed_set.manifest,
    )
    records = _records_for_images(images[:1], claims_per_image=3)
    records.append(
        observation_record(
            observation_id="2" * 64,
            image_sha256=images[1].sha256,
            method_id="a" * 64,
            api_response_sha256=None,
            claims=[],
            status="failure",
            error="timeout",
        )
    )

    bundle = compute_metrics(records, subset, None)

    assert bundle["total_runs"] == 2
    assert bundle["success_count"] == 1
    assert bundle["failure_count"] == 1
    assert bundle["total_claims"] == 3
    assert bundle["metrics"]["claims_per_image"]["value"] == 1.5
    assert bundle["metrics"]["evidence_traceability_rate"]["display"] == "100.0%"
    assert bundle["metrics"]["confidence_completeness_rate"]["display"] == "100.0%"
    assert bundle["metrics"]["manual_hit_rate"]["display"] == "N/A"


def test_metrics_use_na_when_denominator_is_zero() -> None:
    empty = FixedSet(
        manifest_path=Path("manifest.json"),
        schema_version="1",
        dataset_id="empty",
        version="1",
        license="CC0-1.0",
        images=(),
        manifest={},
    )

    bundle = compute_metrics([], empty, None)

    for metric in bundle["metrics"].values():
        assert metric["value"] is None
        assert metric["display"] == "N/A"


def test_manual_hit_rate_uses_reviewed_claims_only() -> None:
    fixed_set = _load_repo_set()
    records = _records_for_images(fixed_set.images[:1], claims_per_image=2)
    observation_id = records[0]["observation_id"]
    review = {
        (observation_id, 1): "hit",
        (observation_id, 2): "unreviewed",
    }

    bundle = compute_metrics(records, fixed_set, review)

    metric = bundle["metrics"]["manual_hit_rate"]
    assert metric["numerator"] == 1
    assert metric["denominator"] == 1
    assert metric["display"] == "100.0%"


def test_review_reference_must_exist() -> None:
    fixed_set = _load_repo_set()
    records = _records_for_images(fixed_set.images[:1])

    with pytest.raises(EvaluationError, match="unknown observation_id"):
        compute_metrics(records, fixed_set, {("0" * 64, 1): "hit"})


def test_load_review_csv(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    path.write_text(
        "observation_id,claim_index,verdict\n"
        + f"{'a' * 64},1,hit\n"
        + f"{'a' * 64},2,miss\n",
        encoding="utf-8",
    )

    review = load_review(path)

    assert review[("a" * 64, 1)] == "hit"
    assert review[("a" * 64, 2)] == "miss"


def test_load_review_rejects_bad_verdict(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    path.write_text(
        f"observation_id,claim_index,verdict\n{'a' * 64},1,maybe\n",
        encoding="utf-8",
    )

    with pytest.raises(EvaluationError, match="verdict"):
        load_review(path)


def test_run_evaluation_writes_run_and_review_template(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(analyze_module.DeepSeekClient, "analyze", _fake_success)
    library = MethodLibrary.from_directory(ROOT / "methods")
    method = library.enumerate()[0]
    runs = tmp_path / "runs"

    result = run_evaluation(
        dataset_path=DATASET,
        method_id=method.method_id,
        recipe_path=RECIPE,
        runs_dir=runs,
    )

    assert result.created is True
    assert result.path.is_file()
    assert result.record["total_runs"] == 8
    assert result.record["success_count"] == 8
    assert result.record["failure_count"] == 0
    assert result.record["metrics"]["claims_per_image"]["value"] == 1.0
    assert result.record["metrics"]["manual_hit_rate"]["display"] == "N/A"
    assert result.review_template.is_file()
    assert "unreviewed" in result.review_template.read_text(encoding="utf-8")
    assert EvaluationStore(runs).latest() == result.record


def test_run_evaluation_counts_failures(tmp_path: Path, monkeypatch) -> None:
    calls = {"count": 0}

    def fake(self, image_bytes, media_type, user_prompt):
        calls["count"] += 1
        if calls["count"] == 1:
            return InferenceOutcome(
                ok=False,
                raw_body=None,
                api_response_sha256=None,
                api_model=self.recipe.model,
                claims=(),
                error="timeout",
            )
        return _fake_success(self, image_bytes, media_type, user_prompt)

    monkeypatch.setattr(analyze_module.DeepSeekClient, "analyze", fake)
    method = MethodLibrary.from_directory(ROOT / "methods").enumerate()[0]

    result = run_evaluation(
        dataset_path=DATASET,
        method_id=method.method_id,
        recipe_path=RECIPE,
        runs_dir=tmp_path / "runs",
    )

    assert result.record["success_count"] == 7
    assert result.record["failure_count"] == 1
    assert len(result.record["failures"]) == 1
    assert result.record["failures"][0]["image_id"] == "scene-01"
    assert result.record["metrics"]["claims_per_image"]["value"] == 7 / 8
    assert result.record["metrics"]["manual_hit_rate"]["display"] == "N/A"


def test_evaluation_store_is_idempotent_and_rejects_conflicts(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(analyze_module.DeepSeekClient, "analyze", _fake_success)
    method = MethodLibrary.from_directory(ROOT / "methods").enumerate()[0]
    runs = tmp_path / "runs"
    result = run_evaluation(
        dataset_path=DATASET,
        method_id=method.method_id,
        recipe_path=RECIPE,
        runs_dir=runs,
    )
    store = EvaluationStore(runs)

    retry = store.append({**result.record, "generated_at": "2026-12-03T00:00:00Z"})
    assert retry.created is False
    assert retry.record["generated_at"] == result.record["generated_at"]

    with pytest.raises(EvaluationConflictError):
        store.append({**result.record, "recipe_name": "different"})


def test_report_recomputes_manual_hit_rate(tmp_path: Path, monkeypatch) -> None:
    import csv

    monkeypatch.setattr(analyze_module.DeepSeekClient, "analyze", _fake_success)
    method = MethodLibrary.from_directory(ROOT / "methods").enumerate()[0]
    runs = tmp_path / "runs"
    result = run_evaluation(
        dataset_path=DATASET,
        method_id=method.method_id,
        recipe_path=RECIPE,
        runs_dir=runs,
    )

    rows = list(csv.DictReader(result.review_template.open(encoding="utf-8")))
    review_path = tmp_path / "review.csv"
    with review_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["observation_id", "claim_index", "verdict"])
        for index, row in enumerate(rows):
            verdict = "hit" if index == 0 else "miss" if index == 1 else "unreviewed"
            writer.writerow([row["observation_id"], row["claim_index"], verdict])

    report = report_evaluation(
        run_id=result.record["run_id"],
        review_path=review_path,
        runs_dir=runs,
    )

    assert report.created is True
    assert report.record["run_id"] != result.record["run_id"]
    assert report.record["review_sha256"] is not None
    assert report.record["review_source"] == str(review_path)
    metric = report.record["metrics"]["manual_hit_rate"]
    assert metric["numerator"] == 1
    assert metric["denominator"] == 2
    assert metric["display"] == "50.0%"

    original = EvaluationStore(runs).read(result.record["run_id"])
    assert original["metrics"]["manual_hit_rate"]["display"] == "N/A"

    again = report_evaluation(
        run_id=result.record["run_id"],
        review_path=review_path,
        runs_dir=runs,
    )
    assert again.created is False
    assert again.record["run_id"] == report.record["run_id"]
