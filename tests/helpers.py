"""Shared fixtures for the test suite."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
JPEG_MINIMAL = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_image(directory: Path, name: str, data: bytes) -> Path:
    path = directory / name
    path.write_bytes(data)
    return path


def method_payload(name: str = "测试方法") -> dict[str, Any]:
    return {
        "schema_version": "1",
        "name": name,
        "source_type": "book",
        "source_ref": "Test Source (2026)",
        "applicable_clues": ["场景", "物品"],
        "steps": ["观察", "推断", "标注置信度"],
        "output_template": "观察 → 线索 → 置信度",
        "confidence_scale": "0.0-1.0",
    }


def method_record(name: str = "测试方法") -> dict[str, Any]:
    from feline_muse.methods.model import compute_method_id

    payload = method_payload(name)
    return {"method_id": compute_method_id(payload), **payload}


def write_method(directory: Path, filename: str, record: dict[str, Any]) -> Path:
    path = directory / filename
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def recipe_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": "1",
        "name": "test-recipe",
        "provider": "deepseek",
        "model": "deepseek-test",
        "base_url": "https://example.invalid",
        "system_prompt": "system prompt",
        "user_prompt_template": "method:\n{method_block}",
        "parameters": {
            "temperature": 0.0,
            "max_tokens": 128,
            "timeout_seconds": 1,
        },
        "image": {"detail": "high"},
    }
    data.update(overrides)
    return data


def write_recipe(path: Path, data: dict[str, Any] | None = None) -> Path:
    path.write_text(
        json.dumps(recipe_data() if data is None else data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def observation_record(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "observation_id": "a" * 64,
        "image_sha256": "b" * 64,
        "method_id": "c" * 64,
        "api_model": "deepseek-test",
        "api_response_sha256": "d" * 64,
        "config_hash": "e" * 64,
        "claims": [
            {
                "text": "桌面上有两只杯子",
                "evidence": "画面左下角可见两个圆柱形物体",
                "confidence": 0.8,
            }
        ],
        "created_at": "2026-12-02T00:00:00Z",
        "status": "success",
        "error": None,
    }
    record.update(overrides)
    return record


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False
