"""Transport contracts for the perf pipeline (SPEC-0035 live fixes).

RED PHASE: `docker_net.pick_container_id` is absent and the CI history URL
points at the default branch (`main`) instead of the pipeline branch — both
were observed live on pipeline 676 / job 5569.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.performance import docker_net  # noqa: E402


def test_pick_container_id_matches_the_inspected_hostname():
    inspected = [
        {"Id": "aaa", "Config": {"Hostname": "runner-1-build"}},
        {"Id": "bbb", "Config": {"Hostname": "runner-2-predefined"}},
    ]
    assert docker_net.pick_container_id(inspected, "runner-2-predefined") == "bbb"
    assert docker_net.pick_container_id(inspected, "missing") is None
    assert docker_net.pick_container_id([], "anything") is None


def test_history_url_follows_the_pipeline_branch_not_the_default_branch():
    ci = yaml.safe_load((REPO_ROOT / ".gitlab-ci.yml").read_text())
    url = ci["perf:verdict"]["variables"]["HISTORY_URL"]
    assert "CI_COMMIT_BRANCH" in url, "history must come from the pipeline branch"
    assert "CI_DEFAULT_BRANCH" not in url, "default branch is main — history lives on develop"


def test_deploy_dev_layers_the_dev_overlay_and_publishes_the_pushgateway_port():
    ci = yaml.safe_load((REPO_ROOT / ".gitlab-ci.yml").read_text())
    deploy = ci["deploy:dev"]
    script = "\n".join(deploy.get("script") or [])
    assert "docker-compose.dev.yml" in script, "deploy:dev must use the dev overlay"
    assert deploy["variables"].get("UPCP_PORT_PUSHGATEWAY") == "39098"
