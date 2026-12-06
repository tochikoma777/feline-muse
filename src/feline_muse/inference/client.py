"""DeepSeek chat-completions client with failure-preserving outcomes."""

from __future__ import annotations

import base64
import json
import os
import socket
from dataclasses import dataclass
from typing import Any
from urllib import request
from urllib.error import HTTPError, URLError

from ..canonical import sha256_bytes
from ..cost import parse_usage
from ..errors import ClaimParseError, InferenceConfigError
from .parse import Claim, parse_claims
from .recipe import Recipe

API_KEY_ENV = "DEEPSEEK_API_KEY"


@dataclass(frozen=True)
class InferenceOutcome:
    """A success or failure that can be written to an observation record."""

    ok: bool
    raw_body: bytes | None
    api_response_sha256: str | None
    api_model: str | None
    claims: tuple[Claim, ...]
    error: str | None
    usage: dict[str, Any] | None = None


def _snippet(raw: bytes | None) -> str:
    if not raw:
        return "<empty response>"
    text = raw.decode("utf-8", errors="replace")
    return " ".join(text.split())[:300]


class DeepSeekClient:
    """Call the OpenAI-compatible DeepSeek endpoint."""

    def __init__(self, recipe: Recipe) -> None:
        self.recipe = recipe

    def _endpoint(self) -> str:
        base = self.recipe.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _payload(self, image_bytes: bytes, media_type: str, user_prompt: str) -> dict[str, Any]:
        encoded = base64.b64encode(image_bytes).decode("ascii")
        parameters = self.recipe.parameters
        return {
            "model": self.recipe.model,
            "messages": [
                {"role": "system", "content": self.recipe.system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{encoded}",
                                "detail": self.recipe.image_detail,
                            },
                        },
                    ],
                },
            ],
            "temperature": parameters["temperature"],
            "max_tokens": parameters["max_tokens"],
            "stream": False,
        }

    def _failure(self, raw: bytes | None, error: str) -> InferenceOutcome:
        return InferenceOutcome(
            ok=False,
            raw_body=raw,
            api_response_sha256=sha256_bytes(raw) if raw is not None else None,
            api_model=self.recipe.model,
            claims=(),
            error=error,
        )

    def _parse_success(self, raw: bytes) -> InferenceOutcome:
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return self._failure(raw, f"invalid API JSON: {exc}")

        if not isinstance(data, dict):
            return self._failure(raw, "API response is not a JSON object")

        api_model = data.get("model")
        if not isinstance(api_model, str) or not api_model:
            api_model = self.recipe.model

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return self._failure(raw, "API response is missing choices[0].message.content")

        if not isinstance(content, str):
            return self._failure(raw, "API response content is not a string")

        try:
            claims = parse_claims(content)
        except ClaimParseError as exc:
            return self._failure(raw, f"invalid claims payload: {exc}")

        return InferenceOutcome(
            ok=True,
            raw_body=raw,
            api_response_sha256=sha256_bytes(raw),
            api_model=api_model,
            claims=claims,
            error=None,
            usage=parse_usage(data),
        )

    def analyze(self, image_bytes: bytes, media_type: str, user_prompt: str) -> InferenceOutcome:
        """Call the API once and preserve the outcome, including failures."""

        api_key = os.environ.get(API_KEY_ENV)
        if not api_key:
            raise InferenceConfigError(f"{API_KEY_ENV} is not set")

        body = json.dumps(
            self._payload(image_bytes, media_type, user_prompt),
            ensure_ascii=False,
        ).encode("utf-8")
        url = self._endpoint()
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        timeout = float(self.recipe.parameters["timeout_seconds"])

        try:
            req = request.Request(url, data=body, headers=headers, method="POST")
            with request.urlopen(req, timeout=timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            raw = exc.read()
            return self._failure(raw, f"HTTP {exc.code}: {_snippet(raw)}")
        except TimeoutError:
            return self._failure(None, f"request timed out after {timeout:g}s")
        except URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                return self._failure(None, f"request timed out after {timeout:g}s")
            return self._failure(None, f"connection error: {reason}")
        except OSError as exc:
            return self._failure(None, f"network error: {exc}")

        return self._parse_success(raw)
