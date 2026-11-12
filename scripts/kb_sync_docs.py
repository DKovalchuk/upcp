#!/usr/bin/env python3
"""Freshness check for the self-hosted library notes (TASK-0200, DESIGN-0034 D3).

The notes in ``docs/kb/library-notes.md`` pin the versions our code declares.
``--check`` fails when a dependency moved without the note being refreshed.

Usage:
    python scripts/kb_sync_docs.py --check
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "docs" / "kb" / "library-notes.md"
REQUIREMENTS = ROOT / "backend" / "requirements.txt"
PACKAGE_JSON = ROOT / "frontend" / "package.json"

# The stack the notes must cover; anything else in the notes is checked only
# when its dependency also exists in a manifest.
REQUIRED = (
    "fastapi",
    "sqlalchemy",
    "alembic",
    "pydantic",
    "httpx",
    "react",
    "vite",
    "tailwindcss",
)

_ROW_RE = re.compile(r"^\|\s*([A-Za-z0-9._-]+)\s*\|\s*([^|]+?)\s*\|")


def _requirements() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-")):
            continue
        match = re.match(r"^([A-Za-z0-9._-]+)(.*)$", line)
        if match and match.group(2).strip():
            pins[match.group(1).lower().replace("_", "-")] = match.group(2).strip()
    return pins


def _package_json() -> dict[str, str]:
    data = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
    pins: dict[str, str] = {}
    for section in ("dependencies", "devDependencies"):
        for name, spec in (data.get(section) or {}).items():
            pins[name.lower()] = str(spec)
    return pins


def _notes() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in NOTES.read_text(encoding="utf-8").splitlines():
        match = _ROW_RE.match(line)
        if match and re.match(r"[\d^~<>=!]", match.group(2)):
            pins[match.group(1).lower()] = match.group(2).strip()
    return pins


def check() -> int:
    manifest = _requirements() | _package_json()
    notes = _notes()
    problems: list[str] = []

    for name in REQUIRED:
        if name not in notes:
            problems.append(f"missing note: {name}")
    for name, pinned in notes.items():
        declared = manifest.get(name)
        if declared is None:
            problems.append(f"unknown library in notes: {name}")
        elif declared != pinned:
            problems.append(
                f"stale note: {name} pinned {pinned!r} but manifest declares {declared!r}"
            )

    for problem in problems:
        print(problem)
    if problems:
        print(f"library notes: FAILED ({len(problems)} problem(s))")
        return 1
    print(f"library notes: OK ({len(notes)} pinned)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the notes against manifests")
    parser.parse_args()
    if not NOTES.is_file():
        print(f"missing: {NOTES.relative_to(ROOT)}")
        return 1
    return check()


if __name__ == "__main__":
    sys.exit(main())
