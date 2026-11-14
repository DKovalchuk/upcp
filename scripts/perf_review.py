"""Perf review agent — deterministic projection and publication (SPEC-0035).

The model writes prose only. This CLI owns every number and every GitLab
mutation:

- ``gate``    — Scheduled Task gate: prints ``due: N pipeline(s)`` and exits 0
                only when the cursor is behind the newest successful develop
                pipeline; silent when idle (no model turn).
- ``prepare`` — builds a bounded input pack per pipeline (verdict JSON, report
                excerpt, merged MRs, diffstat) + the prompt file the agent
                reads.
- ``publish`` — validates the assessment against the template contract, posts
                one journal-issue note and one note per merged MR, advances the
                cursor per fully published pipeline.

Environment (never committed): ``GITLAB_TOKEN`` (read_api+api), ``GITLAB_URL``
(default http://gitlab.local:8929), ``GITLAB_PROJECT_ID`` (default 10).

Exit codes: 0 = ok/silent; 2 = invalid input or a failed publish target.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

if __package__:
    from . import perf_notify
else:  # executed as a script: scripts/ is on sys.path
    import perf_notify  # type: ignore[no-redef]

STATE_SCHEMA = "upcp-perf-review-state/v1"
PACK_SCHEMA = "upcp-perf-review-pack/v1"
DEFAULT_URL = "http://gitlab.local:8929"
DEFAULT_PROJECT_ID = "10"
BACKLOG_CAP = 5
REQUIRED_HEADING = "### "
TEMPLATE_REF = "docs/templates/PERF-ASSESSMENT-template.md"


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

    def post_json(self, path: str, payload: dict) -> dict:
        response = self._client.post(path, json=payload)
        response.raise_for_status()
        return response.json()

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
            "journal_issue_iid": None,
            "last_pipeline_id": 0,
            "last_commit_sha": "",
            "processed": [],
        }
    return json.loads(p.read_text())


def save_state(path: str | Path, state: dict) -> None:
    Path(path).write_text(json.dumps(state, indent=2) + "\n")


def _pipelines(client: GitLabClient, project: str) -> list[dict]:
    data = client.get_json(
        f"{_base(project)}/pipelines",
        {"ref": "develop", "status": "success", "per_page": BACKLOG_CAP},
    )
    return [p for p in data if isinstance(p, dict) and p.get("id")]


def cmd_gate(args, client: GitLabClient) -> int:
    """Print only when a newer pipeline actually carries a verdict artifact.

    A new pipeline without `perf:verdict` (the job is advisory and may be
    skipped) must not wake the model — every delivered turn costs tokens.
    """
    state = load_state(args.state)
    project = _project()
    due = 0
    for pipeline in _pipelines(client, project):
        if int(pipeline["id"]) <= int(state.get("last_pipeline_id") or 0):
            continue
        try:
            if _verdict_job(client, project, int(pipeline["id"])):
                due += 1
        except httpx.HTTPError:
            continue
    if due:
        print(f"due: {due} pipeline(s) with perf:verdict after #{state.get('last_pipeline_id')}")
    return 0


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
        try:
            report = client.get_text(
                f"{_base(project)}/jobs/{job['id']}/artifacts/perf-verdict.md"
            )[:4000]
        except httpx.HTTPError:
            report = ""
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
        print(f"event=perf_review skip pipeline={pipeline_id} reason={exc}")
        return None
    return {
        "schema": PACK_SCHEMA,
        "pipeline_id": pipeline_id,
        "commit_sha": pipeline.get("sha", ""),
        "pipeline_url": f"{client._client.base_url}/-/pipelines/{pipeline_id}",
        "profile": verdict.get("profile", "verdict"),
        "verdict": verdict,
        "report_excerpt": report,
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


def _prompt(pack: dict) -> str:
    verdict = pack["verdict"]
    regressions = verdict.get("regressions") or []
    mrs = ", ".join(f"!{mr['iid']} {mr['title']}" for mr in pack["merged_mrs"]) or "—"
    lines = [
        "# Perf review input",
        "",
        f"Follow `{TEMPLATE_REF}` and the `perf-review` skill.",
        f"Input pack: `pipeline-{pack['pipeline_id']}.json` (numbers come ONLY from it).",
        "",
        f"- Pipeline: {pack['pipeline_id']} @ `{pack['commit_sha'][:12]}`",
        f"- Profile: {pack['profile']}",
        f"- Verdict: **{verdict.get('verdict')}** "
        f"(reference: {verdict.get('reference', {}).get('kind')})",
        f"- Regressions: {len(regressions)}; improvements: {len(verdict.get('improvements') or [])}",
        f"- Merged MRs: {mrs}",
        f"- Diffstat: {pack['diffstat']['files']} file(s), {pack['diffstat']['commits']} commit(s)",
        "",
        "Write the assessment to a file, then run:",
        f"`python scripts/perf_review.py publish --pipeline {pack['pipeline_id']} --text <file>`",
    ]
    return "\n".join(lines) + "\n"


def cmd_prepare(args, client: GitLabClient) -> int:
    project = _project()
    state = load_state(args.state)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    prepared = 0
    pipelines = sorted(_pipelines(client, project), key=lambda p: int(p["id"]), reverse=True)
    for pipeline in pipelines:
        if prepared >= BACKLOG_CAP:
            break
        if int(pipeline["id"]) <= int(state.get("last_pipeline_id") or 0):
            continue
        pack = _pack(client, project, pipeline, state)
        if not pack:
            continue
        (out / f"pipeline-{pack['pipeline_id']}.json").write_text(json.dumps(pack, indent=2) + "\n")
        (out / f"pipeline-{pack['pipeline_id']}.prompt.md").write_text(_prompt(pack))
        prepared += 1
    if prepared:
        print(f"prepared: {prepared} pack(s) in {out}")
    return 0


def _validate(text: str) -> str | None:
    if REQUIRED_HEADING not in text:
        return f"assessment lacks the template heading '{REQUIRED_HEADING}'"
    return None


def _target_mrs(client: GitLabClient, project: str, sha: str) -> list[dict]:
    mrs = client.get_json(
        f"{_base(project)}/merge_requests",
        {"state": "merged", "target_branch": "develop", "per_page": 20},
    )
    if not sha:
        return mrs
    matching = [mr for mr in mrs if mr.get("merge_commit_sha") == sha]
    return matching or mrs


def cmd_publish(args, client: GitLabClient) -> int:
    project = _project()
    state = load_state(args.state)
    pipeline_id = int(args.pipeline)
    if pipeline_id in (state.get("processed") or []):
        return 0  # idempotent: already published

    text = Path(args.text).read_text()
    problem = _validate(text)
    if problem:
        print(f"ERROR: {problem}", file=sys.stderr)
        return 2

    sha = ""
    try:
        pipeline = client.get_json(f"{_base(project)}/pipelines/{pipeline_id}")
        sha = pipeline.get("sha", "")
    except httpx.HTTPError:
        pipeline = None

    mrs = _target_mrs(client, project, sha)
    journal_iid = state.get("journal_issue_iid")
    if not journal_iid and not args.dry_run:
        issue = client.post_json(
            f"{_base(project)}/issues",
            {
                "title": "Performance journal",
                "labels": "perf",
                "description": "Assessments published by the perf-review agent (SPEC-0035).",
            },
        )
        journal_iid = issue.get("iid")
        state["journal_issue_iid"] = journal_iid

    if args.dry_run:
        print(
            f"dry-run pipeline={pipeline_id} journal={journal_iid} "
            f"mrs={[mr.get('iid') for mr in mrs]} chars={len(text)}"
        )
        return 0

    failures: list[str] = []
    try:
        client.post_json(f"{_base(project)}/issues/{journal_iid}/notes", {"body": text})
        print(f"event=perf_review published target=journal issue={journal_iid}")
    except httpx.HTTPError as exc:
        failures.append(f"journal:{journal_iid}:{exc}")

    for mr in mrs:
        try:
            client.post_json(
                f"{_base(project)}/merge_requests/{mr['iid']}/notes",
                {"body": text},
            )
            print(f"event=perf_review published target=mr iid={mr['iid']}")
        except httpx.HTTPError as exc:
            failures.append(f"mr:{mr['iid']}:{exc}")

    if failures:
        print("ERROR: publish incomplete: " + "; ".join(failures), file=sys.stderr)
        return 2

    perf_notify.handle_publish(
        client,
        project,
        pipeline_id,
        text,
        state,
        Path(args.state).parent / "perf-review",
        Path(args.pack) if args.pack else None,
    )

    state.setdefault("processed", []).append(pipeline_id)
    state["last_pipeline_id"] = max(int(state.get("last_pipeline_id") or 0), pipeline_id)
    if sha:
        state["last_commit_sha"] = sha
    save_state(args.state, state)
    return 0


def main(argv: list[str] | None = None, client: GitLabClient | None = None) -> int:
    parser = argparse.ArgumentParser(description="Perf review agent CLI (SPEC-0035)")
    sub = parser.add_subparsers(dest="command", required=True)

    gate = sub.add_parser("gate", help="Scheduled Task gate (silent when idle)")
    gate.add_argument("--state", required=True)

    prepare = sub.add_parser("prepare", help="build input packs for the model")
    prepare.add_argument("--state", required=True)
    prepare.add_argument("--out", required=True)

    publish = sub.add_parser("publish", help="post the assessment to GitLab")
    publish.add_argument("--state", required=True)
    publish.add_argument("--pipeline", required=True)
    publish.add_argument("--text", required=True)
    publish.add_argument(
        "--pack", help="prepared pipeline pack (default .qwen/state/perf-review/pipeline-<id>.json)"
    )
    publish.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    owns_client = client is None
    if client is None:
        token = os.environ.get("GITLAB_TOKEN", "")
        if not token:
            print("ERROR: GITLAB_TOKEN is not set", file=sys.stderr)
            return 2
        client = GitLabClient(os.environ.get("GITLAB_URL", DEFAULT_URL), token)
    try:
        handler = {"gate": cmd_gate, "prepare": cmd_prepare, "publish": cmd_publish}[args.command]
        return handler(args, client)
    finally:
        if owns_client:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
