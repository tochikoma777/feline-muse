"""Minimal .env loader (stdlib only).

The file is a local convenience: it injects values into ``os.environ`` so the
rest of the code keeps reading credentials from environment variables only.
Existing environment variables win unless ``override=True``.
"""

from __future__ import annotations

import os
from pathlib import Path

_KEY_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def _parse_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.startswith("export "):
        stripped = stripped[len("export ") :].lstrip()
    if "=" not in stripped:
        return None

    key, value = stripped.split("=", 1)
    key = key.strip()
    value = value.strip()
    if not key or not set(key) <= _KEY_CHARS:
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1]
    return key, value


def load_dotenv(path: str | Path = ".env", *, override: bool = False) -> dict[str, str]:
    """Load ``KEY=VALUE`` pairs from a file into ``os.environ``.

    Missing files are a no-op. Invalid lines are ignored. Quoted values are
    unquoted; inline comments are not supported.
    """

    env_path = Path(path)
    if not env_path.is_file():
        return {}

    loaded: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        parsed = _parse_line(line)
        if parsed is None:
            continue
        key, value = parsed
        loaded[key] = value
        if override or key not in os.environ:
            os.environ[key] = value
    return loaded
