"""Canonical JSON and content hashing shared by contracts."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(value: Any) -> str:
    """Serialize a JSON value exactly as the contracts specify."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_text(text: str) -> str:
    """Return the lowercase SHA-256 hex digest of UTF-8 text."""

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of raw bytes."""

    return hashlib.sha256(data).hexdigest()


def content_hash(value: Any) -> str:
    """Hash the canonical JSON form of a value."""

    return sha256_text(canonical_json(value))


def compute_observation_id(
    *,
    image_sha256: str,
    method_id: str,
    api_response_sha256: str | None,
    config_hash: str,
) -> str:
    """Compute the content address of an observation record."""

    return content_hash(
        {
            "image_sha256": image_sha256,
            "method_id": method_id,
            "api_response_sha256": api_response_sha256,
            "config_hash": config_hash,
        }
    )
