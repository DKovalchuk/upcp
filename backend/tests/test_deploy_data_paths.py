"""Deploy data-path contract — TASK-0183.

Compose data binds resolve on the HOST docker daemon. Deploy jobs clone a
fresh checkout into the runner build directory, so a relative path
(``./data/postgres-stage``) points INSIDE that checkout and every deploy
re-initialises the database (stage/dev wiped 2026-11-06, dev again
2026-11-07). Deploy jobs must therefore use an absolute durable host path.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_CI = yaml.safe_load((_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8"))
_DEPLOY_JOBS = ("deploy:dev", "deploy:stage")
_DATA_VARS = ("UPCP_DATA_POSTGRES", "UPCP_DATA_REDIS")
_DATA_ROOT = "/var/lib/upcp/data"


def _job(name: str) -> dict:
    return _CI[name]


def test_deploy_jobs_use_absolute_host_data_paths() -> None:
    """AC1: every deploy job pins data dirs under the durable host root."""
    problems: list[str] = []
    for job_name in _DEPLOY_JOBS:
        variables = _job(job_name).get("variables", {})
        for var in _DATA_VARS:
            value = str(variables.get(var, ""))
            if not value.startswith("/"):
                problems.append(f"{job_name}.{var}={value!r}: not absolute")
            elif value.startswith("/builds"):
                problems.append(f"{job_name}.{var}={value!r}: inside the runner build dir")
            elif not value.startswith(f"{_DATA_ROOT}/"):
                problems.append(f"{job_name}.{var}={value!r}: outside {_DATA_ROOT}")
    assert not problems, problems


def test_deploy_jobs_guard_against_build_dir_paths() -> None:
    """AC2: a pre-flight check fails the job before `up -d` recreates the DB."""
    for job_name in _DEPLOY_JOBS:
        script = "\n".join(str(line) for line in _job(job_name)["script"])
        guard = script.find("UPCP_DATA_POSTGRES")
        up = script.find("up -d")
        assert guard != -1, f"{job_name}: no data-path guard in the script"
        assert up != -1 and guard < up, f"{job_name}: guard must run before `up -d`"
        assert "/builds" in script, f"{job_name}: guard must reject /builds paths"


def test_compose_keeps_local_relative_defaults() -> None:
    """AC3: local `docker compose up` in the repo still uses ./data/*."""
    compose = (_ROOT / "docker-compose.stage.yml").read_text(encoding="utf-8")
    assert "${UPCP_DATA_POSTGRES:-./data/postgres-stage}" in compose
    assert "${UPCP_DATA_REDIS:-./data/redis-stage}" in compose


def test_data_root_is_documented() -> None:
    """AC6: operators can find the canonical path and the migration recipe."""
    doc = (_ROOT / "docs" / "11-docker-and-ports.md").read_text(encoding="utf-8")
    assert _DATA_ROOT in doc, "canonical data root missing from docs/11"
    assert "UPCP_DATA_POSTGRES" in doc
