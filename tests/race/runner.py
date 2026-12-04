"""Executor for the race-hunting contour (SPEC-0036, DESIGN-0036 §2.2).

One executor serves both the gate smoke subset and the nightly run:

    python tests/race/runner.py --profile smoke --report
    python tests/race/runner.py --profile nightly --area delivery --report

Exit codes: 0 clean, 1 a confirmed (or probabilistic) bug was found,
2 the stand or the environment failed. Oracles decide verdicts (D6); the
runner only provokes, repeats and classifies.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
RACE_ROOT = Path(__file__).resolve().parent
RESULTS_ROOT = RACE_ROOT / "results"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(RACE_ROOT.parent))

from race import history, metrics  # noqa: E402
from race.contract import Observation, RunContext, Verdict  # noqa: E402
from race.notify import notify_report  # noqa: E402
from race.oracles import ORACLES  # noqa: E402
from race.scenarios._auth import authenticate  # noqa: E402

PROFILE_CLASSES: dict[str, frozenset[str] | None] = {
    "smoke": frozenset({"T1", "T4", "T5"}),
    "nightly": None,
}
CONFIRMED_VERDICTS = frozenset({"bug", "probabilistic bug"})
SEVERITY = {
    "T1": "high",
    "T2": "medium",
    "T3": "high",
    "T4": "high",
    "T5": "medium",
    "T6": "high",
    "T7": "high",
}
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "app", "nginx"})
# TASK-0296: a single violation is a lead. Grow the sample to ten before
# calling a probabilistic bug; never extend a deterministic failure.
MIN_EVIDENCE = 10
EXTENSION_BLOCK = 5
MAX_EXTENSIONS = 2
# TASK-0297: one hung scenario must not eat the night. A probe attempt gets
# 90 s; the run gets 45 min, leaving the hour-long job enough for the stack.
ATTEMPT_TIMEOUT_S = 90.0
RUN_BUDGET_S = 2700.0
# TASK-0341: hypotheses may overlap, but the default is one lane — a verdict
# outweighs seconds, and cross traffic on the stand can turn `clean` into noise.
MAX_PARALLEL = 4


def _env_seconds(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def attempt_timeout() -> float:
    return _env_seconds("RACE_ATTEMPT_TIMEOUT", ATTEMPT_TIMEOUT_S)


def run_budget() -> float:
    return _env_seconds("RACE_RUN_BUDGET", RUN_BUDGET_S)


def parallel_hypotheses() -> int:
    """`RACE_PARALLEL`: 1 by default, capped at `MAX_PARALLEL`, garbage is 1."""
    raw = (os.environ.get("RACE_PARALLEL") or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return 1
    return max(1, min(value, MAX_PARALLEL))


@dataclass(frozen=True)
class Hypothesis:
    id: str
    klass: str
    area: str
    method: str
    endpoint: str
    provocation: str
    oracle: str
    expected: str
    scenario: str
    repeats: int = 5
    profile: str = "nightly"
    enabled: bool = True

    @property
    def fingerprint(self) -> str:
        raw = f"{self.klass}|{self.method}|{self.endpoint}|{self.oracle}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class Finding:
    fingerprint: str
    class_: str
    area: str
    endpoint: str
    oracle: str
    reproducibility: str
    verdict: str
    severity: str
    detail: str
    repro_path: str
    suspected_layer: str = "unknown"
    provocation: str = ""
    expected: str = ""
    probe: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "fingerprint": self.fingerprint,
            "class": self.class_,
            "area": self.area,
            "endpoint": self.endpoint,
            "oracle": self.oracle,
            "reproducibility": self.reproducibility,
            "verdict": self.verdict,
            "severity": self.severity,
            "detail": self.detail,
            "repro_path": self.repro_path,
            "suspected_layer": self.suspected_layer,
            # Kept for the issue body: an agent must not have to read the
            # harness to learn what was provoked and what was expected.
            "provocation": self.provocation,
            "expected": self.expected,
            "probe": self.probe,
        }


def load_hypotheses(area: str | None = None) -> list[Hypothesis]:
    hypotheses: list[Hypothesis] = []
    for path in sorted((RACE_ROOT / "hypotheses").glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for item in raw.get("hypotheses", []):
            hypothesis = Hypothesis(
                id=item["id"],
                klass=item["class"],
                area=item["area"],
                method=item["method"],
                endpoint=item["endpoint"],
                provocation=item["provocation"],
                oracle=item["oracle"],
                expected=item["expected"],
                scenario=item["scenario"],
                repeats=int(item.get("repeats", 5)),
                profile=item.get("profile", "nightly"),
                enabled=bool(item.get("enabled", True)),
            )
            if area and hypothesis.area != area:
                continue
            if hypothesis.oracle not in ORACLES:
                raise SystemExit(f"{path.name}: unknown oracle {hypothesis.oracle}")
            hypotheses.append(hypothesis)
    return hypotheses


def classify(verdicts: list[Verdict]) -> str:
    """Judge on conclusive attempts, and do not speak about a single hit.

    Five repeats are too few to tell a rare defect from a stand hiccup
    (TASK-0296): one violation is a lead, not a finding. `bug` still means
    "no conclusive attempt survived"; `probabilistic bug` needs a reproduced
    violation (>=2) on at least a fifth of the conclusive sample. Environment
    failures never count as violations, but they do not hide a real one.
    """
    conclusive = [v for v in verdicts if not v.env]
    if not conclusive:
        return "env"
    violations = [v for v in conclusive if not v.ok]
    if not violations:
        return "clean"
    if len(violations) == len(conclusive):
        # Two consecutive failures are a broken contract; one is a lead.
        return "bug" if len(conclusive) >= 2 else "flake"
    if len(violations) >= 2 and len(violations) * 5 >= len(conclusive):
        return "probabilistic bug"
    return "flake"


def needs_more_evidence(verdicts: list[Verdict]) -> bool:
    """A first violation buys more repeats: the sample decides, not the hunch."""
    conclusive = [v for v in verdicts if not v.env]
    violations = [v for v in conclusive if not v.ok]
    if not violations:
        return False
    if len(violations) == len(conclusive) and len(conclusive) >= 2:
        return False  # already deterministic — proof needs no more attempts
    return len(conclusive) < MIN_EVIDENCE


def _detail_and_rate(verdicts: list[Verdict]) -> tuple[str, str]:
    """Human-facing detail and rate: real violations, never transport noise."""
    real = [v for v in verdicts if not v.ok and not v.env]
    candidates = real or [v for v in verdicts if not v.ok] or verdicts
    detail = candidates[0].detail if candidates else "no observations"
    return detail, f"{len(real)}/{len(verdicts)}"


async def _scenario_run(name: str, client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    module = importlib.import_module(f"race.scenarios.{name}")
    return list(await module.run(client, ctx))


def _ensure_local(url: str) -> None:
    host = httpx.URL(url).host or ""
    if host not in LOCAL_HOSTS:
        raise SystemExit(
            f"REFUSED: {url} is not an allowlisted local host {sorted(LOCAL_HOSTS)}; "
            "the contour never touches prod or stage"
        )


async def _judge(
    hypothesis: Hypothesis, ctx: RunContext, attempt, *, timeout: float
) -> list[Verdict]:
    """Collect verdicts until the sample can judge, or the extension cap is hit.

    The first violation extends the run by ``EXTENSION_BLOCK`` repeats, up to
    ``MAX_EXTENSIONS`` times (TASK-0296). A clean probe and a deterministically
    broken one keep their declared repeats: neither needs more attempts.

    Every attempt is bounded by ``timeout`` and isolated (TASK-0297): a hung
    scenario and a broken scenario both become `env` verdicts, so the remaining
    hypotheses still run. Cancellation is deliberately not swallowed — it means
    the job itself was stopped.
    """
    verdicts: list[Verdict] = []
    target = ctx.retries_for(hypothesis.repeats, hypothesis.profile)
    extensions = 0
    while True:
        while len(verdicts) < target:
            try:
                verdicts.append(await asyncio.wait_for(attempt(), timeout))
            except TimeoutError:
                verdicts.append(Verdict(False, f"timeout after {timeout:g}s", env=True))
            except Exception as exc:  # noqa: BLE001 — a broken scenario is env, not a verdict
                verdicts.append(Verdict(False, f"scenario crashed: {exc!r}", env=True))
        if not needs_more_evidence(verdicts) or extensions >= MAX_EXTENSIONS:
            return verdicts
        target += EXTENSION_BLOCK
        extensions += 1


async def run_hypothesis(hypothesis: Hypothesis, ctx: RunContext, run_dir: Path) -> Finding:
    oracle = ORACLES[hypothesis.oracle]
    async with httpx.AsyncClient(base_url=ctx.base_url, timeout=30.0) as client:

        async def attempt() -> Verdict:
            try:
                observations = await _scenario_run(hypothesis.scenario, client, ctx)
            except httpx.HTTPError as exc:
                return Verdict(False, f"transport error: {exc}", env=True)
            return oracle(observations)

        verdicts = await _judge(hypothesis, ctx, attempt, timeout=attempt_timeout())

    verdict = classify(verdicts)
    detail, reproducibility = _detail_and_rate(verdicts)
    repro = run_dir / f"{hypothesis.id}-repro.sh"
    repro.write_text(
        "#!/usr/bin/env bash\n"
        f"# {hypothesis.id} ({hypothesis.klass}, oracle {hypothesis.oracle})\n"
        f"# provocation: {hypothesis.provocation.strip()}\n"
        f"RACE_SEED={ctx.seed} RACE_WORKERS={ctx.workers} \\\n"
        f"  python tests/race/runner.py --profile {hypothesis.profile} "
        f"--area {hypothesis.area} --only {hypothesis.id} --report\n",
        encoding="utf-8",
    )
    repro.chmod(0o755)
    return Finding(
        fingerprint=hypothesis.fingerprint,
        class_=hypothesis.klass,
        area=hypothesis.area,
        endpoint=hypothesis.endpoint,
        oracle=hypothesis.oracle,
        reproducibility=reproducibility,
        verdict=verdict,
        severity=SEVERITY.get(hypothesis.klass, "medium"),
        detail=detail,
        repro_path=str(repro.relative_to(REPO_ROOT)),
        provocation=hypothesis.provocation.strip(),
        expected=hypothesis.expected.strip(),
        probe=hypothesis.id,
    )


async def _execute(
    selected: list[Hypothesis],
    ctx: RunContext,
    run_dir: Path,
    *,
    started: float,
    budget: float,
    parallel: int,
) -> tuple[list[Finding], list[str]]:
    """Run the selected hypotheses with at most ``parallel`` in flight.

    Findings keep the order of ``selected`` whatever the finish order, so a
    report reads the same at any parallelism. The budget is checked when a
    worker takes the next hypothesis — never at submit time — so a queued
    hypothesis cannot outlive it; what was taken before the deadline may
    finish. With ``parallel=1`` this is the plain sequential loop.
    """
    findings: list[Finding | None] = [None] * len(selected)
    taken = [False] * len(selected)
    cursor = 0
    lock = asyncio.Lock()
    semaphore = asyncio.Semaphore(max(1, parallel))

    async def worker() -> None:
        nonlocal cursor
        while True:
            async with lock:
                if cursor >= len(selected) or time.monotonic() - started > budget:
                    return
                index = cursor
                cursor += 1
                taken[index] = True
            hypothesis = selected[index]
            async with semaphore:
                finding = await run_hypothesis(hypothesis, ctx, run_dir)
            findings[index] = finding
            print(
                f"{hypothesis.id}: {finding.verdict} "
                f"({finding.reproducibility}) — {finding.detail}"
            )

    await asyncio.gather(*(worker() for _ in range(max(1, parallel))))
    skipped = [
        hypothesis.id
        for hypothesis, was_taken in zip(selected, taken, strict=True)
        if not was_taken
    ]
    return [finding for finding in findings if finding is not None], skipped


async def health_ok(ctx: RunContext) -> bool:
    try:
        async with httpx.AsyncClient(base_url=ctx.base_url, timeout=10.0) as client:
            response = await client.get("/health")
    except httpx.HTTPError:
        return False
    return response.status_code == 200


async def run(
    profile: str,
    area: str | None,
    only: str | None,
    notify: bool = False,
    history_in: Path | None = None,
    history_out: Path | None = None,
) -> int:
    base_url = os.environ.get("RACE_BASE_URL", "http://localhost:3072")
    # Another runner's nights, fetched as a GitLab artifact (TASK-0345): the
    # local file only knows this machine, the artifact travels with the job.
    previous = history.load_artifact(history_in) if history_in else []
    _ensure_local(base_url)
    ctx = RunContext(
        base_url=base_url,
        email=os.environ.get("RACE_EMAIL", "admin@upcp.dev"),
        password=os.environ.get("RACE_PASSWORD", ""),
        seed=int(os.environ.get("RACE_SEED", "1234")),
        workers=int(os.environ.get("RACE_WORKERS", "8")),
    )
    run_id = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{profile}"
    run_dir = RESULTS_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    if not await health_ok(ctx):
        _write_report(
            run_dir,
            run_id,
            profile,
            [],
            0.0,
            outcome="stand_unhealthy",
            base_url=base_url,
            notify=notify,
            previous=previous,
            history_out=history_out,
        )
        print(f"env: stand {base_url} is not healthy; report written, nothing provoked")
        return 2

    try:
        async with httpx.AsyncClient(base_url=ctx.base_url, timeout=30.0) as client:
            await authenticate(client, ctx)
    except (httpx.HTTPError, KeyError) as exc:
        _write_report(
            run_dir,
            run_id,
            profile,
            [],
            0.0,
            outcome="auth_failed",
            base_url=base_url,
            notify=notify,
            previous=previous,
            history_out=history_out,
        )
        print(f"env: authentication failed ({exc}); report written, nothing provoked")
        return 2

    allowed = PROFILE_CLASSES[profile]
    selected = [
        h
        for h in load_hypotheses(area)
        if h.enabled and (only is None or h.id == only) and (allowed is None or h.klass in allowed)
    ]
    if not selected:
        print(f"no hypotheses selected for profile={profile} area={area} only={only}")
        _write_report(
            run_dir,
            run_id,
            profile,
            [],
            0.0,
            outcome="no_hypotheses",
            base_url=base_url,
            notify=notify,
            previous=previous,
            history_out=history_out,
        )
        return 0

    findings, skipped = await _execute(
        selected,
        ctx,
        run_dir,
        started=started,
        budget=run_budget(),
        parallel=parallel_hypotheses(),
    )
    if skipped:
        # SPEC-0036 §2.4: the report says which hypotheses were not checked
        # instead of looking whole.
        print(f"WARN: run budget exceeded; {len(skipped)} hypothesis(es) not started")

    duration = time.monotonic() - started
    _write_report(
        run_dir,
        run_id,
        profile,
        findings,
        duration,
        outcome="budget_exhausted" if skipped else "ran",
        base_url=base_url,
        skipped=skipped,
        notify=notify,
        previous=previous,
        history_out=history_out,
    )
    confirmed = [f for f in findings if f.verdict in CONFIRMED_VERDICTS]
    return 1 if confirmed else 0


def _write_report(
    run_dir: Path,
    run_id: str,
    profile: str,
    findings: list[Finding],
    duration: float,
    *,
    outcome: str = "ran",
    base_url: str = "",
    skipped: list[str] | None = None,
    notify: bool = False,
    previous: Sequence[Mapping[str, Any]] = (),
    history_out: Path | None = None,
) -> dict:
    payload = {
        "run_id": run_id,
        "profile": profile,
        "started_at": run_id.split("-")[0],
        "duration_s": round(duration, 2),
        "outcome": outcome,
        "base_url": base_url,
        "tokens_used": None,
        "context": run_context(),
        "skipped_hypotheses": skipped or [],
        "findings": [f.as_dict() for f in findings],
        "history": _history_block(findings, previous),
    }
    (run_dir / "findings.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _record_history(payload, previous, history_out)
    _push_metrics(payload)
    if notify:
        _notify(payload, run_dir)
    return payload


def _history_block(findings: list[Finding], previous: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What the last runs said about these probes (TASK-0341).

    The block is computed before this run is appended, so it is strictly the
    past: `runs` counts the previous runs in the window that reported the
    probe, `last_verdicts` is their order. History is context, never a verdict.
    """
    probes = list(dict.fromkeys(finding.probe for finding in findings if finding.probe))
    try:
        records = history.merge_runs(
            previous, history.read_runs(RESULTS_ROOT / history.HISTORY_NAME)
        )
        block = history.probe_history_records(records, probes)
    except Exception as exc:  # noqa: BLE001 — a damaged history may not end a run
        print(f"event=race_history status=failed reason={exc}")
        block = {}
    return {"window": history.HISTORY_WINDOW, "probes": block}


