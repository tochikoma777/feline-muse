"""Tests for the local .env loader."""

from __future__ import annotations

import os
from pathlib import Path

from feline_muse.dotenv import load_dotenv


def test_loads_values_without_overriding_environment(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FELINE_TEST_EXISTING", "keep")
    monkeypatch.delenv("FELINE_TEST_NEW", raising=False)
    monkeypatch.delenv("FELINE_TEST_QUOTED", raising=False)
    path = tmp_path / ".env"
    path.write_text(
        "# comment\n"
        "\n"
        "FELINE_TEST_EXISTING=replace\n"
        "FELINE_TEST_NEW=value\n"
        "export FELINE_TEST_QUOTED='hello world'\n",
        encoding="utf-8",
    )

    loaded = load_dotenv(path)

    assert os.environ["FELINE_TEST_EXISTING"] == "keep"
    assert os.environ["FELINE_TEST_NEW"] == "value"
    assert os.environ["FELINE_TEST_QUOTED"] == "hello world"
    assert loaded["FELINE_TEST_NEW"] == "value"


def test_override_flag_replaces_environment(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FELINE_TEST_EXISTING", "keep")
    path = tmp_path / ".env"
    path.write_text("FELINE_TEST_EXISTING=replace\n", encoding="utf-8")

    load_dotenv(path, override=True)

    assert os.environ["FELINE_TEST_EXISTING"] == "replace"


def test_missing_file_is_a_noop(tmp_path: Path) -> None:
    assert load_dotenv(tmp_path / "missing.env") == {}


def test_invalid_lines_are_ignored(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("FELINE_TEST_GOOD", raising=False)
    path = tmp_path / ".env"
    path.write_text("BAD LINE\nFELINE_TEST_GOOD=1\n# comment\n", encoding="utf-8")

    loaded = load_dotenv(path)

    assert loaded == {"FELINE_TEST_GOOD": "1"}
