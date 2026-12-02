"""L1 method library: registration, enumeration and selection."""

from __future__ import annotations

from pathlib import Path

from ..errors import MethodConflictError, MethodError, MethodNotFoundError, MethodValidationError
from .model import MethodEntry, canonical_method, load_method_file


class MethodLibrary:
    """An in-memory, content-addressed method registry."""

    def __init__(self) -> None:
        self._entries: dict[str, MethodEntry] = {}

    def register(self, entry: MethodEntry) -> MethodEntry:
        """Register one entry with idempotent / conflict semantics."""

        existing = self._entries.get(entry.method_id)
        if existing is None:
            self._entries[entry.method_id] = entry
            return entry
        if canonical_method(existing) == canonical_method(entry):
            return existing
        raise MethodConflictError(
            f"method_id {entry.method_id} already exists with a different payload"
        )

    def enumerate(self) -> list[MethodEntry]:
        """Return all registered entries in deterministic order."""

        return [self._entries[key] for key in sorted(self._entries)]

    def select(self, method_id: str) -> MethodEntry:
        """Return one entry or raise when it is not registered."""

        try:
            return self._entries[method_id]
        except KeyError as exc:
            raise MethodNotFoundError(f"method not found: {method_id}") from exc

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, method_id: object) -> bool:
        return method_id in self._entries

    @classmethod
    def from_directory(cls, directory: str | Path) -> "MethodLibrary":
        """Load every top-level ``*.json`` file from a method directory."""

        method_dir = Path(directory)
        if not method_dir.exists():
            raise MethodError(f"method directory not found: {method_dir}")
        if not method_dir.is_dir():
            raise MethodError(f"method path is not a directory: {method_dir}")

        files = sorted(path for path in method_dir.glob("*.json") if path.is_file())
        if not files:
            raise MethodError(f"no method JSON files found in: {method_dir}")

        library = cls()
        errors: list[str] = []
        for path in files:
            try:
                library.register(load_method_file(path))
            except MethodValidationError as exc:
                errors.append(str(exc))
            except MethodConflictError as exc:
                errors.append(f"{path}: {exc}")
        if errors:
            raise MethodValidationError("; ".join(errors))
        return library
