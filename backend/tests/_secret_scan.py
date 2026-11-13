"""Shared secret-like string scanner for repository contract tests.

TASK-0205 item 1 (design decision D1): one pattern list instead of two
ad-hoc copies, so a neutered regex cannot slip through a second test file.
Imported by every contract test that asserts a tracked file carries no
live-looking credential.
"""

from __future__ import annotations

import re

JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")

SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{8,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)[A-Za-z0-9_]*(?:token|password|passwd|secret|api[_-]?key|credential)\s*[:=]"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{12,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    JWT_PATTERN,
)


def hits(line: str) -> list[str]:
    """Return the pattern bodies that match this line."""
    return [pattern.pattern for pattern in SECRET_PATTERNS if pattern.search(line)]


def scan_text(text: str, *, origin: str = "") -> list[str]:
    """Return `origin:line: pattern` findings for the whole text."""
    problems: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for pattern in hits(line):
            problems.append(f"{origin or '<text>'}:{number}: {pattern}")
    return problems
