"""Instrumentation contracts — TASK-0182 (dashboards must have live data).

Every metric a dashboard or alert rule relies on must actually be emitted.
Before TASK-0182 eight metrics were declared in ``shared/metrics.py`` but
never written, so eight panels were permanently "No data"; rate-limit
rejections (429) were invisible to both metrics and traces because the
rate-limit middleware ran outside the metrics/tracing stack.
"""

from __future__ import annotations

import io
from typing import Any
from unittest.mock import MagicMock

import pytest
from app.delivery.models import Feature, Task
from app.delivery.workflow import WorkflowService
from app.identity.service import AuthService
from app.identity.token_service import TokenService
from app.projects.models import Project
from app.shared.errors import Conflict, NotFound
from app.shared.text import new_id
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from sqlalchemy.orm import Session

SECRET = "test-secret-key-for-metrics"


def _auth_service(session: Session) -> AuthService:
    return AuthService(session, TokenService(secret_key=SECRET))


def _sample(name: str, labels: dict[str, str] | None = None) -> float:
    value = REGISTRY.get_sample_value(name, labels or {})
    return float(value) if value is not None else 0.0


def _seed_project_feature(session: Session) -> tuple[str, str]:
    project = Project(id=new_id(), name="Metrics P", slug=f"met-{new_id()[:8]}")
    session.add(project)
    session.flush()
    feature = Feature(id=new_id(), project_id=project.id, name="MF", slug=f"mf-{new_id()[:8]}")
    session.add(feature)
    session.flush()
    return project.id, feature.id


def _seed_task(session: Session, status: str = "ready") -> Task:
    _, feature_id = _seed_project_feature(session)
    task = Task(id=new_id(), feature_id=feature_id, title="Metrics task", status=status)
    session.add(task)
    session.flush()
    return task


# ── F3: rate limit visibility ───────────────────────────────────


class TestRateLimitVisibility:
    def test_blocked_request_counts_redis_operation(self) -> None:
        from app.shared import rate_limit

        labels = {"operation": "rate_limit.check", "result": "blocked"}
        before = _sample("upcp_redis_operations_total", labels)
        client = MagicMock()
        pipe = MagicMock()
        client.pipeline.return_value = pipe
        pipe.execute.return_value = [None, 5, True, True]  # zcard at the limit
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(rate_limit, "get_redis_client", lambda: client)
            result = rate_limit.check_rate_limit("10.0.0.1", "login")
        assert result["allowed"] is False
        assert _sample("upcp_redis_operations_total", labels) == before + 1

    def test_redis_error_counts_error_result(self) -> None:
        from app.shared import rate_limit

        labels = {"operation": "rate_limit.check", "result": "error"}
        before = _sample("upcp_redis_operations_total", labels)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(
                rate_limit,
                "get_redis_client",
                MagicMock(side_effect=RuntimeError("redis down")),
            )
            result = rate_limit.check_rate_limit("10.0.0.2", "login")
        assert result["allowed"] is True  # fail-open preserved
        assert _sample("upcp_redis_operations_total", labels) == before + 1

    def test_middleware_counts_blocked_endpoint(self) -> None:
        from app.shared import rate_limit_middleware as rl

        app = FastAPI()

        @app.get("/api/v1/projects")
        def _route() -> dict[str, bool]:
            return {"ok": True}

        app.add_middleware(rl.RateLimitMiddleware)
        labels = {"endpoint": "/api/v1/projects"}
        before = _sample("upcp_rate_limit_hits_total", labels)
        denied = {"allowed": False, "retry_after": 60, "limit": 100, "window": 60, "remaining": 0}
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(rl, "check_rate_limit", lambda *a, **k: denied)
            resp = TestClient(app).get("/api/v1/projects")
        assert resp.status_code == 429
        assert _sample("upcp_rate_limit_hits_total", labels) == before + 1

    def test_429_is_visible_in_http_metrics(self) -> None:
        """Metrics must wrap the rate limiter, otherwise 429s are invisible."""
        from app.shared import rate_limit_middleware as rl
        from app.shared.metrics_middleware import MetricsMiddleware

        app = FastAPI()

        @app.get("/api/v1/projects")
        def _route() -> dict[str, bool]:
            return {"ok": True}

        # Same composition rule as app.main: rate limit added FIRST so the
        # metrics middleware (added last) stays outermost.
        app.add_middleware(rl.RateLimitMiddleware)
        app.add_middleware(MetricsMiddleware)

        denied = {"allowed": False, "retry_after": 60, "limit": 100, "window": 60, "remaining": 0}
        # No route resolution happened (the limiter short-circuits) → "none".
        labels = {
            "method": "GET",
            "handler": "/api/v1/projects",
            "status": "429",
            "surface": "none",
        }
        before = _sample("upcp_http_requests_total", labels)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(rl, "check_rate_limit", lambda *a, **k: denied)
            resp = TestClient(app).get("/api/v1/projects")
        assert resp.status_code == 429
        assert _sample("upcp_http_requests_total", labels) == before + 1

    def test_app_registers_rate_limit_inside_observability(self) -> None:
        """Order contract: 429 responses must pass metrics + tracing."""
        import inspect

        import app.main as main_module
        from app.shared.metrics_middleware import MetricsMiddleware
        from app.shared.rate_limit_middleware import RateLimitMiddleware
        from app.shared.tracing_middleware import TracingMiddleware

        classes = [m.cls for m in main_module.app.user_middleware]
        assert classes.index(MetricsMiddleware) < classes.index(TracingMiddleware)
        if RateLimitMiddleware in classes:
            assert classes.index(TracingMiddleware) < classes.index(RateLimitMiddleware)
        else:
            # Hermetic test settings disable rate limiting (registration gate
            # pinned by test_dashboard_security E8); the source order is the
            # contract that matters when the middleware IS mounted.
            source = inspect.getsource(main_module)
            assert source.index("RateLimitMiddleware") < source.index("TracingMiddleware")


