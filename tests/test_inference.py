"""L2 recipe, claims parsing and DeepSeek client tests."""

from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest
from feline_muse.errors import ClaimParseError, InferenceConfigError, RecipeError
from feline_muse.inference import client as client_module
from feline_muse.inference.client import DeepSeekClient
from feline_muse.inference.parse import parse_claims
from feline_muse.inference.recipe import load_recipe, parse_recipe
from helpers import FakeResponse, recipe_data, sha256, write_recipe

ROOT = Path(__file__).resolve().parents[1]


def test_recipe_hash_is_deterministic_and_sensitive_to_parameters() -> None:
    first = parse_recipe(recipe_data())
    second = parse_recipe(recipe_data())

    changed_data = recipe_data()
    changed_data["parameters"]["temperature"] = 0.5
    changed = parse_recipe(changed_data)

    assert first.config_hash == second.config_hash
    assert first.config_hash != changed.config_hash
    assert len(first.config_hash) == 64


def test_real_recipe_loads() -> None:
    recipe = load_recipe(ROOT / "recipes" / "deepseek-default.json")

    assert recipe.provider == "deepseek"
    assert recipe.model == "deepseek-chat"
    assert "{method_block}" in recipe.user_prompt_template


def test_base_url_override_is_part_of_config_hash() -> None:
    default = parse_recipe(recipe_data())
    overridden = parse_recipe(recipe_data(), base_url="http://127.0.0.1:9000")

    assert overridden.base_url == "http://127.0.0.1:9000"
    assert overridden.payload["base_url"] == "http://127.0.0.1:9000"
    assert overridden.config_hash != default.config_hash


def test_recipe_base_url_must_be_http() -> None:
    with pytest.raises(RecipeError, match="http"):
        parse_recipe(recipe_data(base_url="ftp://example.invalid"))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data.pop("model"),
        lambda data: data.update({"provider": "openai"}),
        lambda data: data.update({"user_prompt_template": "no placeholder"}),
        lambda data: data.update({"image": {"detail": "ultra"}}),
        lambda data: data["parameters"].update({"temperature": 3}),
        lambda data: data["parameters"].update({"max_tokens": 0}),
        lambda data: data["parameters"].update({"timeout_seconds": 0}),
        lambda data: data.update({"extra": True}),
    ],
)
def test_invalid_recipe_is_rejected(mutate) -> None:
    data = recipe_data()
    mutate(data)

    with pytest.raises(RecipeError):
        parse_recipe(data)


def test_write_and_load_recipe(tmp_path: Path) -> None:
    path = write_recipe(tmp_path / "recipe.json")
    recipe = load_recipe(path)

    assert recipe.name == "test-recipe"


def test_parse_claims_from_object() -> None:
    content = json.dumps(
        {"claims": [{"text": "线索", "evidence": "依据", "confidence": 0.6}]},
        ensure_ascii=False,
    )
    claims = parse_claims(content)

    assert len(claims) == 1
    assert claims[0].to_dict() == {"text": "线索", "evidence": "依据", "confidence": 0.6}


def test_parse_claims_from_fenced_object() -> None:
    content = '```json\n{"claims":[{"text":"t","evidence":"e","confidence":1}]}\n```'

    claims = parse_claims(content)

    assert claims[0].confidence == 1.0


def test_parse_claims_from_surrounding_text() -> None:
    content = '分析如下：\n{"claims":[{"text":"t","evidence":"e","confidence":0.2}]}\n以上。'

    claims = parse_claims(content)

    assert claims[0].text == "t"


def test_parse_claims_from_array() -> None:
    content = '[{"text":"t","evidence":"e","confidence":0.3}]'

    claims = parse_claims(content)

    assert len(claims) == 1


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json",
        '{"claims":[]}',
        '{"claims":[{"text":"t","evidence":"e","confidence":1.5}]}',
        '{"claims":[{"text":"t","evidence":"e","confidence":true}]}',
        '{"claims":[{"text":"t","confidence":0.5}]}',
        '{"claims":[{"text":"","evidence":"e","confidence":0.5}]}',
        '{"claims":[{"text":"t","evidence":"e"}]}',
    ],
)
def test_invalid_claims_are_rejected(content: str) -> None:
    with pytest.raises(ClaimParseError):
        parse_claims(content)


def _api_body(content: str) -> bytes:
    return json.dumps(
        {"model": "deepseek-vision-test", "choices": [{"message": {"content": content}}]},
        ensure_ascii=False,
    ).encode("utf-8")


