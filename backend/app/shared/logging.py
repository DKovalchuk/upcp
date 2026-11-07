"""Structured JSON logging with correlation IDs and context variables."""

import json
import logging
import os
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from app.shared.otlp import ENDPOINT_ENV, otlp_grpc_target

# Application loggers live under this root; OTLP export is attached here so
# SDK/uvicorn internals are never re-exported (self-feedback loop guard).
_APP_LOGGER_NAME = "app"
_LOGS_EXPORTER_ENV = "OTEL_LOGS_EXPORTER"

# Context variables for request-scoped data
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)
agent_id_var: ContextVar[str | None] = ContextVar("agent_id", default=None)
# API surface ("web" | "agent") set by the auth blankets (SPEC-0028 S28.6);
# unset on public/unattributed requests — the correlation middleware clears
# it in its finally alongside the other request-scoped vars.
surface_var: ContextVar[str | None] = ContextVar("surface", default=None)


class JSONFormatter(logging.Formatter):
    """JSON log formatter with structured fields."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add correlation IDs from context
        request_id = request_id_var.get()
        if request_id:
            log_entry["request_id"] = request_id

        user_id = user_id_var.get()
        if user_id:
            log_entry["user_id"] = user_id

        agent_id = agent_id_var.get()
        if agent_id:
            log_entry["agent_id"] = agent_id

        surface = surface_var.get()
        if surface:
            log_entry["surface"] = surface

        # Add source location for DEBUG
        if record.levelno == logging.DEBUG:
            log_entry["file"] = record.pathname
            log_entry["line"] = record.lineno

        # Add exception info if present
        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }

        # Add extra fields
        for key in ("entity_type", "entity_id", "action", "status_code", "duration_ms"):
            val = getattr(record, key, None)
            if val is not None:
                log_entry[key] = val

        return json.dumps(log_entry, default=str)


def otlp_logs_enabled(endpoint: str, logs_exporter: str) -> bool:
    """OTLP log export is opt-in via the endpoint (TASK-0182).

    ``OTEL_LOGS_EXPORTER=none`` is the standard OTel kill switch and keeps
    stdout as the only sink even when a collector endpoint is configured.
    """
    return bool(endpoint.strip()) and logs_exporter.strip().lower() != "none"


def _attach_otlp_log_handler(level: int) -> None:
    """Ship application logs to the OTel Collector (Loki via the pipeline)."""
    from opentelemetry._logs import set_logger_provider
    from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
    from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
    from opentelemetry.sdk.resources import Resource

    endpoint = os.getenv(ENDPOINT_ENV, "")
    target, insecure = otlp_grpc_target(endpoint)
    exporter = OTLPLogExporter(endpoint=target, insecure=insecure) if target else OTLPLogExporter()

    provider = LoggerProvider(resource=Resource.create({"service.name": "upcp-backend"}))
    provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    set_logger_provider(provider)

    handler = LoggingHandler(level=level, logger_provider=provider)
    logging.getLogger(_APP_LOGGER_NAME).addHandler(handler)
    logging.getLogger(_APP_LOGGER_NAME).setLevel(level)


def setup_logging(level: str = "INFO") -> None:
    """Configure structured JSON logging (stdout + optional OTLP)."""
    root = logging.getLogger()
    root.handlers.clear()

    app_logger = logging.getLogger(_APP_LOGGER_NAME)
    app_logger.handlers.clear()  # repeated setup must not duplicate exports

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())

    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    endpoint = os.getenv(ENDPOINT_ENV, "")
    logs_exporter = os.getenv(_LOGS_EXPORTER_ENV, "")
    if otlp_logs_enabled(endpoint, logs_exporter):
        try:
            _attach_otlp_log_handler(getattr(logging, level.upper(), logging.INFO))
            logging.getLogger(__name__).info(
                f"OTLP log export enabled (endpoint={endpoint.strip() or 'default'})"
            )
        except ImportError:
            logging.getLogger(__name__).warning(
                "OTLP log exporter not installed, logs stay on stdout"
            )

    # Quiet noisy libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Get a named logger."""
    return logging.getLogger(name)
