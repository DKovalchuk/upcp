"""Weekly mutation canary for the race contour (TASK-0299).

A green night and a blind contour look identical: if a scenario stops
reaching its check, the oracle looks elsewhere, or the probe quietly turns
`env`, nothing turns red. The canary proves sensitivity the same way the
manual calibrations did (TASK-0219, TASK-0298) — plant a known defect and
require a finding.

`mutate` patches by anchor, not by shipping a copy of the file: if `create`
is refactored the anchor disappears and the canary fails loudly with "update
the mutant", instead of silently mutating nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# The guard and the return of ProjectService.create: replacing them with
# flush + delete keeps the 201 body valid while no row survives.
ANCHOR = (
    '        with conflict_on_unique(self._session, f"slug \'{final_slug}\' already exists"):\n'
    "            self._session.flush()\n"
    "        return project"
)
MUTANT = (
    "        self._session.flush()\n"
    "        # MUTANT (TASK-0299 canary): 2xx without a persisted row.\n"
    "        self._session.delete(project)\n"
    "        self._session.flush()\n"
    "        return project"
)


def mutate(path: Path) -> bool:
    """Patch ``path`` in place; return False when the anchor is gone."""
    text = path.read_text(encoding="utf-8")
    if ANCHOR not in text:
        return False
    path.write_text(text.replace(ANCHOR, MUTANT, 1), encoding="utf-8")
    return True


def verify(run_dir: Path, expect: str) -> tuple[bool, str]:
    """Judge a canary run: `clean` on the honest build, `bug` on the mutant."""
    findings_path = run_dir / "findings.json"
    if not findings_path.is_file():
        return False, f"no findings.json in {run_dir} — the probe did not run"
    report = json.loads(findings_path.read_text(encoding="utf-8"))
    findings = report.get("findings") or []
    verdicts = [str(f.get("verdict")) for f in findings]
    if not findings:
        return False, "the probe produced no finding record at all — it did not run"
    if expect == "clean":
        if report.get("outcome") != "ran":
            return False, f"run outcome is {report.get('outcome')!r}, not 'ran'"
        bad = [v for v in verdicts if v != "clean"]
        if bad:
            return False, f"honest build is not clean: {bad} (the probe is stuck red)"
        return True, "honest build: probe is green"
    if "bug" not in verdicts:
        return False, (
            f"mutant was not caught: verdicts {verdicts} (the contour has gone blind)"
        )
    return True, "mutant: probe is red (bug) — the contour still sees this class"


def _notify_failure(detail: str) -> None:
    try:
        from race import notify  # imported late: no HTTP client when unused

        text = (
            "🔇 <b>Канарейка контура гонок не сработала</b>\n\n"
            f"{detail}\n\n"
            "Это значит, что контур мог ослепнуть: проба перестала видеть класс, "
            "который обязана ловить. Разбор — <code>docs/ops/race-hunting.md</code> §9."
        )
        status = notify.send_message(text)
        print(f"event=race_canary notify={status}")
    except Exception as exc:  # noqa: BLE001 — the verdict is the exit code, not the messenger
        print(f"event=race_canary notify=failed reason={exc}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Race contour mutation canary (SPEC-0036)")
    sub = parser.add_subparsers(dest="command", required=True)

    mutate_cmd = sub.add_parser("mutate", help="plant the 2xx-without-row defect")
    mutate_cmd.add_argument("path", type=Path, help="service.py to patch in place")

    verify_cmd = sub.add_parser("verify", help="judge a canary run directory")
    verify_cmd.add_argument("run_dir", type=Path)
    verify_cmd.add_argument("--expect", choices=("clean", "bug"), required=True)
    verify_cmd.add_argument(
        "--notify", action="store_true", help="tell the owner when the canary fails"
    )

    args = parser.parse_args(argv)
    if args.command == "mutate":
        if not mutate(args.path):
            print(
                "ERROR: mutation anchor not found in "
                f"{args.path} — ProjectService.create changed; update tests/race/canary.py",
                file=sys.stderr,
            )
            return 2
        print(f"mutation applied: {args.path} now answers 2xx without a persisted row")
        return 0

    ok, detail = verify(args.run_dir, args.expect)
    print(f"canary[{args.expect}]: {detail}")
    if not ok:
        if args.notify:
            _notify_failure(detail)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
