"""Contract of the mutation canary (TASK-0299).

The canary is the only thing that distinguishes "green" from "blind": it
plants a known defect and requires a finding. Mutation is anchored, so a
refactored handler fails loudly instead of silently mutating nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import canary, notify  # noqa: E402

SERVICE = (
    "    def create(self, *, name, slug=None):\n"
    "        final_slug = slug or name\n"
    '        with conflict_on_unique(self._session, f"slug \'{final_slug}\' already exists"):\n'
    "            self._session.flush()\n"
    "        return project\n"
)


def _service(tmp_path: Path, body: str = SERVICE) -> Path:
    path = tmp_path / "service.py"
    path.write_text(body, encoding="utf-8")
    return path


def _run(tmp_path: Path, *, verdict: str, outcome: str = "ran", name: str = "run") -> Path:
    run_dir = tmp_path / name
    run_dir.mkdir()
    (run_dir / "findings.json").write_text(
        json.dumps({"outcome": outcome, "findings": [{"verdict": verdict}]}), encoding="utf-8"
    )
    return run_dir


def test_the_mutation_replaces_the_guard_with_a_delete(tmp_path: Path) -> None:
    path = _service(tmp_path)

    assert canary.mutate(path) is True

    text = path.read_text(encoding="utf-8")
    assert "self._session.delete(project)" in text
    assert "conflict_on_unique" not in text


def test_a_moved_anchor_fails_loudly(tmp_path: Path) -> None:
    path = tmp_path / "service.py"
    path.write_text("def create():\n    return 1\n", encoding="utf-8")

    assert canary.mutate(path) is False
    assert canary.main(["mutate", str(path)]) == 2


def test_the_cli_applies_the_mutation(tmp_path: Path, capsys) -> None:
    path = _service(tmp_path)

    assert canary.main(["mutate", str(path)]) == 0
    assert "mutation applied" in capsys.readouterr().out


def test_verify_passes_a_clean_honest_run(tmp_path: Path) -> None:
    ok, detail = canary.verify(_run(tmp_path, verdict="clean"), "clean")
    assert ok, detail


def test_verify_rejects_a_stuck_red_probe(tmp_path: Path) -> None:
    ok, detail = canary.verify(_run(tmp_path, verdict="probabilistic bug"), "clean")
    assert not ok
    assert "stuck red" in detail


def test_verify_passes_a_caught_mutant(tmp_path: Path) -> None:
    ok, detail = canary.verify(_run(tmp_path, verdict="bug"), "bug")
    assert ok, detail


def test_verify_rejects_a_blind_contour(tmp_path: Path) -> None:
    ok, detail = canary.verify(_run(tmp_path, verdict="clean"), "bug")
    assert not ok
    assert "blind" in detail


def test_verify_rejects_a_weak_catch(tmp_path: Path) -> None:
    ok, detail = canary.verify(_run(tmp_path, verdict="probabilistic bug"), "bug")
    assert not ok, "a probabilistic catch means the probe barely sees the mutant"


def test_verify_rejects_a_missing_report(tmp_path: Path) -> None:
    ok, detail = canary.verify(tmp_path / "nothing", "bug")
    assert not ok
    assert "did not run" in detail


def test_verify_rejects_a_report_without_findings(tmp_path: Path) -> None:
    run_dir = tmp_path / "empty"
    run_dir.mkdir()
    (run_dir / "findings.json").write_text(json.dumps({"outcome": "ran", "findings": []}))
    ok, detail = canary.verify(run_dir, "clean")
    assert not ok
    assert "did not run" in detail


def test_a_failed_canary_notifies_the_owner(tmp_path: Path, monkeypatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(notify, "send_message", lambda text: (sent.append(text), "sent")[1])
    run_dir = _run(tmp_path, verdict="clean")

    assert canary.main(["verify", str(run_dir), "--expect", "bug", "--notify"]) == 1

    assert sent and "не сработала" in sent[0]


def test_a_green_canary_stays_silent(tmp_path: Path, monkeypatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(notify, "send_message", lambda text: (sent.append(text), "sent")[1])

    assert canary.main(["verify", str(_run(tmp_path, verdict="bug")), "--expect", "bug"]) == 0

    assert not sent
