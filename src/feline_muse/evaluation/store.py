"""L4 append-only evaluation run storage."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canonical import canonical_json
from ..errors import EvaluationConflictError, EvaluationError
from .model import validate_evaluation_run


@dataclass(frozen=True)
class StoredEvaluation:
    """A run record and the path that holds it."""

    record: dict[str, Any]
    path: Path
    created: bool


def _without_generated_at(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "generated_at"}


def _read_run(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EvaluationError(f"cannot read evaluation run: {path}: {exc}") from exc
    try:
        record = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EvaluationError(f"evaluation run is not valid JSON: {path}: {exc}") from exc
    validate_evaluation_run(record)
    return record


class EvaluationStore:
    """Write evaluation runs under ``<root>/evaluations`` without rewriting them."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root) / "evaluations"

    def _path(self, run_id: str) -> Path:
        return self.root / f"{run_id}.json"

    def review_template_path(self, run_id: str) -> Path:
        return self.root / f"{run_id}-review.csv"

    def read(self, run_id: str) -> dict[str, Any]:
        path = self._path(run_id)
        if not path.exists():
            raise EvaluationError(f"evaluation run not found: {run_id}")
        return _read_run(path)

    def latest(self) -> dict[str, Any] | None:
        if not self.root.is_dir():
            return None
        runs = [_read_run(path) for path in sorted(self.root.glob("*.json")) if path.is_file()]
        if not runs:
            return None
        return max(runs, key=lambda record: (record["generated_at"], record["run_id"]))

    def append(self, record: dict[str, Any]) -> StoredEvaluation:
        """Append a run, returning the existing one when the payload matches."""

        validate_evaluation_run(record)
        run_id = record["run_id"]
        path = self._path(run_id)
        self.root.mkdir(parents=True, exist_ok=True)

        if path.exists():
            existing = _read_run(path)
            if canonical_json(_without_generated_at(existing)) == canonical_json(
                _without_generated_at(record)
            ):
                return StoredEvaluation(record=existing, path=path, created=False)
            raise EvaluationConflictError(
                f"evaluation run {run_id} already exists with a different payload: {path}"
            )

        fd, temporary_name = tempfile.mkstemp(
            dir=self.root,
            prefix=f".{run_id}.",
            suffix=".tmp",
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, sort_keys=True, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())

            try:
                os.link(temporary_path, path)
            except FileExistsError as exc:
                existing = _read_run(path)
                if canonical_json(_without_generated_at(existing)) == canonical_json(
                    _without_generated_at(record)
                ):
                    return StoredEvaluation(record=existing, path=path, created=False)
                raise EvaluationConflictError(
                    f"evaluation run {run_id} already exists with a different payload: {path}"
                ) from exc
            return StoredEvaluation(record=record, path=path, created=True)
        finally:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
