"""L5 ViewInference derivation and validation tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from feline_muse.errors import ViewError, ViewNotFoundError
from feline_muse.records import ObservationStore
from feline_muse.web import (
    build_view_from_records,
    build_view_from_store,
    validate_view,
)
from helpers import observation_record


def _success(observation_id: str, *, claims: int = 2, method_id: str = "a" * 64):
    return observation_record(
        observation_id=observation_id,
        method_id=method_id,
        image_sha256="b" * 64,
        claims=[
            {"text": f"线索 {index}", "evidence": f"依据 {index}", "confidence": 0.7}
            for index in range(1, claims + 1)
        ],
    )


def test_view_id_is_stable_across_order_and_timestamp() -> None:
    first = _success("1" * 64)
    second = _success("2" * 64)

    forward = build_view_from_records(
        [first, second], generated_at="2026-12-02T00:00:00Z"
    )
    reverse = build_view_from_records(
        [second, first], generated_at="2026-12-03T00:00:00Z"
    )

    assert forward["view_id"] == reverse["view_id"]
    assert forward["observation_ids"] == ["1" * 64, "2" * 64]
    assert [claim["observation_id"] for claim in forward["claims"]] == [
        "1" * 64,
        "1" * 64,
        "2" * 64,
        "2" * 64,
    ]
    assert forward["method_coverage"][0]["claim_count"] == 4
    validate_view(forward)


def test_duplicate_observation_with_same_payload_is_ignored() -> None:
    record = _success("1" * 64)

    view = build_view_from_records([record, record])

    assert view["observation_ids"] == ["1" * 64]
    assert len(view["claims"]) == 2
    assert view["method_coverage"][0]["observation_count"] == 1


def test_duplicate_observation_with_different_payload_is_rejected() -> None:
    record = _success("1" * 64)
    changed = {**record, "claims": [{"text": "不同", "evidence": "依据", "confidence": 0.5}]}

    with pytest.raises(ViewError, match="different payloads"):
        build_view_from_records([record, changed])


def test_build_view_from_store_does_not_write_back(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)
    record = _success("1" * 64)
    store.append(record)
    before = {
        path.relative_to(tmp_path): path.read_bytes()
        for path in (tmp_path / "observations").glob("*.json")
    }

    view = build_view_from_store(store, ["1" * 64])

    after = {
        path.relative_to(tmp_path): path.read_bytes()
        for path in (tmp_path / "observations").glob("*.json")
    }
    assert before == after
    assert view["claims"][0]["text"] == "线索 1"
    validate_view(view)


def test_missing_observation_is_rejected(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)

    with pytest.raises(ViewNotFoundError):
        build_view_from_store(store, ["0" * 64])


def test_invalid_observation_id_is_rejected(tmp_path: Path) -> None:
    store = ObservationStore(tmp_path)

    with pytest.raises(ViewError, match="invalid observation_id"):
        build_view_from_store(store, ["not-a-hash"])


def test_validate_view_rejects_tampered_view_id() -> None:
    view = build_view_from_records([_success("1" * 64)])
    view["view_id"] = "0" * 64

    with pytest.raises(ViewError, match="view_id"):
        validate_view(view)


def test_failure_only_view_has_zero_claims_and_coverage() -> None:
    failure = observation_record(
        observation_id="1" * 64,
        method_id="a" * 64,
        image_sha256="b" * 64,
        api_response_sha256=None,
        claims=[],
        status="failure",
        error="timeout",
    )

    view = build_view_from_records([failure])

    assert view["claims"] == []
    assert view["method_coverage"][0]["claim_count"] == 0
    assert view["method_coverage"][0]["failure_count"] == 1
    validate_view(view)


def test_empty_records_are_rejected() -> None:
    with pytest.raises(ViewError, match="at least one"):
        build_view_from_records([])


def test_summary_counts_dedupes_top_claims_and_lists_methods() -> None:
    first = observation_record(
        observation_id="1" * 64,
        method_id="a" * 64,
        image_sha256="b" * 64,
        claims=[
            {"text": "重复", "evidence": "e1", "confidence": 0.9},
            {"text": "重复", "evidence": "e2", "confidence": 0.85},
            {"text": "唯一", "evidence": "e3", "confidence": 0.7},
        ],
    )
    second = observation_record(
        observation_id="2" * 64,
        method_id="c" * 64,
        image_sha256="b" * 64,
        claims=[{"text": "另一条", "evidence": "e4", "confidence": 0.95}],
    )

    view = build_view_from_records([first, second])
    summary = view["summary"]

    assert summary["claim_count"] == 4
    assert summary["method_count"] == 2
    assert summary["confidence_min"] == 0.7
    assert summary["confidence_max"] == 0.95
    assert summary["high_confidence_count"] == 3
    assert [item["text"] for item in summary["top_claims"]] == [
        "另一条",
        "重复",
        "唯一",
    ]
    assert summary["methods"] == [
        {"method_id": "a" * 64, "claim_count": 3},
        {"method_id": "c" * 64, "claim_count": 1},
    ]
    validate_view(view)


def test_summary_does_not_change_view_id() -> None:
    first = _success("1" * 64, claims=1)
    changed = observation_record(
        observation_id="1" * 64,
        method_id="a" * 64,
        image_sha256="b" * 64,
        claims=[{"text": "不同", "evidence": "依据", "confidence": 0.99}],
    )

    assert build_view_from_records([first])["view_id"] == build_view_from_records(
        [changed]
    )["view_id"]


def test_failure_view_has_empty_summary() -> None:
    failure = observation_record(
        observation_id="1" * 64,
        method_id="a" * 64,
        image_sha256="b" * 64,
        api_response_sha256=None,
        claims=[],
        status="failure",
        error="timeout",
    )

    view = build_view_from_records([failure])

    assert view["summary"]["claim_count"] == 0
    assert view["summary"]["confidence_min"] is None
    assert view["summary"]["confidence_max"] is None
    assert view["summary"]["top_claims"] == []
    assert view["summary"]["methods"] == []
    validate_view(view)


def test_validate_view_rejects_tampered_summary() -> None:
    view = build_view_from_records([_success("1" * 64)])
    view["summary"]["claim_count"] = 99

    with pytest.raises(ViewError, match="claim_count"):
        validate_view(view)
