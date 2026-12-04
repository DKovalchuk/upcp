"""Concurrency stress test — race conditions, deadlocks, write conflicts.

Detects:
- Double-claim race (2+ agents claim same task)
- Concurrent heartbeat updates
- Parallel project creation with unique constraints
- Simultaneous evidence uploads
- Rate limit storm behavior

The other tasks are load generators: they produce contention but no verdict,
because Locust aggregates every request into shared statistics where two
successes on one resource are indistinguishable from two successes on two
resources. ``contended_claim_group`` closes that gap (SPEC-0035 / TASK-0232):
it records one **contention group** (N concurrent claims on one fresh ``ready``
task + a post-state readback) and the oracle in
``tests/performance/concurrency_oracle.py`` judges it.

The oracle import is defensive: the compose ``locust`` service mounts only
this directory (``/locustfiles``), so the module is unavailable in the web-UI
path. Contention then still runs as load; only the recording is skipped.
"""

import json
import os
import random
import string
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from common import BASE_URL, UPCPBaseUser
from gevent import joinall, spawn
from locust import between, task

# Repo root: locustfiles -> performance -> tests -> <repo> (TASK-0232).
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from tests.performance.concurrency_oracle import SCHEMA as OBS_SCHEMA
    from tests.performance.concurrency_oracle import append_observation
except ImportError:  # pragma: no cover — compose web-UI path (see module docstring)
    OBS_SCHEMA = ""
    append_observation = None
    print("WARNING: concurrency oracle unavailable — contention groups not recorded")

try:
    GROUP_SIZE = max(2, int(os.getenv("UPCP_CONCURRENCY_GROUP_SIZE", "4")))
    GROUP_TIMEOUT_S = float(os.getenv("UPCP_CONCURRENCY_GROUP_TIMEOUT", "15"))
except ValueError:  # a typo in the env must not break the whole scenario module
    GROUP_SIZE, GROUP_TIMEOUT_S = 4, 15.0
REQUEST_TIMEOUT_S = 10


def _sfx() -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=6))


def _run_id() -> str:
    """Probe-run tag set by runner.py; a stale journal must not be judged."""
    return os.getenv("UPCP_PERF_RUN_ID", "manual")


def _claim(url: str, headers: dict[str, str]) -> tuple[int, str | None]:
    """One claim attempt over a private connection (greenlet-safe, gevent-patched).

    Deliberately not ``self.client``: FastHttpUser shares one session per
    virtual user while the group fires from sibling greenlets.
    """
    request = urllib.request.Request(
        url,
        data=b"{}",
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:
            body = response.read()
            try:
                agent_id = json.loads(body).get("agent_id")
            except ValueError:
                agent_id = None
            return response.status, agent_id
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, OSError):
        return 0, None  # undecidable (timeout/connection) — oracle classifies as env


def _claim_into(results: list, url: str, headers: dict[str, str]) -> None:
    """Greenlet body; results land in a shared list so a kill loses nothing else."""
    results.append(_claim(url, headers))