def _record_history(
    payload: dict,
    previous: Sequence[Mapping[str, Any]] = (),
    history_out: Path | None = None,
) -> None:
    """Append this run locally, then publish the merged artifact (best-effort)."""
    try:
        history.append_run(
            history.run_record(
                run_id=payload["run_id"],
                profile=payload["profile"],
                duration_s=payload["duration_s"],
                outcome=payload["outcome"],
                skipped=payload["skipped_hypotheses"],
                findings=payload["findings"],
            ),
            RESULTS_ROOT / history.HISTORY_NAME,
        )
    except Exception as exc:  # noqa: BLE001 — history is evidence, not a gate
        print(f"event=race_history status=failed reason={exc}")
    if history_out is None:
        return
    try:
        merged = history.merge_runs(
            previous, history.read_runs(RESULTS_ROOT / history.HISTORY_NAME)
        )
        history.write_artifact(history_out, merged)
        print(f"event=race_history status=merged runs={len(merged)} out={history_out}")
    except Exception as exc:  # noqa: BLE001 — a lost artifact is not a verdict
        print(f"event=race_history status=artifact_failed reason={exc}")


def _push_metrics(payload: dict) -> None:
    """Push the exposition if `RACE_PUSHGATEWAY_URL` is set (TASK-0341)."""
    try:
        metrics.push(payload)
    except Exception as exc:  # noqa: BLE001 — metrics never change a verdict
        print(f"event=race_metrics status=failed reason={exc}")


