"""Red frame for SPEC-0036 — contracts the race-hunting contour must expose.

Each test names the artifact an implementation task (TASK-0219…0223) must
create. They are red until those artifacts exist; they are the design-time
evidence for the feature Design Gate, not a behavioural test of the contour.

Run from the repo root: `python -m pytest tests/race -q`
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))
REPO_ROOT = Path(__file__).resolve().parents[2]
# The repo root must precede `backend` on sys.path: `backend/tests/__init__.py`
# makes the top-level name `tests` resolve to the backend suite, and then
# `tests.quality_gate` below cannot be imported (same collision that forces
# `race.*` instead of `tests.race`).
sys.path.insert(0, str(REPO_ROOT))

RACE_DIR = REPO_ROOT / "tests" / "race"


def test_runner_exposes_smoke_and_nightly_profiles() -> None:
    """TASK-0219: one executor serves the gate smoke subset and the night run."""
    runner = RACE_DIR / "runner.py"
    assert runner.exists(), "missing tests/race/runner.py (TASK-0219)"
    text = runner.read_text(encoding="utf-8")
    for token in ("--profile", "smoke", "nightly", "--report"):
        assert token in text, f"runner.py does not expose {token!r}"


def test_oracle_registry_covers_visibility_uniqueness_and_claim() -> None:
    """TASK-0219/0220/0298: verdicts come from code oracles, never from the model."""
    oracles = RACE_DIR / "oracles.py"
    assert oracles.exists(), "missing tests/race/oracles.py (TASK-0219)"
    from race.oracles import ORACLES

    for name in ("O1", "O4", "O5", "O6"):
        assert name in ORACLES, f"oracle {name} is not registered"


def test_the_persistence_probe_is_wired_end_to_end() -> None:
    """TASK-0298: the phantom-success probe must run and tag its observations."""
    hypotheses = (RACE_DIR / "hypotheses" / "delivery.yaml").read_text(encoding="utf-8")
    assert "delivery-t1-project-persisted" in hypotheses
    assert "oracle: O6" in hypotheses

    scenario = RACE_DIR / "scenarios" / "delivery_t1_project_persisted.py"
    assert scenario.is_file(), "missing the read-back scenario"
    body = scenario.read_text(encoding="utf-8")
    assert 'check="write"' in body and 'check="readback"' in body, (
        "O6 refuses to guess: the probe must tag the write and the read-back"
    )


def test_delivery_hypotheses_are_declared_as_versioned_knowledge() -> None:
    """TASK-0219/0220: hypotheses live in YAML, reviewable in git."""
    hypotheses = RACE_DIR / "hypotheses" / "delivery.yaml"
    assert hypotheses.exists(), "missing tests/race/hypotheses/delivery.yaml"
    text = hypotheses.read_text(encoding="utf-8")
    for class_id in ("T1", "T4", "T6"):
        assert f"class: {class_id}" in text, f"hypothesis class {class_id} is not declared"


def test_race_marker_is_registered_in_pytest() -> None:
    """TASK-0219: probes must be selectable without running the whole suite."""
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"race:' in pyproject or "'race:" in pyproject, "pytest marker 'race' is not registered"


def test_every_hypothesis_names_a_registered_oracle_and_an_existing_scenario() -> None:
    """The taxonomy is only real if the YAML agrees with the code (TASK-0299+).

    A typo in `oracle:` or `scenario:` would turn a probe into a crash or an
    `env`; it must fail here instead.
    """
    from race.oracles import ORACLES
    from race.runner import load_hypotheses

    hypotheses = load_hypotheses()
    assert hypotheses, "no hypotheses loaded"
    for hypothesis in hypotheses:
        assert hypothesis.oracle in ORACLES, (
            f"{hypothesis.id} names oracle {hypothesis.oracle!r}, which is not registered"
        )
        scenario = RACE_DIR / "scenarios" / f"{hypothesis.scenario}.py"
        assert scenario.is_file(), f"{hypothesis.id} points at missing {scenario.name}"


def test_the_lost_update_probe_is_wired_end_to_end() -> None:
    """TASK-0273: T2/O2 — an accepted PATCH must survive a concurrent one.

    The probe patches a different field per worker, so a lost update shows up
    as a field that reverted to an older value. O2 needs the payloads: codes
    alone cannot tell "accepted" from "visible".
    """
    from race.oracles import ORACLES

    assert "O2" in ORACLES, "O2 is not registered"
    hypotheses = (RACE_DIR / "hypotheses" / "delivery.yaml").read_text(encoding="utf-8")
    assert "delivery-t2-project-lost-update" in hypotheses
    assert "class: T2" in hypotheses and "oracle: O2" in hypotheses

    scenario = RACE_DIR / "scenarios" / "delivery_t2_lost_update.py"
    assert scenario.is_file(), "missing the lost-update scenario"
    body = scenario.read_text(encoding="utf-8")
    assert 'check="write"' in body and 'check="readback"' in body, (
        "O2 compares values: the probe must tag both the writes and the read-back"
    )
    assert "payload=" in body, "the probe must send what it wrote, not just the status"


def test_the_write_skew_probe_is_wired_end_to_end() -> None:
    """TASK-0274: T3/O3 — claim and cancel must not both land.

    The invariant is visible over HTTP: an active claim means `claimed`. The
    scenario needs both a user token (PATCH) and an agent token (claim), and
    O3 needs the task and its claims as separate read-backs.
    """
    from race.oracles import ORACLES

    assert "O3" in ORACLES, "O3 is not registered"
    hypotheses = (RACE_DIR / "hypotheses" / "delivery.yaml").read_text(encoding="utf-8")
    assert "delivery-t3-claim-vs-cancel" in hypotheses
    assert "class: T3" in hypotheses and "oracle: O3" in hypotheses

    scenario = RACE_DIR / "scenarios" / "delivery_t3_claim_vs_cancel.py"
    assert scenario.is_file(), "missing the write-skew scenario"
    body = scenario.read_text(encoding="utf-8")
    assert "/claims" in body, "O3 needs the claims read-back, not just the status"
    assert "agent_headers" in body, "the claim half must use the agent surface"


def test_the_taxonomy_document_exists_and_names_the_implemented_oracles() -> None:
    """Draft knowledge must live in the repo, not in a stash (TASK-0299 follow-up)."""
    taxonomy = REPO_ROOT / "docs" / "ops" / "race-taxonomy.md"
    assert taxonomy.is_file(), "docs/ops/race-taxonomy.md is missing"
    text = taxonomy.read_text(encoding="utf-8")
    for oracle in ("O1", "O4", "O5", "O6"):
        assert f"| {oracle} |" in text, f"taxonomy does not describe {oracle}"
    for klass in ("T1", "T2", "T6", "T15"):
        assert f"| {klass} |" in text, f"taxonomy does not describe {klass}"


def test_the_double_submit_probe_fills_the_t5_slot() -> None:
    """TASK-0272: T5 is in the smoke profile since day one but had no probe.

    The contract is "one effect, one object" on a key the server derives
    itself (component slug from name), because UPCP has no Idempotency-Key.
    """
    hypotheses = (RACE_DIR / "hypotheses" / "delivery.yaml").read_text(encoding="utf-8")
    assert "delivery-t5-component-double-submit" in hypotheses
    assert "class: T5" in hypotheses and "oracle: O4" in hypotheses
    scenario = RACE_DIR / "scenarios" / "delivery_t5_component_double_submit.py"
    assert scenario.is_file(), "missing the double-submit scenario"


def test_identity_probes_are_wired() -> None:
    """SPEC-0040/TASK-0280: the identity area must have its two chains.

    `agent → token` guards the gate-3296 class (404 right after create) and
    `token → use` guards TASK-0143 (the row is invisible to the auth path
    until committed). Both judge with the existing O1; no new oracle.
    """
    hypotheses = RACE_DIR / "hypotheses" / "identity.yaml"
    assert hypotheses.is_file(), "missing tests/race/hypotheses/identity.yaml"
    text = hypotheses.read_text(encoding="utf-8")
    for probe in ("identity-t1-agent-then-token", "identity-t1-token-then-use"):
        assert probe in text, f"hypothesis {probe} is not declared"
    assert "class: T1" in text and "oracle: O1" in text

    # TASK-0281: the unique-name race lives in the same file, judged by O4.
    assert "identity-t4-agent-name" in text
    assert "class: T4" in text and "oracle: O4" in text

    for scenario in (
        "identity_t1_agent_then_token",
        "identity_t1_token_then_use",
        "identity_t4_agent_name",
    ):
        path = RACE_DIR / "scenarios" / f"{scenario}.py"
        assert path.is_file(), f"missing scenario {path.name}"


def test_the_cleanup_job_retains_race_artifacts_for_30_days() -> None:
    """SPEC-0036 §9 promised retention through `maintenance:cleanup` (TASK-0340).

    The artifacts live in the job's build dir and are gitignored, so nothing
    else on the runner host ever removes them; without this step the promise
    is only a sentence in a spec. The step must spare `history.jsonl`
    (TASK-0341): it is the durable register the trend is read from, and it is
    older than 30 days by definition of being long-lived.
    """
    ci = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    start = ci.index("maintenance:cleanup:")
    job = ci[start : ci.index("\nrace:hunt:", start)]
    assert "tests/race/results" in job, "cleanup job does not mention tests/race/results"
    assert "-mtime +30" in job, "cleanup job does not age out race artifacts"
    assert "! -name history.jsonl" in job, "cleanup job would delete the durable run history"


def test_the_promotion_criterion_is_written_down() -> None:
    """Smoke gates merges, so promotion needs a rule, not a mood (TASK-0340).

    The gap after TASK-0273/0274: `race:hunting.md` said "a separate decision"
    without saying on what evidence.
    """
    doc = (REPO_ROOT / "docs" / "ops" / "race-hunting.md").read_text(encoding="utf-8")
    section = doc[doc.index("## 6. Промоушен") : doc.index("## 7. Где и когда запускается")]
    assert "10 прогонов подряд" in section, "promotion criterion has no clean-run threshold"
    assert "clean" in section and "nightly" in section, (
        "the criterion must say which profile proves the probe stable"
    )


def test_the_order_of_states_probe_is_wired_end_to_end() -> None:
    """TASK-0342: T8/O7 — `complete` must not land on top of a cancel.

    The quality context had no probe. `POST /tasks/{id}/complete` writes the
    status directly, while `PATCH` goes through the SPEC-0041 compare-and-set;
    O7 needs each write to say which target it aimed at, plus one read-back.
    """
    from race.oracles import ORACLES

    assert "O7" in ORACLES, "O7 is not registered"
    hypotheses = (RACE_DIR / "hypotheses" / "quality.yaml").read_text(encoding="utf-8")
    assert "quality-t8-complete-vs-cancel" in hypotheses
    assert "class: T8" in hypotheses and "oracle: O7" in hypotheses

    scenario = RACE_DIR / "scenarios" / "quality_t8_complete_vs_cancel.py"
    assert scenario.is_file(), "missing the order-of-states scenario"
    body = scenario.read_text(encoding="utf-8")
    assert 'check="write"' in body and 'check="readback"' in body, (
        "O7 compares the accepted target with the read-back row"
    )
    assert "/complete" in body and '"status": "needs_clarification"' in body, (
        "the probe must run both exclusive targets"
    )


def test_the_structure_probe_is_wired_end_to_end() -> None:
    """TASK-0343: the structure context's first probe (`structure-t4-module-slug`).

    Module slugs are unique per component; the probe has to create a component
    first and then race N creates of the same module slug, judged by O4.
    """
    hypotheses = (RACE_DIR / "hypotheses" / "structure.yaml").read_text(encoding="utf-8")
    assert "structure-t4-module-slug" in hypotheses
    assert "class: T4" in hypotheses and "oracle: O4" in hypotheses

    scenario = RACE_DIR / "scenarios" / "structure_t4_modules.py"
    assert scenario.is_file(), "missing the module-slug scenario"
    body = scenario.read_text(encoding="utf-8")
    assert "/modules" in body and "Barrier(" in body, (
        "the probe must fire the module creates together, not one by one"
    )
    assert "components" in body, "a module needs its component seeded first"


def test_the_hunt_ships_metrics_to_a_scraped_gateway() -> None:
    """TASK-0344: metrics without a scraper are a no-op with extra steps.

    The hunt pushes to the dev pushgateway; `prometheus-dev.yml` must keep
    scraping it with `honor_labels` so the pushed `job`/`profile` labels win
    over the scrape identity.
    """
    ci = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    job = ci[ci.index("race:hunt:") :]  # race:hunt is the last job in the file
    assert "--from-report" in job, "the hunt does not ship its metrics anywhere"
    assert "--network upcp-dev_default" in job, (
        "the pusher container must be on the dev network; the gateway is not reachable from the stand"
    )
    assert "docker network connect upcp-dev_default" not in job, (
        "the JOB container must stay on the stand's network: the dev contour also "
        "defines a host named `app`, and joining it pointed http://app:8080 at the "
        "wrong database (TASK-0346: 401 on every login)"
    )

    prometheus = (REPO_ROOT / "observability" / "prometheus-dev.yml").read_text(encoding="utf-8")
    assert "upcp-pushgateway" in prometheus, "dev Prometheus does not scrape the gateway"
    assert "honor_labels: true" in prometheus, (
        "without honor_labels the pushed job/profile labels are overwritten"
    )


def test_the_hunt_carries_history_between_runners() -> None:
    """TASK-0345: `history.jsonl` only knows this machine; the artifact travels.

    The job must fetch the previous artifact, feed it as `--history-in`, publish
    the merged file as `--history-out`, and print the coverage map so the gaps
    are visible in the nightly trace instead of living in someone's head.
    """
    ci = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    job = ci[ci.index("race:hunt:") :]  # race:hunt is the last job in the file
    assert "--history-in" in job, "the hunt ignores the history of other runners"
    assert "--history-out race-history.json" in job, "the hunt publishes no portable history"
    assert "race-history.json" in job.split("artifacts:")[-1], (
        "the merged history is not uploaded as an artifact"
    )
    assert "tests/race/coverage.py" in job, "the nightly trace does not show the coverage map"


def test_quality_gate_aggregates_the_race_suite() -> None:
    """TASK-0223: the gate report must see the race suite like the other three."""
    from tests.quality_gate import aggregate

    assert hasattr(aggregate, "SUITES"), "aggregate.py does not declare SUITES (TASK-0223)"
    assert "race" in aggregate.SUITES, "race suite is not part of the quality report"
    assert "race" in inspect.getsource(aggregate.build_report), (
        "build_report does not wire the race suite into the report"
    )
