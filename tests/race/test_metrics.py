"""Prometheus exposition and the opt-in pushgateway push (TASK-0341).

The contour already writes a verdict; metrics exist so a trend is visible
without opening artifacts by hand. Two hard rules: without
``RACE_PUSHGATEWAY_URL`` the module is a pure no-op, and a metrics failure
may never change the verdict, the report or the exit code.
"""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path
from urllib.request import Request

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import metrics  # noqa: E402


def _payload(**over) -> dict:
    payload = {
        "run_id": "20261204T161530Z-smoke",
        "profile": "smoke",
        "duration_s": 12.5,
        "outcome": "ran",
        "skipped_hypotheses": [],
        "findings": [
            {"probe": "p1", "class": "T1", "verdict": "clean", "reproducibility": "0/5"},
            {"probe": "p2", "class": "T4", "verdict": "bug", "reproducibility": "5/5"},
            {"probe": "p3", "class": "T4", "verdict": "bug", "reproducibility": "4/5"},
        ],
    }
    payload.update(over)
    return payload


def _series(text: str) -> dict[tuple[str, tuple[str, ...]], float]:
    """Parse exposition into {(name, sorted label pairs): value}."""
    series: dict[tuple[str, tuple[str, ...]], float] = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        name, _, rest = line.partition("{")
        if rest:
            labels, _, value = rest.rpartition("}")
        else:
            name, _, value = line.partition(" ")
            labels = ""
        pairs = tuple(sorted(part.strip() for part in labels.split(",") if part.strip()))
        series[(name.strip(), pairs)] = float(value.strip())
    return series


def test_the_duration_of_the_run_is_exported() -> None:
    data = _series(metrics.render(_payload()))

    assert data[("upcp_race_run_duration_seconds", ('outcome="ran"', 'profile="smoke"'))] == 12.5


def test_every_probe_verdict_is_counted_by_class() -> None:
    data = _series(metrics.render(_payload()))

    assert data[("upcp_race_probe_verdicts_total", ('class="T1"', 'verdict="clean"'))] == 1
    assert data[("upcp_race_probe_verdicts_total", ('class="T4"', 'verdict="bug"'))] == 2


def test_only_confirmed_verdicts_count_as_findings() -> None:
    data = _series(metrics.render(_payload()))

    assert data[("upcp_race_findings_total", ('class="T4"', 'verdict="bug"'))] == 2
    assert ("upcp_race_findings_total", ('class="T1"', 'verdict="clean"')) not in data, (
        "a clean probe is not a finding"
    )


def test_a_clean_run_exports_no_findings_series() -> None:
    payload = _payload(findings=[{"probe": "p1", "class": "T1", "verdict": "clean"}])

    text = metrics.render(payload)

    assert "upcp_race_findings_total" in text, "the HELP line stays for discoverability"
    assert not _series(text).keys() & {
        ("upcp_race_findings_total", ('class="T1"', 'verdict="clean"'))
    }
    assert _series(text)[("upcp_race_probe_verdicts_total", ('class="T1"', 'verdict="clean"'))] == 1


def test_the_exposition_declares_help_and_type_for_every_metric() -> None:
    text = metrics.render(_payload())

    for name in (
        "upcp_race_run_duration_seconds",
        "upcp_race_probe_verdicts_total",
        "upcp_race_findings_total",
    ):
        assert f"# HELP {name} " in text
        assert f"# TYPE {name} " in text


def test_label_values_are_escaped() -> None:
    payload = _payload(findings=[{"probe": "p1", "class": 'T"1\\', "verdict": "clean"}])

    assert 'class="T\\"1\\\\"' in metrics.render(payload)


def test_a_run_without_probes_renders_without_probe_series() -> None:
    text = metrics.render(_payload(findings=[]))

    probe_lines = [
        line for line in text.splitlines() if line.startswith("upcp_race_probe_verdicts_total{")
    ]
    assert not probe_lines


def test_without_a_pushgateway_url_the_push_is_a_no_op(monkeypatch) -> None:
    monkeypatch.delenv("RACE_PUSHGATEWAY_URL", raising=False)
    calls: list[object] = []
    monkeypatch.setattr(metrics, "urlopen", lambda *a, **k: calls.append(a))

    assert metrics.push(_payload()) is False
    assert calls == [], "no URL means no network call at all"


def test_the_push_posts_to_a_job_named_after_the_profile(monkeypatch) -> None:
    monkeypatch.setenv("RACE_PUSHGATEWAY_URL", "http://pushgateway.local:9091/")
    seen: dict[str, object] = {}

    def fake_urlopen(request: Request, timeout=None):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["body"] = request.data.decode("utf-8")
        seen["content_type"] = request.get_header("Content-type")

        class _Response:
            status = 202

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        return _Response()

    monkeypatch.setattr(metrics, "urlopen", fake_urlopen)

    assert metrics.push(_payload()) is True
    assert seen["url"] == "http://pushgateway.local:9091/metrics/job/upcp_race_smoke"
    assert seen["method"] == "POST"
    assert 'upcp_race_run_duration_seconds{profile="smoke",outcome="ran"} 12.5' in seen["body"]
    assert str(seen["content_type"]).startswith("text/plain")


def test_a_network_error_is_reported_not_raised(monkeypatch, capsys) -> None:
    monkeypatch.setenv("RACE_PUSHGATEWAY_URL", "http://pushgateway.local:9091")

    def boom(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(metrics, "urlopen", boom)

    assert metrics.push(_payload()) is False
    assert "race_metrics" in capsys.readouterr().out


def test_a_bad_url_or_http_error_is_reported_not_raised(monkeypatch) -> None:
    monkeypatch.setenv("RACE_PUSHGATEWAY_URL", "not-a-url")

    def bad_url(*args, **kwargs):
        raise ValueError("unknown url type")

    monkeypatch.setattr(metrics, "urlopen", bad_url)
    assert metrics.push(_payload()) is False

    def http_error(*args, **kwargs):
        raise urllib.error.HTTPError("http://x", 500, "boom", None, None)

    monkeypatch.setattr(metrics, "urlopen", http_error)
    assert metrics.push(_payload()) is False


def test_cli_pushes_the_report_and_skips_without_a_url(tmp_path: Path) -> None:
    """TASK-0346: the push reads the run report, so the job itself never leaves."""
    report = tmp_path / "findings.json"
    report.write_text(
        json.dumps(
            {
                "run_id": "20261204T210000Z-nightly",
                "profile": "nightly",
                "duration_s": 1.0,
                "outcome": "ran",
                "findings": [{"class": "T1", "verdict": "clean"}],
            }
        ),
        encoding="utf-8",
    )
    assert metrics.main(["--from-report", str(report), "--url", ""]) == 0
