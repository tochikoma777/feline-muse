"""L3 append-only observation storage."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canonical import canonical_json
from ..errors import RecordConflictError, RecordError
from .model import validate_observation_record


@dataclass(frozen=True)
class StoredObservation:
    """A record and the path that holds it."""

    record: dict[str, Any]
    path: Path
    created: bool


def _without_created_at(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "created_at"}


def _read_record(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RecordError(f"cannot read existing observation: {path}: {exc}") from exc
    try:
        record = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RecordError(f"existing observation is not valid JSON: {path}: {exc}") from exc
    validate_observation_record(record)
    return record


class ObservationStore:
    """Write records under ``<root>/observations`` without ever rewriting them."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root) / "observations"

    def _path(self, observation_id: str) -> Path:
        return self.root / f"{observation_id}.json"

    def read(self, observation_id: str) -> dict[str, Any]:
        path = self._path(observation_id)
        if not path.exists():
            raise RecordError(f"observation not found: {observation_id}")
        return _read_record(path)

    def append(self, record: dict[str, Any]) -> StoredObservation:
        """Append a record, returning the existing one when the payload matches."""

        validate_observation_record(record)
        observation_id = record["observation_id"]
        path = self._path(observation_id)
        self.root.mkdir(parents=True, exist_ok=True)

        if path.exists():
            existing = _read_record(path)
            if canonical_json(_without_created_at(existing)) == canonical_json(
                _without_created_at(record)
            ):
                return StoredObservation(record=existing, path=path, created=False)
            raise RecordConflictError(
                f"observation {observation_id} already exists with a different payload: {path}"
            )

        fd, temporary_name = tempfile.mkstemp(
            dir=self.root,
            prefix=f".{observation_id}.",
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
                existing = _read_record(path)
                if canonical_json(_without_created_at(existing)) == canonical_json(
                    _without_created_at(record)
                ):
                    return StoredObservation(record=existing, path=path, created=False)
                raise RecordConflictError(
                    f"observation {observation_id} already exists with a different payload: {path}"
                ) from exc
            return StoredObservation(record=record, path=path, created=True)
        finally:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