# ── F4: business/infrastructure metrics ────────────────────────


class TestAuthMetrics:
    def test_failed_login_counts_attempt(self, db_session: Session) -> None:
        labels = {"result": "invalid_credentials"}
        before = _sample("upcp_auth_attempts_total", labels)
        with pytest.raises(ValueError):
            _auth_service(db_session).login("nobody@metrics.test", "wrong-password")
        assert _sample("upcp_auth_attempts_total", labels) == before + 1

    def test_successful_login_counts_attempt(self, db_session: Session) -> None:
        import bcrypt
        from app.identity.models import User

        password = b"MetricsPass1!"
        user = User(
            id=new_id(),
            email="metrics@example.test",
            password_hash=bcrypt.hashpw(password, bcrypt.gensalt()).decode(),
            display_name="Metrics User",
        )
        db_session.add(user)
        db_session.flush()

        labels = {"result": "success"}
        before = _sample("upcp_auth_attempts_total", labels)
        _auth_service(db_session).login("metrics@example.test", password.decode())
        assert _sample("upcp_auth_attempts_total", labels) == before + 1


class TestWorkflowMetrics:
    def test_claim_success_counts(self, db_session: Session) -> None:
        task = _seed_task(db_session, status="ready")
        before = _sample("upcp_claims_total", {"result": "success"})
        WorkflowService(db_session).claim(task.id, agent_id="agent-metrics")
        assert _sample("upcp_claims_total", {"result": "success"}) == before + 1

    def test_claim_conflict_counts(self, db_session: Session) -> None:
        task = _seed_task(db_session, status="ready")
        svc = WorkflowService(db_session)
        svc.claim(task.id, agent_id="agent-metrics")
        before = _sample("upcp_claims_total", {"result": "conflict"})
        with pytest.raises(Conflict):
            svc.claim(task.id, agent_id="agent-other")
        assert _sample("upcp_claims_total", {"result": "conflict"}) == before + 1

    def test_claim_not_found_counts(self, db_session: Session) -> None:
        before = _sample("upcp_claims_total", {"result": "not_found"})
        with pytest.raises(NotFound):
            WorkflowService(db_session).claim(new_id(), agent_id="agent-metrics")
        assert _sample("upcp_claims_total", {"result": "not_found"}) == before + 1

    def test_heartbeat_success_counts(self, db_session: Session) -> None:
        task = _seed_task(db_session, status="ready")
        svc = WorkflowService(db_session)
        svc.claim(task.id, agent_id="agent-metrics")
        before = _sample("upcp_heartbeat_total", {"status": "success"})
        svc.heartbeat(
            task.id,
            agent_id="agent-metrics",
            progress_percent=10,
            current_step="start",
            next_step="continue",
        )
        assert _sample("upcp_heartbeat_total", {"status": "success"}) == before + 1

    def test_heartbeat_without_claim_counts(self, db_session: Session) -> None:
        before = _sample("upcp_heartbeat_total", {"status": "not_claimed"})
        with pytest.raises(NotFound):
            WorkflowService(db_session).heartbeat(
                new_id(),
                agent_id="agent-metrics",
                progress_percent=10,
                current_step="start",
                next_step="continue",
            )
        assert _sample("upcp_heartbeat_total", {"status": "not_claimed"}) == before + 1

    def test_task_status_sampler_sets_gauges(self, db_session: Session) -> None:
        from app.delivery.metrics_sampler import refresh_task_status_metrics

        _seed_task(db_session, status="ready")
        _seed_task(db_session, status="in_progress")
        refresh_task_status_metrics(db_session)
        assert _sample("upcp_tasks_active", {"status": "ready"}) >= 1
        assert _sample("upcp_tasks_active", {"status": "in_progress"}) >= 1
        assert _sample("upcp_tasks_active", {"status": "done"}) == 0