def test_client_success_preserves_response_and_claims(monkeypatch, tmp_path: Path) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = _api_body(
        json.dumps(
            {"claims": [{"text": "线索", "evidence": "依据", "confidence": 0.7}]},
            ensure_ascii=False,
        )
    )
    captured: dict[str, object] = {}

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["body"] = req.data
        captured["timeout"] = timeout
        return FakeResponse(body)

    monkeypatch.setattr(client_module.request, "urlopen", fake_urlopen)

    outcome = DeepSeekClient(recipe).analyze(b"image-bytes", "image/png", "prompt")

    assert outcome.ok is True
    assert outcome.api_model == "deepseek-vision-test"
    assert outcome.api_response_sha256 == sha256(body)
    assert outcome.raw_body == body
    assert outcome.claims[0].confidence == 0.7
    assert captured["url"] == "https://example.invalid/chat/completions"
    assert captured["timeout"] == 1.0

    request_payload = json.loads(captured["body"])
    image_part = request_payload["messages"][1]["content"][1]
    assert image_part["image_url"]["url"].startswith("data:image/png;base64,")
    assert request_payload["model"] == "deepseek-test"


def test_client_success_preserves_usage(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = json.dumps(
        {
            "model": "deepseek-flash",
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"claims": [{"text": "t", "evidence": "e", "confidence": 0.7}]},
                            ensure_ascii=False,
                        )
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 568,
                "completion_tokens": 289,
                "prompt_cache_hit_tokens": 384,
            },
        }
    ).encode("utf-8")
    monkeypatch.setattr(
        client_module.request,
        "urlopen",
        lambda req, timeout=None: FakeResponse(body),
    )

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is True
    assert outcome.usage == {
        "prompt_tokens": 568,
        "completion_tokens": 289,
        "prompt_cache_hit_tokens": 384,
    }


def test_client_failure_does_not_fabricate_usage(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = json.dumps(
        {
            "model": "deepseek-flash",
            "choices": [{"message": {"content": '{"claims":[]}'}}],
            "usage": {"prompt_tokens": 568, "completion_tokens": 289},
        }
    ).encode("utf-8")
    monkeypatch.setattr(
        client_module.request,
        "urlopen",
        lambda req, timeout=None: FakeResponse(body),
    )

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert outcome.usage is None


def test_client_uses_v1_endpoint_when_configured(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data(base_url="https://api.deepseek.com/v1"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    captured: dict[str, str] = {}

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        return FakeResponse(_api_body('{"claims":[{"text":"t","evidence":"e","confidence":0.5}]}'))

    monkeypatch.setattr(client_module.request, "urlopen", fake_urlopen)

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is True
    assert captured["url"] == "https://api.deepseek.com/v1/chat/completions"


def test_client_http_error_hashes_response_body(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = b'{"error":"unauthorized"}'

    def fake_urlopen(req, timeout=None):
        raise HTTPError("https://example.invalid/chat/completions", 401, "Unauthorized", None, io.BytesIO(body))

    monkeypatch.setattr(client_module.request, "urlopen", fake_urlopen)

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert outcome.api_response_sha256 == sha256(body)
    assert outcome.raw_body == body
    assert outcome.claims == ()
    assert "HTTP 401" in outcome.error


def test_client_timeout_has_no_response_hash(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")

    def fake_urlopen(req, timeout=None):
        raise TimeoutError("timed out")

    monkeypatch.setattr(client_module.request, "urlopen", fake_urlopen)

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert outcome.api_response_sha256 is None
    assert "timed out" in outcome.error


def test_client_connection_error_has_no_response_hash(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")

    def fake_urlopen(req, timeout=None):
        raise URLError("connection refused")

    monkeypatch.setattr(client_module.request, "urlopen", fake_urlopen)

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert outcome.api_response_sha256 is None
    assert "connection error" in outcome.error


def test_client_invalid_json_is_a_failure(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = b"not json"
    monkeypatch.setattr(
        client_module.request,
        "urlopen",
        lambda req, timeout=None: FakeResponse(body),
    )

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert outcome.api_response_sha256 == sha256(body)
    assert "invalid API JSON" in outcome.error


def test_client_missing_content_is_a_failure(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = b'{"choices":[]}'
    monkeypatch.setattr(
        client_module.request,
        "urlopen",
        lambda req, timeout=None: FakeResponse(body),
    )

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert "missing choices" in outcome.error


def test_client_invalid_claims_payload_is_a_failure(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    body = _api_body("not json")
    monkeypatch.setattr(
        client_module.request,
        "urlopen",
        lambda req, timeout=None: FakeResponse(body),
    )

    outcome = DeepSeekClient(recipe).analyze(b"x", "image/png", "p")

    assert outcome.ok is False
    assert "invalid claims payload" in outcome.error


def test_client_requires_api_key(monkeypatch) -> None:
    recipe = parse_recipe(recipe_data())
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with pytest.raises(InferenceConfigError, match="DEEPSEEK_API_KEY"):
        DeepSeekClient(recipe).analyze(b"x", "image/png", "p")
