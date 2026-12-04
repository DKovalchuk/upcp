"""Coverage gaps of the race contour against the published contract (TASK-0345).

The contour can only find what it probes, and a new write endpoint silently
joins the API with nobody hunting it. This module answers one deterministic
question with no model in the loop: which mutating operations in
``docs/contracts/openapi.json`` have no hypothesis, and which hypotheses point
at operations that no longer exist.

It is a map, not a gate: every endpoint is different, and "no probe yet" is a
backlog fact rather than a failed check. ``--fail-on-gaps`` exists for the day
the owner wants it enforced.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

WRITE_METHODS = ("post", "put", "patch", "delete")
_TEMPLATE = re.compile(r"\{[^}/]+\}")


def normalize_path(path: str) -> str:
    """`/api/v1/tasks/{task_id}/claims` → `/api/v1/tasks/{}/claims`.

    Hypothesis endpoints and OpenAPI templates name their parameters
    differently; the shape is what a probe can cover.
    """
    return _TEMPLATE.sub("{}", (path or "").rstrip("/") or "/")


def area_of(path: str) -> str:
    """First segment after the version prefix: the bounded context, roughly."""
    parts = [part for part in normalize_path(path).split("/") if part]
    if len(parts) >= 3 and parts[0] == "api" and parts[1].startswith("v"):
        return parts[2]
    return parts[0] if parts else "unknown"


def write_endpoints(spec: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Every mutating operation in the contract, as `(METHOD, normalized path)`."""
    found: list[tuple[str, str]] = []
    paths = spec.get("paths")
    if not isinstance(paths, Mapping):
        return found
    for raw_path, item in paths.items():
        if not isinstance(item, Mapping):
            continue
        for method in WRITE_METHODS:
            if method in item:
                found.append((method.upper(), normalize_path(str(raw_path))))
    return sorted(set(found))


def _hypothesis_rows(documents: Iterable[tuple[str, Mapping[str, Any]]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for source, document in documents:
        hypotheses = document.get("hypotheses")
        if not isinstance(hypotheses, list):
            continue
        for item in hypotheses:
            if not isinstance(item, Mapping):
                continue
            method = str(item.get("method", "")).upper()
            endpoint = str(item.get("endpoint", ""))
            if not method or not endpoint:
                continue
            rows.append(
                {
                    "id": str(item.get("id", "")),
                    "class": str(item.get("class", "")),
                    "method": method,
                    "endpoint": normalize_path(endpoint),
                    "source": source,
                }
            )
    return rows


def load_hypotheses(directory: Path) -> list[dict[str, str]]:
    documents: list[tuple[str, Mapping[str, Any]]] = []
    for path in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if isinstance(data, Mapping):
            documents.append((path.name, data))
    return _hypothesis_rows(documents)


def gaps(spec: Mapping[str, Any], hypotheses: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    """Uncovered write operations and hypotheses whose endpoint vanished."""
    operations = write_endpoints(spec)
    covered = {(row["method"], row["endpoint"]) for row in hypotheses}
    uncovered = [op for op in operations if op not in covered]
    known = set(operations)
    stale = [row for row in hypotheses if (row["method"], row["endpoint"]) not in known]

    by_area: dict[str, int] = {}
    for _, path in uncovered:
        by_area[area_of(path)] = by_area.get(area_of(path), 0) + 1
    return {
        "write_operations": len(operations),
        "covered": len(operations) - len(uncovered),
        "uncovered": [{"method": m, "path": p, "area": area_of(p)} for m, p in uncovered],
        "uncovered_by_area": dict(sorted(by_area.items(), key=lambda kv: (-kv[1], kv[0]))),
        "stale_hypotheses": stale,
    }


def render(report: Mapping[str, Any]) -> str:
    lines = [
        (
            f"race coverage: {report['covered']}/{report['write_operations']} write "
            f"operations have a probe, {len(report['uncovered'])} uncovered"
        )
    ]
    for area, count in report["uncovered_by_area"].items():
        lines.append(f"  {count:>3}  {area}")
    for item in report["uncovered"]:
        lines.append(f"    - {item['method']:<6} {item['path']}")
    for row in report["stale_hypotheses"]:
        lines.append(f"  stale: {row['id']} → {row['method']} {row['endpoint']} (no such operation)")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Race-contour coverage against the contract")
    parser.add_argument("--spec", default="docs/contracts/openapi.json")
    parser.add_argument("--hypotheses", default="tests/race/hypotheses")
    parser.add_argument("--json", default="", help="write the report here")
    parser.add_argument("--fail-on-gaps", action="store_true")
    args = parser.parse_args(argv)

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    report = gaps(spec, load_hypotheses(Path(args.hypotheses)))
    print(render(report))
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"event=race_coverage written={out}")
    if args.fail_on_gaps and report["uncovered"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
