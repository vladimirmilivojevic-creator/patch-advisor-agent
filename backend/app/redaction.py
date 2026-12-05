"""Redaction of sensitive data before anything reaches a model.

Placeholders are derived from a hash of the value, e.g. [EMAIL_3f2a91], so the same value always
gets the same placeholder: the model can still tell two owners apart, and a run gives the same
model input every time (which the recorded responses depend on).
"""

import hashlib
import re
from collections.abc import Callable
from typing import Any

_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"

# (kind, pattern, group that holds the sensitive value). Order matters: secrets before emails.
PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    (
        "PRIVATE_KEY",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
        0,
    ),
    # "password: x", "pwd=x", "token=x", "api_key: x": keep the key name, hide the value.
    # (?!\[) skips values that are already placeholders.
    (
        "SECRET",
        re.compile(r"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key)\b\s*[:=]\s*(?!\[)(\S*[^\s.,;)])"),
        1,
    ),
    ("SECRET", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), 0),  # AWS access key id
    ("SECRET", re.compile(r"(?i)\bbearer\s+([A-Za-z0-9._~+/-]{16,}=*)"), 1),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), 0),
    ("IP", re.compile(rf"\b{_OCTET}(?:\.{_OCTET}){{3}}\b"), 0),
]


def placeholder(kind: str, value: str) -> str:
    return f"[{kind}_{hashlib.sha256(value.encode()).hexdigest()[:6]}]"


class Redactor:
    """Replaces sensitive values in text and counts how many it replaced."""

    def __init__(self) -> None:
        self.count = 0

    def text(self, value: str) -> str:
        for kind, pattern, group in PATTERNS:
            value = pattern.sub(self._replacer(kind, group), value)
        return value

    def data(self, value: Any) -> Any:
        """Redact every string inside a JSON-like structure (dicts, lists, strings)."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.data(v) for v in value]
        if isinstance(value, dict):
            return {k: self.data(v) for k, v in value.items()}
        return value

    def _replacer(self, kind: str, group: int) -> Callable[[re.Match[str]], str]:
        def replace(match: re.Match[str]) -> str:
            self.count += 1
            secret = match.group(group)
            start, end = match.span(group)
            whole_start = match.start()
            text = match.group(0)
            return text[: start - whole_start] + placeholder(kind, secret) + text[end - whole_start :]

        return replace


def find_sensitive(text: str) -> list[str]:
    """Kinds of sensitive data still present in the text. Used by the guard in front of the model."""
    return sorted({kind for kind, pattern, _ in PATTERNS if pattern.search(text)})
