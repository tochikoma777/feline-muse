"""Recipe loading and configuration hashing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canonical import content_hash
from ..errors import RecipeError

SUPPORTED_SCHEMA_VERSIONS = frozenset({"1"})
PARAMETER_FIELDS = frozenset({"temperature", "max_tokens", "timeout_seconds"})
IMAGE_DETAILS = frozenset({"auto", "low", "high"})
REQUIRED_FIELDS = frozenset(
    {
        "schema_version",
        "name",
        "provider",
        "model",
        "base_url",
        "system_prompt",
        "user_prompt_template",
        "parameters",
        "image",
    }
)


@dataclass(frozen=True)
class Recipe:
    """A validated provider configuration."""

    schema_version: str
    name: str
    provider: str
    model: str
    base_url: str
    system_prompt: str
    user_prompt_template: str
    parameters: dict[str, Any]
    image_detail: str
    config_hash: str
    payload: dict[str, Any]


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RecipeError(f"recipe field '{field}' must be a non-empty string")
    return value


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RecipeError(f"recipe parameter '{field}' must be a number")
    return float(value)


def _validate_parameters(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RecipeError("recipe field 'parameters' must be an object")
    missing = sorted(PARAMETER_FIELDS - set(value))
    if missing:
        raise RecipeError(f"recipe parameters missing: {', '.join(missing)}")
    unknown = sorted(set(value) - PARAMETER_FIELDS)
    if unknown:
        raise RecipeError(f"recipe parameters not supported: {', '.join(unknown)}")

    temperature = _number(value["temperature"], "temperature")
    if not 0.0 <= temperature <= 2.0:
        raise RecipeError("recipe parameter 'temperature' must be between 0 and 2")
    max_tokens = value["max_tokens"]
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens <= 0:
        raise RecipeError("recipe parameter 'max_tokens' must be a positive integer")
    timeout = _number(value["timeout_seconds"], "timeout_seconds")
    if timeout <= 0:
        raise RecipeError("recipe parameter 'timeout_seconds' must be greater than 0")
    return value


def _validate_image(value: Any) -> str:
    if not isinstance(value, dict):
        raise RecipeError("recipe field 'image' must be an object")
    unknown = sorted(set(value) - {"detail"})
    if unknown:
        raise RecipeError(f"recipe image fields not supported: {', '.join(unknown)}")
    detail = value.get("detail")
    if detail not in IMAGE_DETAILS:
        allowed = ", ".join(sorted(IMAGE_DETAILS))
        raise RecipeError(f"recipe image.detail must be one of: {allowed}")
    return str(detail)


def parse_recipe(data: Any, *, base_url: str | None = None) -> Recipe:
    """Validate a decoded recipe and compute its configuration hash.

    ``base_url`` is a local endpoint override (for example from
    ``DEEPSEEK_BASE_URL``); when present it becomes part of the effective
    configuration and therefore of ``config_hash``.
    """

    if not isinstance(data, dict):
        raise RecipeError("recipe must be a JSON object")
    missing = sorted(REQUIRED_FIELDS - set(data))
    if missing:
        raise RecipeError(f"recipe missing required field(s): {', '.join(missing)}")
    unknown = sorted(set(data) - REQUIRED_FIELDS)
    if unknown:
        raise RecipeError(f"recipe has unknown field(s): {', '.join(unknown)}")

    effective = data
    if base_url is not None:
        override = base_url.strip()
        if not override:
            raise RecipeError("DEEPSEEK_BASE_URL is empty")
        effective = {**data, "base_url": override}

    schema_version = _non_empty_string(effective["schema_version"], "schema_version")
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise RecipeError(f"unsupported recipe schema_version: {schema_version}")

    provider = _non_empty_string(effective["provider"], "provider")
    if provider != "deepseek":
        raise RecipeError(f"unsupported provider: {provider}")

    base_url_value = _non_empty_string(effective["base_url"], "base_url")
    if not base_url_value.startswith(("http://", "https://")):
        raise RecipeError("recipe base_url must start with http:// or https://")

    system_prompt = _non_empty_string(effective["system_prompt"], "system_prompt")
    user_prompt_template = _non_empty_string(
        effective["user_prompt_template"], "user_prompt_template"
    )
    if "{method_block}" not in user_prompt_template:
        raise RecipeError("recipe user_prompt_template must contain {method_block}")

    return Recipe(
        schema_version=schema_version,
        name=_non_empty_string(effective["name"], "name"),
        provider=provider,
        model=_non_empty_string(effective["model"], "model"),
        base_url=base_url_value,
        system_prompt=system_prompt,
        user_prompt_template=user_prompt_template,
        parameters=_validate_parameters(effective["parameters"]),
        image_detail=_validate_image(effective["image"]),
        config_hash=content_hash(effective),
        payload=effective,
    )


def load_recipe(path: str | Path, *, base_url: str | None = None) -> Recipe:
    """Load one UTF-8 JSON recipe."""

    recipe_path = Path(path)
    try:
        text = recipe_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RecipeError(f"cannot read recipe: {recipe_path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RecipeError(f"recipe is not valid UTF-8: {recipe_path}: {exc}") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RecipeError(
            f"invalid recipe JSON: {recipe_path}: line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    return parse_recipe(data, base_url=base_url)
