"""CLI integration tests with an injected inference outcome."""

from __future__ import annotations

from pathlib import Path

import feline_muse.analyze as analyze_module
from feline_muse.cli import main
from feline_muse.inference.client import InferenceOutcome
from feline_muse.inference.parse import Claim
from helpers import (
    PNG_1X1,
    method_record,
    sha256,
    write_image,
    write_method,
    write_recipe,
)


def _prepare(tmp_path: Path):
    methods = tmp_path / "methods"
    methods.mkdir()
    method = method_record()
    write_method(methods, "method.json", method)
    recipe = write_recipe(tmp_path / "recipe.json")
    image = write_image(tmp_path, "image.png", PNG_1X1)
    runs = tmp_path / "runs"
    return method, methods, recipe, image, runs


def test_list_methods(tmp_path: Path, capsys) -> None:
    methods = tmp_path / "methods"
    methods.mkdir()
    write_method(methods, "method.json", method_record())

    code = main(["list-methods", "--methods-dir", str(methods)])
    output = capsys.readouterr().out

    assert code == 0
    assert "method_id\tname\tsource_type" in output
    assert "测试方法" in output


def test_analyze_success_prints_record_and_claims(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, image, runs = _prepare(tmp_path)

    def fake_analyze(self, image_bytes, media_type, user_prompt):
        assert image_bytes == PNG_1X1
        assert media_type == "image/png"
        assert "测试方法" in user_prompt
        body = b'{"ok":true}'
        return InferenceOutcome(
            ok=True,
            raw_body=body,
            api_response_sha256=sha256(body),
            api_model="deepseek-test",
            claims=(Claim(text="线索", evidence="依据", confidence=0.7),),
            error=None,
        )

    monkeypatch.setattr(analyze_module.DeepSeekClient, "analyze", fake_analyze)

    code = main(
        [
            "analyze",
            "--image",
            str(image),
            "--method",
            method["method_id"],
            "--recipe",
            str(recipe),
            "--methods-dir",
            str(methods),
            "--runs-dir",
            str(runs),
        ]
    )
    captured = capsys.readouterr()

    assert code == 0
    assert "status: success" in captured.out
    assert "observation_id: " in captured.out
    assert "record_created: true" in captured.out
    assert "claim 1: 线索" in captured.out
    assert "  evidence: 依据" in captured.out
    assert "  confidence: 0.7" in captured.out
    assert list((runs / "observations").glob("*.json"))


def test_analyze_failure_writes_failure_record(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, image, runs = _prepare(tmp_path)

    def fake_analyze(self, image_bytes, media_type, user_prompt):
        return InferenceOutcome(
            ok=False,
            raw_body=None,
            api_response_sha256=None,
            api_model="deepseek-test",
            claims=(),
            error="upstream failed",
        )

    monkeypatch.setattr(analyze_module.DeepSeekClient, "analyze", fake_analyze)

    code = main(
        [
            "analyze",
            "--image",
            str(image),
            "--method",
            method["method_id"],
            "--recipe",
            str(recipe),
            "--methods-dir",
            str(methods),
            "--runs-dir",
            str(runs),
        ]
    )
    captured = capsys.readouterr()

    assert code == 1
    assert "status: failure" in captured.out
    assert "upstream failed" in captured.err
    records = list((runs / "observations").glob("*.json"))
    assert len(records) == 1
    assert '"status": "failure"' in records[0].read_text(encoding="utf-8")


def test_missing_api_key_stops_before_writing_record(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, image, runs = _prepare(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    code = main(
        [
            "analyze",
            "--image",
            str(image),
            "--method",
            method["method_id"],
            "--recipe",
            str(recipe),
            "--methods-dir",
            str(methods),
            "--runs-dir",
            str(runs),
        ]
    )
    captured = capsys.readouterr()

    assert code == 2
    assert "DEEPSEEK_API_KEY is not set" in captured.err
    assert not runs.exists()


def test_missing_image_is_a_usage_error(tmp_path: Path, capsys) -> None:
    method, methods, recipe, _image, runs = _prepare(tmp_path)

    code = main(
        [
            "analyze",
            "--image",
            str(tmp_path / "missing.png"),
            "--method",
            method["method_id"],
            "--recipe",
            str(recipe),
            "--methods-dir",
            str(methods),
            "--runs-dir",
            str(runs),
        ]
    )

    assert code == 2
    assert "image not found" in capsys.readouterr().err


def test_unknown_method_is_a_usage_error(tmp_path: Path, capsys) -> None:
    _method, methods, recipe, image, runs = _prepare(tmp_path)

    code = main(
        [
            "analyze",
            "--image",
            str(image),
            "--method",
            "0" * 64,
            "--recipe",
            str(recipe),
            "--methods-dir",
            str(methods),
            "--runs-dir",
            str(runs),
        ]
    )

    assert code == 2
    assert "method not found" in capsys.readouterr().err
