"""Prometheus exposition and the opt-in push for the race contour (TASK-0341).

The contour already decides a verdict; metrics make the trend visible without
opening `findings.json` by hand. Three series describe the last run:

* ``upcp_race_run_duration_seconds{profile,outcome}`` — wall clock of the run;
* ``upcp_race_probe_verdicts_total{verdict,class}`` — every probe verdict;
* ``upcp_race_findings_total{verdict,class}`` — only confirmed violations
  (`bug` / `probabilistic bug`), i.e. what creates an issue and exit 1.

They are exported as **gauges**: a pushgateway job keeps only the last push,
so `rate()` over them is meaningless and a `counter` that resets would be a
lie. Read them as "the state of the latest run", one job per profile.

`push` is opt-in and best-effort by contract: without `RACE_PUSHGATEWAY_URL`
it makes no network call at all, and transport trouble is reported to stdout
(`event=race_metrics status=failed`) but never changes the verdict, the report
or the exit code.
"""

from __future__ import annotations

import os
import urllib.error
from collections import Counter
from collections.abc import Mapping
from typing import Any
from urllib.request import Request, urlopen

ENV_VAR = "RACE_PUSHGATEWAY_URL"
JOB_PREFIX = "upcp_race"
TIMEOUT_S = 5.0
CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"
CONFIRMED_VERDICTS = frozenset({"bug", "probabilistic bug"})


def _escape(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _labels(pairs: Mapping[str, Any]) -> str:
    body = ",".join(f'{name}="{_escape(value)}"' for name, value in pairs.items())
    return "{" + body + "}"


def _number(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return "0"


def render(payload: Mapping[str, Any]) -> str:
    """Prometheus text exposition for one run report (`findings.json` shape)."""
    findings = [item for item in payload.get("findings") or [] if isinstance(item, Mapping)]
    verdicts: Counter[tuple[str, str]] = Counter(
        (str(item.get("class") or ""), str(item.get("verdict") or "")) for item in findings
    )
    confirmed = Counter(
        {key: count for key, count in verdicts.items() if key[1] in CONFIRMED_VERDICTS}
    )
    lines = [
        "# HELP upcp_race_run_duration_seconds Wall-clock duration of the latest race run.",
        "# TYPE upcp_race_run_duration_seconds gauge",
        "upcp_race_run_duration_seconds"
        + _labels(
            {
                "profile": payload.get("profile") or "unknown",
                "outcome": payload.get("outcome") or "",
            }
        )
        + " "
        + _number(payload.get("duration_s")),
        "# HELP upcp_race_probe_verdicts_total Probe verdicts of the latest run, by class.",
        "# TYPE upcp_race_probe_verdicts_total gauge",
    ]
    for (klass, verdict), count in sorted(verdicts.items()):
        lines.append(
            "upcp_race_probe_verdicts_total"
            + _labels({"class": klass, "verdict": verdict})
            + f" {count}"
        )
    lines += [
        "# HELP upcp_race_findings_total Confirmed violations (bug / probabilistic bug) "
        "of the latest run.",
        "# TYPE upcp_race_findings_total gauge",
    ]
    for (klass, verdict), count in sorted(confirmed.items()):
        lines.append(
            "upcp_race_findings_total" + _labels({"class": klass, "verdict": verdict}) + f" {count}"
        )
    return "\n".join(lines) + "\n"


def push(payload: Mapping[str, Any], url: str | None = None) -> bool:
    """POST the exposition to `RACE_PUSHGATEWAY_URL`, job suffixed by profile.

    Returns True when the gateway accepted it, False otherwise — including the
    no-URL case. Never raises: the caller's verdict does not depend on this.
    """
    base = (url if url is not None else os.environ.get(ENV_VAR, "")).strip()
    if not base:
        return False
    profile = str(payload.get("profile") or "unknown")
    target = f"{base.rstrip('/')}/metrics/job/{JOB_PREFIX}_{profile}"
    try:
        request = Request(  # noqa: S310 — scheme comes from the operator's env
            target,
            data=render(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": CONTENT_TYPE},
        )
        with urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 — same
            status = int(getattr(response, "status", 200))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"event=race_metrics status=failed url={target} reason={exc}")
        return False
    if not 200 <= status < 300:
        print(f"event=race_metrics status=failed url={target} reason=http_{status}")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    """Push the exposition of an existing run report (TASK-0346).

    The hunt's own container must stay on the stand's network: the dev contour
    also defines a host named `app`, so joining it silently pointed the probes
    at the wrong database (401 on login). A throwaway container on the dev
    network pushes the numbers instead, using the report the run already wrote.
    """
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Push race metrics from a run report")
    parser.add_argument("--from-report", required=True, help="path to findings.json")
    parser.add_argument("--url", default=None, help="pushgateway base URL")
    args = parser.parse_args(argv)
    with open(args.from_report, encoding="utf-8") as handle:  # noqa: PTH123
        payload = json.load(handle)
    pushed = push(payload, args.url)
    print(f"event=race_metrics status={'pushed' if pushed else 'skipped'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