class ConcurrencyUser(UPCPBaseUser):
    """Concurrency-focused workload: stress test race conditions and locks."""

    wait_time = between(0.1, 0.5)  # Faster than normal — maximize contention

    def on_start(self) -> None:
        super().on_start()
        self.project_id = self.ensure_project()
        self._shared_task_id: str | None = None
        self._feature_id: str | None = None

    def _get_shared_task(self) -> str:
        """Get or create a shared task for concurrent claim testing."""
        if self._shared_task_id:
            return self._shared_task_id
        features = self.api_get(f"/api/v1/projects/{self.project_id}/features")
        feat_list = features if isinstance(features, list) else []
        if not feat_list:
            data = self.api_post(
                f"/api/v1/projects/{self.project_id}/features",
                json={"name": f"Concurrency Feature {_sfx()}"},
            )
            if data:
                feat_list = [data]
        if feat_list:
            data = self.api_post(
                f"/api/v1/features/{feat_list[0]['id']}/tasks",
                json={"title": f"Shared Task {_sfx()}", "status": "backlog"},
            )
            if data:
                self._shared_task_id = data["id"]
        return self._shared_task_id or ""

    def _ensure_feature(self) -> str:
        """First feature of the user's project (created on demand)."""
        if self._feature_id:
            return self._feature_id
        features = self.api_get(f"/api/v1/projects/{self.project_id}/features")
        feat_list = features if isinstance(features, list) else []
        if not feat_list:
            data = self.api_post(
                f"/api/v1/projects/{self.project_id}/features",
                json={"name": f"Contention Feature {_sfx()}"},
            )
            if data:
                feat_list = [data]
        if feat_list:
            self._feature_id = feat_list[0]["id"]
        return self._feature_id or ""

    def _create_ready_task(self) -> str:
        """A fresh task in ``ready`` — the only state ``claim`` accepts."""
        feature_id = self._ensure_feature()
        if not feature_id:
            return ""
        data = self.api_post(
            f"/api/v1/features/{feature_id}/tasks",
            json={"title": f"Contended {_sfx()}", "status": "ready"},
        )
        return (data or {}).get("id", "")

    def _post_state(self, task_id: str) -> dict | None:
        """Active claims after the burst: count + holder (oracle invariant I4)."""
        claims = self.api_get(f"/api/v1/tasks/{task_id}/claims")
        if not isinstance(claims, dict):
            return None
        active = [item for item in claims.get("items", []) if item.get("state") == "active"]
        return {
            "active_claims": len(active),
            "agent_id": active[0].get("agent_id") if active else None,
        }

    # ── Contention group with an invariant (oracle data) ───────

    @task(3)
    def contended_claim_group(self):
        """N parallel claims on ONE fresh ready task — exactly one may win.

        Writes one ``results/concurrency_observations.jsonl`` line per group;
        the oracle judges them (``clean``/``bug``/``env``). The older tasks
        stay pure load generators.
        """
        if append_observation is None:
            return
        task_id = self._create_ready_task()
        if not task_id:
            return
        base = (self.environment.host or BASE_URL).rstrip("/")
        url = f"{base}/api/v1/tasks/{task_id}/claim"
        headers = self.auth_headers()
        try:
            group = uuid.uuid4().hex[:12]
            results: list[tuple[int, str | None]] = []
            greenlets = [spawn(_claim_into, results, url, headers) for _ in range(GROUP_SIZE)]
            joinall(greenlets, timeout=GROUP_TIMEOUT_S)
            attempts = [
                {"status": status, "agent_id": agent_id} for status, agent_id in results
            ]
            # A greenlet killed by the timeout leaves no result: undecidable (0).
            attempts += [{"status": 0, "agent_id": None}] * (GROUP_SIZE - len(attempts))
            append_observation(
                {
                    "schema": OBS_SCHEMA,
                    "run": _run_id(),
                    "group": group,
                    "target": "task_claim",
                    "expectation": "one_winner",
                    "attempts": attempts,
                    "post_state": self._post_state(task_id),
                }
            )
        except Exception as exc:  # a probe failure must not kill the load run
            print(f"WARNING: contention group failed: {exc}")

    # ── Race: Claim Same Task (30%) ───────────────────────────

    @task(15)
    def race_claim(self):
        """Multiple users try to claim the same task.
        Expected: exactly 1 success (200), rest fail (409/403).
        If 2+ succeed = race condition bug."""
        task_id = self._get_shared_task()
        if task_id:
            resp = self.client.post(
                f"/api/v1/tasks/{task_id}/claim",
                headers=self.auth_headers(),
                name="/api/v1/tasks/*/claim [RACE]",
            )
            # We track both success and expected failures
            if resp.status_code not in (200, 201, 409, 403):
                resp.failure(f"Unexpected status: {resp.status_code}")

    @task(10)
    def race_release(self):
        """Release task then immediately re-claim."""
        task_id = self._get_shared_task()
        if task_id:
            self.client.post(
                f"/api/v1/tasks/{task_id}/release",
                headers=self.auth_headers(),
                name="/api/v1/tasks/*/release [RACE]",
            )
            self.client.post(
                f"/api/v1/tasks/{task_id}/claim",
                headers=self.auth_headers(),
                name="/api/v1/tasks/*/claim-after-release [RACE]",
            )

    @task(5)
    def rapid_claim_release_cycle(self):
        """Rapidly cycle claim/release to stress state machine."""
        task_id = self._get_shared_task()
        if task_id:
            for _ in range(3):
                self.client.post(
                    f"/api/v1/tasks/{task_id}/claim",
                    headers=self.auth_headers(),
                    name="/api/v1/tasks/*/claim [CYCLE]",
                )
                self.client.post(
                    f"/api/v1/tasks/{task_id}/release",
                    headers=self.auth_headers(),
                    name="/api/v1/tasks/*/release [CYCLE]",
                )

    # ── Race: Concurrent Heartbeats (20%) ─────────────────────

    @task(10)
    def concurrent_heartbeat(self):
        """Rapid heartbeat updates — tests write contention on claim."""
        task_id = self._get_shared_task()
        if task_id:
            for _ in range(5):
                self.api_post(
                    f"/api/v1/tasks/{task_id}/heartbeat",
                    json={
                        "progress_percent": random.randint(0, 100),
                        "current_step": f"Step {_sfx()}",
                        "next_step": "Next",
                    },
                )

    # ── Race: Parallel Creates (20%) ──────────────────────────

    @task(10)
    def parallel_project_create(self):
        """Create multiple projects simultaneously — unique constraint test."""
        self.api_post(
            "/api/v1/projects",
            json={"name": f"Race Project {_sfx()}", "description": "Concurrency test"},
        )

    @task(5)
    def parallel_feature_create(self):
        """Create features in same project simultaneously."""
        self.api_post(
            f"/api/v1/projects/{self.project_id}/features",
            json={"name": f"Race Feature {_sfx()}"},
        )

    @task(5)
    def parallel_task_create(self):
        """Create tasks in same feature simultaneously."""
        features = self.api_get(f"/api/v1/projects/{self.project_id}/features")
        feat_list = features if isinstance(features, list) else []
        if feat_list:
            self.api_post(
                f"/api/v1/features/{feat_list[0]['id']}/tasks",
                json={"title": f"Race Task {_sfx()}", "status": "backlog"},
            )

    # ── Rate Limit Storm (15%) ────────────────────────────────

    @task(8)
    def rate_limit_login(self):
        """Flood login endpoint to trigger rate limiting."""
        self.client.post(
            "/auth/login",
            json={"username": f"nonexistent_{_sfx()}", "password": "wrong"},
            name="/auth/login [STORM]",
        )

    @task(4)
    def rate_limit_api(self):
        """Flood API endpoint to trigger default rate limit."""
        for _ in range(10):
            self.api_get("/api/v1/projects")

    @task(3)
    def rate_limit_search(self):
        """Flood search endpoint."""
        for _ in range(5):
            self.api_get(f"/api/v1/search?q={_sfx()}")

    # ── Resource Exhaustion (15%) ──────────────────────────────

    @task(8)
    def large_pagination(self):
        """Request very large page — stress DB query."""
        self.api_get(f"/api/v1/projects/{self.project_id}/tasks?offset=0&limit=1000")

    @task(4)
    def deep_search(self):
        """Search with complex query — stress full-text search."""
        self.api_get(f"/api/v1/search?q={' '.join([_sfx() for _ in range(10)])}")

    @task(3)
    def concurrent_health_checks(self):
        """Multiple simultaneous health checks."""
        for _ in range(10):
            self.api_get("/health")
