"""Smoke tests for the committed method corpus."""

from __future__ import annotations

from pathlib import Path

from feline_muse.methods import SOURCE_TYPES, MethodLibrary

ROOT = Path(__file__).resolve().parents[1]
METHODS_DIR = ROOT / "methods"


def test_corpus_size_is_within_stage_one_scope() -> None:
    library = MethodLibrary.from_directory(METHODS_DIR)

    assert 20 <= len(library) <= 30
    assert len(list(METHODS_DIR.glob("*.json"))) == len(library)


def test_every_method_is_complete_and_has_a_locatable_source() -> None:
    library = MethodLibrary.from_directory(METHODS_DIR)

    for entry in library.enumerate():
        assert entry.name.strip()
        assert entry.source_ref.strip()
        assert entry.source_type in SOURCE_TYPES
        assert len(entry.applicable_clues) >= 1
        assert len(entry.steps) >= 3
        assert entry.output_template.strip()
        assert entry.confidence_scale.strip()


def test_method_names_are_unique() -> None:
    library = MethodLibrary.from_directory(METHODS_DIR)
    names = [entry.name for entry in library.enumerate()]

    assert len(names) == len(set(names))
