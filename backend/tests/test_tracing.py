"""Tests for distributed tracing."""


class TestTracingExporterSelection:
    """TASK-0181: dev contour is opt-in via OTEL_EXPORTER_OTLP_ENDPOINT."""

    def test_local_env_without_endpoint_uses_console(self) -> None:
        from app.shared.tracing import _use_otlp_exporter

        assert _use_otlp_exporter("local", "") is False

    def test_local_env_with_endpoint_uses_otlp(self) -> None:
        from app.shared.tracing import _use_otlp_exporter

        assert _use_otlp_exporter("local", "http://otel-collector:4317") is True

    def test_stage_env_without_endpoint_uses_otlp(self) -> None:
        from app.shared.tracing import _use_otlp_exporter

        assert _use_otlp_exporter("stage", "") is True

    def test_test_env_without_endpoint_uses_console(self) -> None:
        from app.shared.tracing import _use_otlp_exporter

        assert _use_otlp_exporter("test", "") is False

    def test_whitespace_only_endpoint_counts_as_unset(self) -> None:
        from app.shared.tracing import _use_otlp_exporter

        assert _use_otlp_exporter("local", "   ") is False

    def test_http_endpoint_is_insecure_and_scheme_stripped(self) -> None:
        from app.shared.tracing import _otlp_grpc_target

        assert _otlp_grpc_target("http://otel-collector:4317") == ("otel-collector:4317", True)

    def test_https_endpoint_stays_secure(self) -> None:
        from app.shared.tracing import _otlp_grpc_target

        assert _otlp_grpc_target("https://collector.example:4317") == (
            "collector.example:4317",
            False,
        )

    def test_bare_host_port_keeps_tls_default(self) -> None:
        from app.shared.tracing import _otlp_grpc_target

        assert _otlp_grpc_target("collector.example:4317") == ("collector.example:4317", False)


class TestTracing:
    def test_get_tracer_returns_tracer(self) -> None:
        from app.shared.tracing import get_tracer

        tracer = get_tracer("test")
        assert tracer is not None

    def test_tracer_creates_span(self) -> None:
        from app.shared.tracing import get_tracer

        tracer = get_tracer("test-span")
        with tracer.start_as_current_span("test-operation") as span:
            span.set_attribute("test.key", "test-value")
            assert span.is_recording()


class TestTracingMiddleware:
    def test_middleware_allows_requests(self) -> None:
        from app.shared.tracing_middleware import TracingMiddleware
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()
        app.add_middleware(TracingMiddleware)

        @app.get("/test")
        async def test_route() -> dict:
            return {"ok": True}

        client = TestClient(app)
        resp = client.get("/test")
        assert resp.status_code == 200
        assert resp.json() == {"ok": True}