def run_context() -> dict[str, str]:
    """Build identity for the issue body: CI first, git as the local fallback."""

    def _git(*args: str) -> str:
        try:
            result = subprocess.run(  # noqa: S603 — fixed argv, no shell
                ["git", "-c", "safe.directory=*", *args],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            return result.stdout.strip()
        except Exception:  # noqa: BLE001 — context is cosmetic, never fatal
            return ""

    return {
        "branch": os.environ.get("CI_COMMIT_REF_NAME") or _git("branch", "--show-current"),
        "commit": os.environ.get("CI_COMMIT_SHA") or _git("rev-parse", "HEAD"),
        "pipeline_id": os.environ.get("CI_PIPELINE_ID", ""),
        "job_url": os.environ.get("CI_JOB_URL", ""),
    }


def _app_log() -> Path | None:
    raw = os.environ.get("RACE_APP_LOG", "").strip()
    if raw:
        path = Path(raw)
        return path if path.is_file() else None
    default = RACE_ROOT / "results" / "app-hunt.log"
    return default if default.is_file() else None


def _notify(payload: dict, run_dir: Path | None) -> None:
    """Best-effort by contract: the verdict is the oracle's, the exit code is
    the gate's — a messenger or tracker problem may not touch either."""
    try:
        notify_report(payload, run_dir=run_dir, app_log=_app_log())
    except Exception as exc:  # noqa: BLE001 — deliberately never fatal
        print(f"event=race_notify failed reason={exc}")


def notify_only(run_dir: Path) -> int:
    """Send the notification for an already-written run (CI runs this after
    the app logs are captured, so the issue can carry them)."""
    findings_path = run_dir / "findings.json"
    if not findings_path.is_file():
        print(f"event=race_notify skipped run_dir={run_dir} reason=no_findings")
        return 0
    payload = json.loads(findings_path.read_text(encoding="utf-8"))
    _notify(payload, run_dir)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Race-hunting contour executor (SPEC-0036)")
    parser.add_argument("--profile", default=None, choices=sorted(PROFILE_CLASSES))
    parser.add_argument("--area", default=None)
    parser.add_argument("--only", default=None)
    parser.add_argument("--report", action="store_true", help="write findings.json under results/")
    parser.add_argument(
        "--notify",
        action="store_true",
        help="send confirmed findings and env failures to Telegram (best-effort)",
    )
    parser.add_argument(
        "--notify-run",
        metavar="RUN_DIR",
        default=None,
        help="notify about an existing run directory (after app logs are collected)",
    )
    parser.add_argument(
        "--history-in",
        default=None,
        help="previous portable history (a GitLab artifact from the last run)",
    )
    parser.add_argument(
        "--history-out",
        default=None,
        help="write the merged portable history here, to be uploaded as an artifact",
    )
    args = parser.parse_args(argv)
    if args.notify_run:
        return notify_only(Path(args.notify_run))
    if not args.profile:
        parser.error("--profile is required unless --notify-run is given")
    return asyncio.run(
        run(
            args.profile,
            args.area,
            args.only,
            args.notify,
            Path(args.history_in) if args.history_in else None,
            Path(args.history_out) if args.history_out else None,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
