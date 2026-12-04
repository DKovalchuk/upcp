"""A 500 must be diagnosable from the client side (TASK-0303).

The gate kept no app logs for #661, and the 500 body carried no identifier, so
an intermittent failure could not be matched to its traceback. The contract:
the response body carries the same request id as the ``X-Request-ID`` header,
and that id is the one the logger puts on the traceback line.
"""

from __future__ import annotations

from app.shared.correlation import CorrelationMiddleware
from app.shared.errors import register_error_handlers
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _client() -> TestClient:
    app = FastAPI()
    register_error_handlers(app)
    app.add_middleware(CorrelationMiddleware)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    return TestClient(app, raise_server_exceptions=False)


def test_500_body_carries_the_same_request_id_as_the_header() -> None:
    client = _client()
    response = client.get("/boom", headers={"X-Request-ID": "probe-123"})

    assert response.status_code == 500
    body = response.json()
    assert body["error"] == "internal_error"
    assert body["request_id"] == "probe-123"
    assert response.headers["X-Request-ID"].endswith(":probe-123")


def test_500_mints_a_request_id_when_the_client_sends_none() -> None:
    response = _client().get("/boom")

    assert response.status_code == 500
    request_id = response.json()["request_id"]
    assert request_id
    assert request_id in response.headers["X-Request-ID"]
