"""Quality gate must never inherit a stale test stack (TASK-0189).

A cancelled gate job skips ``after_script`` and leaves ``upcp-test-ci-*``
containers running. The next gate's ``docker compose up -d`` then reports
"Container ... Running" and reuses them; a redis left unhealthy by the load
tests fails the gate in ~2 minutes before any suite starts.
"""

from __future__ import annotations

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _ci_job_block(ci_text: str, job: str) -> str:
    lines = ci_text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"{job}:")
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if line and not line[0].isspace() and line.rstrip().endswith(":"):
            return "\n".join(lines[start:i])
    return "\n".join(lines[start:])


def test_quality_gate_tears_down_before_starting_the_stack() -> None:
    block = _ci_job_block((_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8"), "quality:gate")
    down = block.find("down -v --remove-orphans")
    up = block.find("up -d db redis app frontend nginx")
    assert down != -1, "gate must clean stale containers/volumes on entry"
    assert up != -1, "gate stack start missing"
    assert down < up, "teardown must run before 'up -d'"
