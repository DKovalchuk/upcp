import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.shared.correlation import resolve_surface
from app.shared.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base for all UPCP typed errors."""

    error_code: str = "internal_error"
    status_code: int = 500

    def __init__(self, detail: str = "") -> None:
        self.detail = detail


class NotFound(AppError):
    error_code = "not_found"
    status_code = 404


class ValidationError(AppError):
    error_code = "validation_error"
    status_code = 422


class Conflict(AppError):
    error_code = "conflict"
    status_code = 409


class InternalError(AppError):
    error_code = "internal_error"
    status_code = 500


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.error_code, "detail": exc.detail},
        )

    @app.exception_handler(Exception)
    async def catch_all_handler(request: Request, exc: Exception) -> JSONResponse:
        # The same id the client sees, so a report line maps to one log line
        # (TASK-0303: gate #661 had a 500 with no trace to follow).
        request_id = getattr(request.state, "request_id", None) or request_id_var.get()
        logger.error(
            "Unhandled exception [request_id=%s] %s %s: %s: %s",
            request_id,
            request.method,
            request.url.path,
            type(exc).__name__,
            exc,
            exc_info=True,
        )
        response = JSONResponse(
            status_code=500,
            content={
                "error": "internal_error",
                "detail": "An unexpected error occurred",
                "request_id": request_id,
            },
        )
        if request_id:
            # The exception unwinds past CorrelationMiddleware, so the header
            # that normally carries the id never gets set (TASK-0303).
            response.headers["X-Request-ID"] = f"{resolve_surface(request)}:{request_id}"
        return response
