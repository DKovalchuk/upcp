"""Distributed tracing — OpenTelemetry integration for request tracing."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SpanExporter

from app.shared.config import get_settings
from app.shared.logging import get_logger
from app.shared.otlp import ENDPOINT_ENV
from app.shared.otlp import otlp_grpc_target as _otlp_grpc_target
from app.shared.otlp import use_otlp_exporter as _use_otlp_exporter

logger = get_logger(__name__)

_tracer_provider: TracerProvider | None = None


def _build_otlp_exporter(endpoint: str) -> SpanExporter:
    """Create an OTLP/gRPC span exporter, honoring the endpoint scheme."""
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

    if not endpoint.strip():
        # No explicit endpoint: the exporter falls back to its own env
        # defaults (OTEL_EXPORTER_OTLP_ENDPOINT / localhost:4317).
        return OTLPSpanExporter()

    target, insecure = _otlp_grpc_target(endpoint)
    return OTLPSpanExporter(endpoint=target, insecure=insecure)


def setup_tracing() -> None:
    """Initialize OpenTelemetry tracing.

    Uses the OTLP/gRPC exporter for the observability contour (dev/stage) and
    the console exporter otherwise. If the OTLP package is missing from the
    image, tracing degrades to the console exporter instead of failing startup.
    """
    global _tracer_provider

    settings = get_settings()
    resource = Resource.create(
        {
            "service.name": "upcp-backend",
            "service.version": "0.1.0",
            "deployment.environment": settings.env,
        }
    )

    _tracer_provider = TracerProvider(resource=resource)

    endpoint = os.getenv(ENDPOINT_ENV, "")

    if not _use_otlp_exporter(settings.env, endpoint):
        _tracer_provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    else:
        try:
            otlp_exporter = _build_otlp_exporter(endpoint)
            _tracer_provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
            logger.info(
                f"Tracing initialized with OTLP exporter (endpoint={endpoint or 'default'})"
            )
        except ImportError:
            logger.warning("OTLP exporter not installed, using console")
            _tracer_provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(_tracer_provider)
    logger.info(f"Tracing initialized for env={settings.env}")


def get_tracer(name: str = "upcp") -> trace.Tracer:
    """Get a named tracer."""
    return trace.get_tracer(name)
