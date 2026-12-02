"""L1 method contract and library tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from feline_muse.errors import (
    MethodConflictError,
    MethodError,
    MethodNotFoundError,
    MethodValidationError,
)
from feline_muse.methods import MethodLibrary, parse_method_entry
from feline_muse.methods.model import compute_method_id, load_method_file
from helpers import method_payload, method_record, write_method


def test_parse_valid_entry() -> None:
    record = method_record()
    entry = parse_method_entry(record)

    assert entry.method_id == record["method_id"]
    assert entry.name == "测试方法"
    assert entry.applicable_clues == ("场景", "物品")
    assert compute_method_id(entry.payload()) == entry.method_id


def test_declared_id_mismatch_is_rejected() -> None:
    record = method_record()
    record["method_id"] = "0" * 64

    with pytest.raises(MethodValidationError, match="method_id mismatch"):
        parse_method_entry(record)


def test_missing_field_is_rejected() -> None:
    record = method_record()
    del record["steps"]

    with pytest.raises(MethodValidationError, match="missing required field"):
        parse_method_entry(record)


def test_unknown_field_is_rejected() -> None:
    record = method_record()
    record["extra"] = True

    with pytest.raises(MethodValidationError, match="unknown field"):
        parse_method_entry(record)


def test_invalid_source_type_is_rejected() -> None:
    record = method_record()
    record["source_type"] = "blog"

    with pytest.raises(MethodValidationError, match="source_type"):
        parse_method_entry(record)


def test_empty_steps_are_rejected() -> None:
    record = method_record()
    record["steps"] = []

    with pytest.raises(MethodValidationError, match="steps"):
        parse_method_entry(record)


def test_changing_a_field_changes_the_id() -> None:
    first = parse_method_entry(method_record("方法甲"))
    second = parse_method_entry(method_record("方法乙"))

    assert first.method_id != second.method_id


def test_load_method_file(tmp_path: Path) -> None:
    path = write_method(tmp_path, "method.json", method_record())
    entry = load_method_file(path)

    assert entry.name == "测试方法"


def test_invalid_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(MethodValidationError, match="invalid JSON"):
        load_method_file(path)


def test_duplicate_identical_entry_is_idempotent() -> None:
    library = MethodLibrary()
    entry = parse_method_entry(method_record())

    assert library.register(entry) is entry
    assert library.register(entry) is entry
    assert len(library) == 1


def test_duplicate_id_with_different_payload_conflicts() -> None:
    library = MethodLibrary()
    entry = parse_method_entry(method_record())
    library.register(entry)

    with pytest.raises(MethodConflictError):
        library.register(replace(entry, name="另一个名字"))


def test_select_unknown_method_is_rejected() -> None:
    with pytest.raises(MethodNotFoundError):
        MethodLibrary().select("0" * 64)


def test_from_directory_loads_all_json_files(tmp_path: Path) -> None:
    write_method(tmp_path, "a.json", method_record("方法甲"))
    write_method(tmp_path, "b.json", method_record("方法乙"))

    library = MethodLibrary.from_directory(tmp_path)

    assert len(library) == 2
    assert {entry.name for entry in library.enumerate()} == {"方法甲", "方法乙"}


def test_from_directory_rejects_empty_directory(tmp_path: Path) -> None:
    with pytest.raises(MethodError, match="no method JSON files"):
        MethodLibrary.from_directory(tmp_path)


def test_from_directory_reports_bad_file(tmp_path: Path) -> None:
    write_method(tmp_path, "good.json", method_record())
    (tmp_path / "bad.json").write_text('{"bad": true}', encoding="utf-8")

    with pytest.raises(MethodValidationError, match="bad.json"):
        MethodLibrary.from_directory(tmp_path)
