"""MethodEntry contract: validation, canonical identity and JSON loading."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canonical import canonical_json, content_hash
from ..errors import MethodValidationError

SOURCE_TYPES = frozenset({"literature", "book", "paper", "case"})
SUPPORTED_SCHEMA_VERSIONS = frozenset({"1"})

METHOD_ID_FIELDS = (
    "schema_version",
    "name",
    "source_type",
    "source_ref",
    "applicable_clues",
    "steps",
    "output_template",
    "confidence_scale",
)
REQUIRED_FIELDS = frozenset(METHOD_ID_FIELDS + ("method_id",))


@dataclass(frozen=True)
class MethodEntry:
    """A content-addressed detective method."""

    method_id: str
    schema_version: str
    name: str
    source_type: str
    source_ref: str
    applicable_clues: tuple[str, ...]
    steps: tuple[str, ...]
    output_template: str
    confidence_scale: str

    def payload(self) -> dict[str, Any]:
        """Return the fields covered by the content address."""

        return {
            "schema_version": self.schema_version,
            "name": self.name,
            "source_type": self.source_type,
            "source_ref": self.source_ref,
            "applicable_clues": list(self.applicable_clues),
            "steps": list(self.steps),
            "output_template": self.output_template,
            "confidence_scale": self.confidence_scale,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return the full on-disk representation."""

        return {"method_id": self.method_id, **self.payload()}


def compute_method_id(payload: dict[str, Any]) -> str:
    """Recompute the identifier from the contract fields only."""

    return content_hash({field: payload[field] for field in METHOD_ID_FIELDS})


def _non_empty_string(value: Any, field: str, source: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MethodValidationError(f"{source}: field '{field}' must be a non-empty string")
    return value.strip()


def _string_list(value: Any, field: str, source: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise MethodValidationError(f"{source}: field '{field}' must be a non-empty array")
    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise MethodValidationError(
                f"{source}: field '{field}[{index}]' must be a non-empty string"
            )
        items.append(item.strip())
    return tuple(items)


def parse_method_entry(data: Any, *, source: str = "<memory>") -> MethodEntry:
    """Validate a decoded method entry and verify its declared identifier."""

    if not isinstance(data, dict):
        raise MethodValidationError(f"{source}: method entry must be a JSON object")

    keys = set(data)
    missing = sorted(REQUIRED_FIELDS - keys)
    if missing:
        raise MethodValidationError(f"{source}: missing required field(s): {', '.join(missing)}")
    unknown = sorted(keys - REQUIRED_FIELDS)
    if unknown:
        raise MethodValidationError(f"{source}: unknown field(s): {', '.join(unknown)}")

    schema_version = _non_empty_string(data["schema_version"], "schema_version", source)
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise MethodValidationError(
            f"{source}: unsupported schema_version '{schema_version}'"
        )

    source_type = _non_empty_string(data["source_type"], "source_type", source)
    if source_type not in SOURCE_TYPES:
        allowed = ", ".join(sorted(SOURCE_TYPES))
        raise MethodValidationError(
            f"{source}: source_type '{source_type}' is not one of: {allowed}"
        )

    method_id = _non_empty_string(data["method_id"], "method_id", source)
    payload = {
        "schema_version": schema_version,
        "name": _non_empty_string(data["name"], "name", source),
        "source_type": source_type,
        "source_ref": _non_empty_string(data["source_ref"], "source_ref", source),
        "applicable_clues": _string_list(data["applicable_clues"], "applicable_clues", source),
        "steps": _string_list(data["steps"], "steps", source),
        "output_template": _non_empty_string(data["output_template"], "output_template", source),
        "confidence_scale": _non_empty_string(data["confidence_scale"], "confidence_scale", source),
    }
    computed = compute_method_id(payload)
    if method_id != computed:
        raise MethodValidationError(
            f"{source}: method_id mismatch (declared={method_id}, computed={computed})"
        )

    return MethodEntry(method_id=method_id, **payload)


def load_method_file(path: str | Path) -> MethodEntry:
    """Load one UTF-8 JSON method file and validate it."""

    method_path = Path(path)
    try:
        text = method_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MethodValidationError(f"{method_path}: cannot read method file: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise MethodValidationError(f"{method_path}: method file is not valid UTF-8: {exc}") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MethodValidationError(
            f"{method_path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    return parse_method_entry(data, source=str(method_path))


def canonical_method(entry: MethodEntry) -> str:
    """Canonical form used for idempotency comparisons."""

    return canonical_json(entry.to_dict())