class TestEvidenceMetrics:
    def test_evidence_upload_counts_file_type(self, db_session: Session, tmp_path: Any) -> None:
        from app.quality.service import EvidenceService

        task = _seed_task(db_session)
        upload = MagicMock()
        upload.content_type = "text/plain"
        upload.filename = "proof.txt"
        upload.file = io.BytesIO(b"evidence")

        labels = {"file_type": "text/plain"}
        before = _sample("upcp_evidence_uploads_total", labels)
        EvidenceService(db_session).upload_file(
            task_id=task.id,
            file=upload,
            title="Proof",
            created_by_type="human",
            created_by_id="metrics",
            storage_dir=str(tmp_path),
        )
        assert _sample("upcp_evidence_uploads_total", labels) == before + 1


class TestInfraMetrics:
    def test_db_pool_sampler_sets_states(self) -> None:
        from app.shared.db_metrics import refresh_db_pool_metrics

        pool = MagicMock()
        pool.checkedout.return_value = 3
        pool.checkedin.return_value = 5
        pool.overflow.return_value = -1
        refresh_db_pool_metrics(pool)
        assert _sample("upcp_db_pool_connections", {"state": "checked_out"}) == 3
        assert _sample("upcp_db_pool_connections", {"state": "checked_in"}) == 5
        assert _sample("upcp_db_pool_connections", {"state": "overflow"}) == -1


# ── F6: OTLP logs ──────────────────────────────────────────────

_APP_LOGGER = "app"


class TestOtlpLogs:
    def test_policy_requires_endpoint(self) -> None:
        from app.shared.logging import otlp_logs_enabled

        assert otlp_logs_enabled("http://otel-collector:4317", "") is True
        assert otlp_logs_enabled("", "") is False
        assert otlp_logs_enabled("   ", "") is False
        assert otlp_logs_enabled("http://otel-collector:4317", "none") is False

    def test_setup_logging_attaches_otlp_handler_when_endpoint_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Outcome of the policy, independent of the installed exporter package.

        CI installs opentelemetry-exporter-otlp-proto-grpc while the local
        venv may not, so the test patches the attach step instead of probing
        for a real ``LoggingHandler``.
        """
        from app.shared import logging as app_logging

        calls: list[int] = []
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
        monkeypatch.setattr(app_logging, "_attach_otlp_log_handler", calls.append)

        app_logging.setup_logging("INFO")

        assert calls, "configured endpoint must enable OTLP log export"
        monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
        app_logging.setup_logging("INFO")  # detach for later tests

    def test_setup_logging_survives_missing_exporter(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A missing OTLP package must degrade to stdout, never crash startup."""
        import logging as std_logging

        from app.shared import logging as app_logging

        def _raise_import_error(_level: int) -> None:
            raise ImportError("exporter not installed")

        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
        monkeypatch.setattr(app_logging, "_attach_otlp_log_handler", _raise_import_error)

        app_logging.setup_logging("INFO")

        root = std_logging.getLogger()
        assert any(isinstance(h, std_logging.StreamHandler) for h in root.handlers)
        assert not any(
            h.__class__.__name__ == "LoggingHandler"
            for h in std_logging.getLogger(_APP_LOGGER).handlers
        )
        monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
        app_logging.setup_logging("INFO")
