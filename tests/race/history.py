"""Durable run history of the race contour (TASK-0341, SPEC-0036 §9).

`findings.json` lives with its run directory and is removed after 30 days
(TASK-0340), so a flake looked exactly like a first-time finding and no trend
across nights existed. The history is an append-only JSONL next to the run
directories: one line per run, appended after the report is written, cheap to
grow and safe to lose a line of.

Reader rules: a truncated or garbled line is skipped, never raised — a killed
job may leave a half line, and a diagnosis may not die of it. The window is
the last ``HISTORY_WINDOW`` runs; the file itself is not trimmed (a night run
adds a few hundred bytes, and the cleanup only spares the file by name).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HISTORY_NAME = "history.jsonl"
HISTORY_WINDOW = 20


def iso_started_at(run_id: str) -> str:
    """UTC ISO start of the run, encoded in its id (`YYYYMMDDTHHMMSSZ-profile`)."""
    raw = (run_id or "").split("-")[0]
    try:
        stamp = datetime.strptime(raw, "%Y%m%dT%H%M%SZ")
    except ValueError:
        return ""
    return stamp.replace(tzinfo=UTC).isoformat()


def run_record(
    *,
    run_id: str,
    profile: str,
    duration_s: float,
    outcome: str,
    skipped: Sequence[str],
    findings: Sequence[Mapping[str, Any]],
    started_at: str = "",
) -> dict[str, Any]:
    """One history line. Probe entries mirror `findings.json`, nothing more.

    ``started_at`` defaults to the UTC ISO stamp encoded in the run id; the
    report keeps its compact `YYYYMMDDTHHMMSSZ` form, the history does not.
    """
    return {
        "run_id": run_id,
        "profile": profile,
        "started_at": started_at or iso_started_at(run_id),
        "duration_s": round(float(duration_s), 2),
        "outcome": outcome,
        "skipped": list(skipped),
        "probes": [
            {
                "id": finding.get("probe", ""),
                "class": finding.get("class"),
                "verdict": finding.get("verdict"),
                "reproducibility": finding.get("reproducibility"),
            }
            for finding in findings
        ],
    }


def append_run(record: Mapping[str, Any], path: Path) -> None:
    """Append exactly one JSON line. The caller decides whether a failure matters."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def read_runs(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    """Records oldest → newest; unreadable lines and files are simply absent."""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    runs: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            runs.append(record)
    if limit is not None and limit >= 0:
        return runs[-limit:] if limit else []
    return runs


def probe_history(
    probe_ids: Sequence[str], *, path: Path, runs: int = HISTORY_WINDOW
) -> dict[str, dict[str, Any]]:
    """Window over the file; see :func:`probe_history_records`."""
    return probe_history_records(read_runs(path, limit=runs), probe_ids)


def probe_history_records(
    records: Sequence[Mapping[str, Any]],
    probe_ids: Sequence[str],
    runs: int = HISTORY_WINDOW,
) -> dict[str, dict[str, Any]]:
    """`{probe_id: {runs, last_verdicts}}` over the last ``runs`` records.

    Only the runs where the probe actually reported count: a budget-exhausted
    night is a gap in the series, not a verdict. Keys keep the caller's order.
    The records may come from the portable artifact, not only the local file
    (TASK-0345), which is why this takes them directly.
    """
    records = list(records)[-runs:] if runs is not None else list(records)
    block: dict[str, dict[str, Any]] = {}
    for probe_id in probe_ids:
        verdicts: list[Any] = []
        for record in records:
            probes = record.get("probes")
            if not isinstance(probes, list):
                continue
            for probe in probes:
                if isinstance(probe, dict) and probe.get("id") == probe_id:
                    verdicts.append(probe.get("verdict"))
                    break
        if verdicts:
            block[probe_id] = {"runs": len(verdicts), "last_verdicts": verdicts}
    return block


ARTIFACT_NAME = "race-history.json"
ARTIFACT_KEEP = 200


def load_artifact(path: Path) -> list[dict[str, Any]]:
    """Read a portable history artifact: a JSON list, or JSONL when in doubt.

    The artifact travels between runners through GitLab job artifacts
    (TASK-0345), so it may arrive truncated or absent; both are "no history".
    """
    try:
        raw = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return []
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return read_runs(path)
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    return []


def merge_runs(
    previous: Sequence[Mapping[str, Any]],
    current: Sequence[Mapping[str, Any]],
    keep: int = ARTIFACT_KEEP,
) -> list[dict[str, Any]]:
    """Union by `run_id`, newest wins, oldest dropped past ``keep``.

    A run that reached two runners (local file plus artifact) must appear once:
    the later copy replaces the earlier one rather than the history growing by
    duplicates on every merge.
    """
    merged: dict[str, dict[str, Any]] = {}
    for record in [*previous, *current]:
        run_id = str(record.get("run_id", ""))
        if not run_id:
            continue
        merged[run_id] = dict(record)
    ordered = sorted(merged.items(), key=lambda item: (item[1].get("started_at") or "", item[0]))
    return [record for _, record in ordered[-keep:]]


def write_artifact(path: Path, runs: Sequence[Mapping[str, Any]]) -> None:
    """Write the portable artifact (compact JSON list); parent dirs are created."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(list(runs), ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )
