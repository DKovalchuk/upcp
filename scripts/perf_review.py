"""Perf review agent — event-only reporting (TASK-0305).

Quiet is the normal state: the gate evaluates deterministic triggers and stays
silent unless a material event exists. The model writes prose only, and the
only delivery channel is Telegram.

- ``gate``    — fetch new develop verdicts, evaluate T1/T3, advance the state;
                prints one line and writes ``event-<pipeline>.json`` only when
                an event fires (no output ⇒ no model turn).
- ``publish`` — validate the report (heading + numbers from the event pack),
                write ``event-<pipeline>.report.md`` and send it to Telegram.
                No GitLab writes.

Environment (never committed): ``GITLAB_TOKEN`` (read_api) for the gate,
``TELEGRAM_BOT_TOKEN`` / ``TELEGRAM_CHAT_ID`` for delivery.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import httpx

if __package__:
    from . import perf_events, perf_notify
else:  # executed as a script: scripts/ is on sys.path
    import perf_events  # type: ignore[no-redef]
    import perf_notify  # type: ignore[no-redef]

STATE_SCHEMA = "upcp-perf-review-state/v1"
PACK_SCHEMA = "upcp-perf-review-pack/v1"
DEFAULT_URL = "http://gitlab.local:8929"
DEFAULT_PROJECT_ID = "10"
BACKLOG_CAP = 5
REQUIRED_HEADING = "### "
TEMPLATE_REF = "docs/templates/PERF-ASSESSMENT-template.md"
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


class GitLabClient:
    """Thin REST wrapper; `transport` exists for tests (httpx.MockTransport)."""

    def __init__(self, base_url: str, token: str, transport: httpx.BaseTransport | None = None):
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"PRIVATE-TOKEN": token},
            transport=transport,
            timeout=20.0,
        )

    def get_json(self, path: str, params: dict | None = None) -> dict | list:
        response = self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    def get_text(self, path: str, params: dict | None = None) -> str:
        response = self._client.get(path, params=params)
        response.raise_for_status()
        return response.text

    def close(self) -> None:
        self._client.close()


def _project() -> str:
    return os.environ.get("GITLAB_PROJECT_ID", DEFAULT_PROJECT_ID)


def _base(project: str) -> str:
    return f"/api/v4/projects/{project}"


def load_state(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return {
            "schema": STATE_SCHEMA,
            "last_pipeline_id": 0,
            "last_commit_sha": "",
            "processed": [],
            "events": {},
            "slo_streak": {},
        }
    return json.loads(p.read_text())


def save_state(path: str | Path, state: dict) -> None:
    Path(path).write_text(json.dumps(state, indent=2) + "\n")


def _pipelines(client: GitLabClient, project: str) -> list[dict]:
    data = client.get_json(
        f"{_base(project)}/pipelines",
        {"ref": "develop", "status": "success", "per_page": BACKLOG_CAP},
    )
    return sorted(
        (p for p in data if isinstance(p, dict) and p.get("id")),
        key=lambda p: int(p["id"]),
    )


def _verdict_job(client: GitLabClient, project: str, pipeline_id: int) -> dict | None:
    jobs = client.get_json(f"{_base(project)}/pipelines/{pipeline_id}/jobs", {"per_page": 100})
    for job in jobs:
        if job.get("name") == "perf:verdict" and job.get("status") == "success":
            return job
    return None


def _pack(client: GitLabClient, project: str, pipeline: dict, state: dict) -> dict | None:
    pipeline_id = int(pipeline["id"])
    try:
        job = _verdict_job(client, project, pipeline_id)
        if not job:
            return None
        verdict = client.get_json(f"{_base(project)}/jobs/{job['id']}/artifacts/perf-verdict.json")
        compare = client.get_json(
            f"{_base(project)}/repository/compare",
            {
                "from": state.get("last_commit_sha") or pipeline.get("sha", ""),
                "to": pipeline.get("sha", ""),
            },
        )
        mrs = client.get_json(
            f"{_base(project)}/merge_requests",
            {
                "state": "merged",
                "target_branch": "develop",
                "per_page": 20,
                "updated_after": pipeline.get("created_at", ""),
            },
        )
    except httpx.HTTPError as exc:
        print(f"event=perf_review skip pipeline={pipeline_id} reason={exc}", file=sys.stderr)
        return None
    return {
        "schema": PACK_SCHEMA,
        "pipeline_id": pipeline_id,
        "commit_sha": pipeline.get("sha", ""),
        "pipeline_url": f"{client._client.base_url}/-/pipelines/{pipeline_id}",
        "profile": verdict.get("profile", "verdict"),
        "verdict": verdict,
        "merged_mrs": [
            {
                "iid": mr.get("iid"),
                "title": mr.get("title", ""),
                "merge_commit_sha": mr.get("merge_commit_sha", ""),
            }
            for mr in mrs
        ],
        "diffstat": {
            "files": len(compare.get("diffs") or []),
            "commits": len(compare.get("commits") or []),
        },
    }


def _event_prompt(pack: dict) -> str:
    events = pack.get("events") or []
    lines = [
        "# Perf event report",
        "",
        f"Follow `{TEMPLATE_REF}` and the `perf-review` skill.",
        f"Input pack: `event-{pack['pipeline_id']}.json` — numbers come ONLY from it.",
        "",
        f"- Pipeline: {pack['pipeline_id']} @ `{str(pack.get('commit_sha') or '')[:12]}`",
        f"- Profile: {pack.get('profile')}",
        f"- Verdict: **{(pack.get('verdict') or {}).get('verdict')}**",
        f"- Events: {len(events)}",
    ]
    for event in events:
        lines.append(
            f"  - {event['detector']} · {event['scope']} {event['metric']} · "
            f"current {event['current']} vs {event['threshold']}"
        )
    lines += [
        "",
        "Write ONE report in live language (humour allowed), then run:",
        f"`python scripts/perf_review.py publish --state {'.qwen/state/perf-review.json'} "
        f"--pipeline {pack['pipeline_id']} --text <file>`",
    ]
    return "\n".join(lines) + "\n"


def cmd_gate(args, client: GitLabClient) -> int:
    """Evaluate new verdicts; print and emit a pack only when an event fires."""
    state = load_state(args.state)
    out = Path(args.pack_dir)
    out.mkdir(parents=True, exist_ok=True)
    for pipeline in _pipelines(client, _project()):
        pipeline_id = int(pipeline["id"])
        pending = state.get("pending_pipeline_id")
        pack_path = out / f"event-{pipeline_id}.json"
        if pending == pipeline_id and pack_path.is_file():
            findings = len(json.loads(pack_path.read_text()).get("events") or [])
            print(f"event: pipeline={pipeline_id} findings={findings} pack={pack_path}")
            return 0
        if pipeline_id <= int(state.get("last_pipeline_id") or 0):
            continue
        job = _verdict_job(client, _project(), pipeline_id)
        if not job:
            # The advisory job may be skipped: do not block the cursor forever.
            state.setdefault("processed", []).append(pipeline_id)
            state["last_pipeline_id"] = pipeline_id
            save_state(args.state, state)
            continue
        pack = _pack(client, _project(), pipeline, state)
        if not pack:
            return 0  # temporary GitLab error: retry on the next fire
        events = perf_events.evaluate(pack, state)
        if events:
            event_pack = perf_events.build_pack(pack, events)
            (out / f"event-{pipeline_id}.json").write_text(perf_events.dumps(event_pack))
            (out / f"event-{pipeline_id}.prompt.md").write_text(_event_prompt(event_pack))
            state["pending_pipeline_id"] = pipeline_id
            save_state(args.state, state)
            print(
                f"event: pipeline={pipeline_id} findings={len(events)} "
                f"pack={out / f'event-{pipeline_id}.json'}"
            )
            return 0
        perf_events.record_run(state, pack)
        save_state(args.state, state)
    return 0


def _validate(text: str, pack: dict) -> str | None:
    if REQUIRED_HEADING not in text:
        return f"report lacks the heading '{REQUIRED_HEADING}'"
    blob = json.dumps(pack, ensure_ascii=False)
    for match in NUMBER_RE.finditer(text):
        token = match.group(0).replace(",", ".")
        value = float(token)
        if token in blob:
            continue
        if value.is_integer() and (value <= 10 or 2000 <= value <= 2100):
            continue  # ordinals, counts and years are not measurements
        return f"number {token} is not in the event pack"
    return None


def cmd_publish(args, client: GitLabClient) -> int:
    state = load_state(args.state)
    pipeline_id = int(args.pipeline)
    if pipeline_id in (state.get("processed") or []):
        return 0  # idempotent: already delivered

    text = Path(args.text).read_text()
    pack_path = (
        Path(args.pack)
        if args.pack
        else Path(args.state).parent / "perf-review" / f"event-{pipeline_id}.json"
    )
    if not pack_path.is_file():
        print(f"ERROR: event pack {pack_path} is missing", file=sys.stderr)
        return 2
    pack = json.loads(pack_path.read_text())
    problem = _validate(text, pack)
    if problem:
        print(f"ERROR: {problem}", file=sys.stderr)
        return 2

    creds = perf_notify.telegram_credentials()
    if not creds:
        print("ERROR: TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID are not configured", file=sys.stderr)
        return 2

    report_path = pack_path.parent / f"event-{pipeline_id}.report.md"
    caption = perf_events.build_caption(pack)
    if args.dry_run:
        print(
            f"dry-run pipeline={pipeline_id} events={len(pack.get('events') or [])} "
            f"chars={len(text)} report={report_path}"
        )
        return 0

    report_path.write_text(text)
    try:
        perf_notify.send_telegram(creds, caption, report_path)
    except httpx.HTTPError as exc:
        print(f"ERROR: telegram delivery failed: {exc}", file=sys.stderr)
        return 2

    perf_events.record_run(state, pack)
    perf_events.mark_reported(state, pack.get("events") or [])
    state.pop("pending_pipeline_id", None)
    save_state(args.state, state)
    print(
        f"event=perf_review delivered pipeline={pipeline_id} events={len(pack.get('events') or [])}"
    )
    return 0


def main(argv: list[str] | None = None, client: GitLabClient | None = None) -> int:
    parser = argparse.ArgumentParser(description="Perf review agent CLI (TASK-0305)")
    sub = parser.add_subparsers(dest="command", required=True)

    gate = sub.add_parser("gate", help="Scheduled Task gate (silent unless an event fires)")
    gate.add_argument("--state", required=True)
    gate.add_argument("--pack-dir", default=".qwen/state/perf-review")

    publish = sub.add_parser("publish", help="deliver one event report to Telegram")
    publish.add_argument("--state", required=True)
    publish.add_argument("--pipeline", required=True)
    publish.add_argument("--text", required=True)
    publish.add_argument("--pack")
    publish.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    owns_client = client is None
    if client is None:
        token = os.environ.get("GITLAB_TOKEN", "")
        if not token and args.command == "gate":
            print("ERROR: GITLAB_TOKEN is not set", file=sys.stderr)
            return 2
        client = GitLabClient(os.environ.get("GITLAB_URL", DEFAULT_URL), token)
    try:
        handler = {"gate": cmd_gate, "publish": cmd_publish}[args.command]
        return handler(args, client)
    finally:
        if owns_client:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
