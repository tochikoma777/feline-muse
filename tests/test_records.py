"""L3 append-only observation store tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from feline_muse.errors import RecordConflictError, RecordError, RecordValidationError
from feline_muse.records import ObservationStore
from helpers import observation_record


def test_append_creates_record_under_observations(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = observation_record()

    stored = store.append(record)

    expected = tmp_path / "observations" / f"{record['observation_id']}.json"
    assert stored.created is True
    assert stored.path == expected
    assert expected.is_file()
    assert store.read(record["observation_id"]) == record


def test_append_same_payload_is_idempotent(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = observation_record()

    first = store.append(record)
    second = store.append(record)

    assert first.created is True
    assert second.created is False
    assert second.path == first.path
    assert second.record == record


def test_retry_preserves_original_created_at(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = observation_record()
    store.append(record)
    retry = {**record, "created_at": "2026-12-03T00:00:00Z"}

    stored = store.append(retry)

    assert stored.created is False
    assert stored.record["created_at"] == "2026-12-02T00:00:00Z"


def test_conflicting_payload_is_rejected_without_overwrite(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = observation_record()
    first = store.append(record)
    original_text = first.path.read_text(encoding="utf-8")
    conflicting = {**record, "claims": [{"text": "不同线索", "evidence": "依据", "confidence": 0.5}]}

    with pytest.raises(RecordConflictError):
        store.append(conflicting)

    assert first.path.read_text(encoding="utf-8") == original_text


def test_failure_record_is_supported(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = observation_record(
        api_response_sha256=None,
        claims=[],
        status="failure",
        error="request timed out after 60s",
    )

    stored = store.append(record)

    assert stored.created is True
    assert store.read(record["observation_id"])["error"] == "request timed out after 60s"


def test_failure_with_claims_is_rejected() -> None:
    record = observation_record(
        api_response_sha256=None,
        status="failure",
        error="timeout",
    )

    with pytest.raises(RecordValidationError, match="empty claims"):
        ObservationStore("unused").append(record)


def test_success_without_claims_is_rejected() -> None:
    record = observation_record(claims=[])

    with pytest.raises(RecordValidationError, match="at least one claim"):
        ObservationStore("unused").append(record)


def test_success_without_response_hash_is_rejected() -> None:
    record = observation_record(api_response_sha256=None)

    with pytest.raises(RecordValidationError, match="response hash"):
        ObservationStore("unused").append(record)


def test_invalid_created_at_is_rejected() -> None:
    record = observation_record(created_at="not-a-timestamp")

    with pytest.raises(RecordValidationError, match="ISO 8601"):
        ObservationStore("unused").append(record)


def test_unknown_field_is_rejected() -> None:
    record = observation_record()
    record["extra"] = True

    with pytest.raises(RecordValidationError, match="unknown field"):
        ObservationStore("unused").append(record)


def test_invalid_status_is_rejected() -> None:
    record = observation_record(status="partial")

    with pytest.raises(RecordValidationError, match="status"):
        ObservationStore("unused").append(record)


def test_corrupt_existing_record_is_not_overwritten(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = observation_record()
    path = tmp_path / "observations" / f"{record['observation_id']}.json"
    path.parent.mkdir(parents=True)
    path.write_text("{", encoding="utf-8")

    with pytest.raises(RecordError, match="not valid JSON"):
        store.append(record)

    assert path.read_text(encoding="utf-8") == "{"


def test_read_unknown_record_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(RecordError, match="not found"):
        ObservationStore(tmp_path).read("0" * 64)
