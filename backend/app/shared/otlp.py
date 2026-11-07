"""OTLP exporter policy shared by tracing and logging (TASK-0181/0182).

One place decides whether spans/logs leave the process: deployed
environments always export, ``local``/``test`` only when an endpoint is
configured explicitly (the dev observability contour).
"""

from __future__ import annotations

ENDPOINT_ENV = "OTEL_EXPORTER_OTLP_ENDPOINT"

# Environments without an observability contour by default. A configured
# OTLP endpoint overrides this and selects the OTLP exporters (dev contour).
CONSOLE_ONLY_ENVS = frozenset({"local", "test"})


def use_otlp_exporter(env: str, endpoint: str) -> bool:
    """Return True when telemetry must be exported via OTLP."""
    return bool(endpoint.strip()) or env not in CONSOLE_ONLY_ENVS


def otlp_grpc_target(endpoint: str) -> tuple[str, bool]:
    """Split an endpoint URL into a gRPC target and its TLS requirement.

    The gRPC channel expects ``host:port``; an ``http://`` prefix would make
    grpc treat ``http`` as an unknown target scheme, so the scheme is stripped
    and mapped to ``insecure``. Any other scheme keeps the exporter's TLS
    default (``insecure=False``).
    """
    endpoint = endpoint.strip()
    if "://" in endpoint:
        scheme, endpoint = endpoint.split("://", 1)
        return endpoint, scheme == "http"
    return endpoint, False
