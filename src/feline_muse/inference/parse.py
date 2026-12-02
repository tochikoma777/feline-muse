"""Parse model output into the claims contract."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ..errors import ClaimParseError


@dataclass(frozen=True)
class Claim:
    """One evidence-linked inference."""

    text: str
    evidence: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "evidence": self.evidence,
            "confidence": self.confidence,
        }


def _extract_json(text: str) -> Any:
    stripped = text.strip()
    if not stripped:
        raise ClaimParseError("response content is empty")

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            fenced = "\n".join(lines[1:-1]).strip()
            try:
                return json.loads(fenced)
            except json.JSONDecodeError:
                pass

    for opener, closer in (("{", "}"), ("[", "]")):
        start = stripped.find(opener)
        end = stripped.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(stripped[start : end + 1])
            except json.JSONDecodeError:
                continue

    raise ClaimParseError("response does not contain a JSON object or array")


def parse_claims(content: str) -> tuple[Claim, ...]:
    """Validate a model response and return its claims in contract order."""

    if not isinstance(content, str):
        raise ClaimParseError("response content must be a string")

    data = _extract_json(content)
    if isinstance(data, dict):
        if "claims" not in data:
            raise ClaimParseError("JSON object does not contain 'claims'")
        raw_claims = data["claims"]
    elif isinstance(data, list):
        raw_claims = data
    else:
        raise ClaimParseError("JSON payload must be an object or an array")

    if not isinstance(raw_claims, list) or not raw_claims:
        raise ClaimParseError("'claims' must be a non-empty array")

    claims: list[Claim] = []
    for index, item in enumerate(raw_claims):
        if not isinstance(item, dict):
            raise ClaimParseError(f"claims[{index}] must be an object")

        text = item.get("text")
        evidence = item.get("evidence")
        confidence = item.get("confidence")
        if not isinstance(text, str) or not text.strip():
            raise ClaimParseError(f"claims[{index}].text must be a non-empty string")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ClaimParseError(f"claims[{index}].evidence must be a non-empty string")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ClaimParseError(f"claims[{index}].confidence must be a number")
        if not 0.0 <= float(confidence) <= 1.0:
            raise ClaimParseError(f"claims[{index}].confidence must be between 0 and 1")

        claims.append(
            Claim(
                text=text.strip(),
                evidence=evidence.strip(),
                confidence=float(confidence),
            )
        )
    return tuple(claims)
