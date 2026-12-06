"""CLI integration tests with an injected inference outcome."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import feline_muse.analyze as analyze_module
from feline_muse.cli import main
from feline_muse.cost import BEIJING
from feline_muse.inference.client import InferenceOutcome
from feline_muse.inference.parse import Claim
from feline_muse.records import ObservationStore
from helpers import (
    PNG_1X1,
    method_record,
    observation_record,
    sha256,
    write_image,
    write_method,
    write_recipe,
)

ROOT = Path(__file__).resolve().parents[1]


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
    monkeypatch.chdir(tmp_path)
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


def test_env_file_sets_key_and_base_url(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, image, runs = _prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    (tmp_path / ".env").write_text(
        "DEEPSEEK_API_KEY=from-dotenv\n"
        "DEEPSEEK_BASE_URL=http://127.0.0.1:9999\n",
        encoding="utf-8",
    )
    captured: dict[str, str] = {}

    def fake_analyze(self, image_bytes, media_type, user_prompt):
        captured["base_url"] = self.recipe.base_url
        captured["config_hash"] = self.recipe.config_hash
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

    assert code == 0
    assert os.environ["DEEPSEEK_API_KEY"] == "from-dotenv"
    assert captured["base_url"] == "http://127.0.0.1:9999"
    assert len(captured["config_hash"]) == 64
    record_path = next((runs / "observations").glob("*.json"))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["config_hash"] == captured["config_hash"]


def test_evaluate_success_prints_metrics(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, _image, runs = _prepare(tmp_path)

    def fake_analyze(self, image_bytes, media_type, user_prompt):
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
            "evaluate",
            "--dataset",
            str(ROOT / "datasets" / "fixed-set-v1" / "manifest.json"),
            "--method",
            method["method_id"],
            "--recipe",
            str(recipe),
            "--methods-dir",
            str(methods),
            "--runs-dir",
            str(runs),
        ],
        env_file=None,
    )
    captured = capsys.readouterr()

    assert code == 0
    assert "run_id: " in captured.out
    assert "run_created: true" in captured.out
    assert "total: 8 success: 8 failure: 0" in captured.out
    assert "claims_per_image: 1.00 (8/8)" in captured.out
    assert "manual_hit_rate: N/A (0/0)" in captured.out
    assert list((runs / "evaluations").glob("*.json"))
    assert list((runs / "evaluations").glob("*-review.csv"))


def test_analyze_records_usage_and_estimated_cost(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, image, runs = _prepare(tmp_path)

    def fake_analyze(self, image_bytes, media_type, user_prompt):
        body = b'{"ok":true}'
        return InferenceOutcome(
            ok=True,
            raw_body=body,
            api_response_sha256=sha256(body),
            api_model="deepseek-test",
            claims=(Claim(text="线索", evidence="依据", confidence=0.7),),
            error=None,
            usage={"prompt_tokens": 568, "completion_tokens": 289},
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
    stored = json.loads(next((runs / "observations").glob("*.json")).read_text(encoding="utf-8"))

    assert code == 0
    assert stored["usage"] == {"prompt_tokens": 568, "completion_tokens": 289}
    assert stored["estimated_cost_cny"] > 0
    assert "warning" not in captured.out


def test_analyze_prints_budget_warning_without_blocking(tmp_path: Path, capsys, monkeypatch) -> None:
    method, methods, recipe, image, runs = _prepare(tmp_path)

    def fake_analyze(self, image_bytes, media_type, user_prompt):
        body = b'{"ok":true}'
        return InferenceOutcome(
            ok=True,
            raw_body=body,
            api_response_sha256=sha256(body),
            api_model="deepseek-test",
            claims=(Claim(text="线索", evidence="依据", confidence=0.7),),
            error=None,
            usage={
                "prompt_tokens": 200_000,
                "completion_tokens": 50_000,
                "prompt_cache_miss_tokens": 200_000,
            },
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
    output = capsys.readouterr().out

    assert code == 0
    assert "warning: single-call" in output
    assert "estimate, not a bill" in output
    assert "status: success" in output


def test_cost_command_is_read_only(tmp_path: Path, capsys) -> None:
    runs = tmp_path / "runs"
    store = ObservationStore(runs)
    now = datetime.now(BEIJING)
    store.append(
        observation_record(
            observation_id="a" * 64,
            created_at=now.isoformat(),
            estimated_cost_cny=0.2,
        )
    )
    store.append(
        observation_record(
            observation_id="b" * 64,
            created_at=now.replace(day=1).isoformat(),
            estimated_cost_cny=0.3,
        )
    )
    before = {
        path.name: path.read_bytes() for path in (runs / "observations").glob("*.json")
    }

    code = main(["cost", "--runs-dir", str(runs)], env_file=None)
    output = capsys.readouterr().out
    after = {
        path.name: path.read_bytes() for path in (runs / "observations").glob("*.json")
    }

    assert code == 0
    assert "today: calls=1 estimated_cny=0.2000" in output
    assert "month: calls=2 estimated_cny=0.5000" in output
    assert "all: calls=2 estimated_cny=0.5000" in output
    assert "not a bill" in output
    assert before == after

