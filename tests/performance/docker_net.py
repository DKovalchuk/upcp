"""Minimal Docker Engine API helpers (SPEC-0035 / TASK-0215).

The `perf:verdict` CI job runs in a python-slim image without the docker CLI
but with the daemon socket. To reach the dev contour's pushgateway (bound to
127.0.0.1 on the host, unreachable from a job container) the job joins the
dev compose network — the same trick the quality gate uses for its own stack.

All helpers are best-effort: an unreachable socket, a missing network, or an
unexpected API shape returns False and logs a warning; observability must
never change a pipeline verdict.
"""

from __future__ import annotations

import http.client
import json
import socket

DEFAULT_SOCKET = "/var/run/docker.sock"


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str):
        super().__init__("localhost")
        self._socket_path = socket_path

    def connect(self) -> None:  # noqa: D401 — stdlib hook
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(10)
        self.sock.connect(self._socket_path)


def _request(
    method: str, path: str, payload: dict | None = None, socket_path: str = DEFAULT_SOCKET
) -> tuple[int, bytes]:
    connection = _UnixHTTPConnection(socket_path)
    try:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if body else {}
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def own_container_id(
    hostname: str | None = None, socket_path: str = DEFAULT_SOCKET
) -> str | None:
    """Resolve the calling container by its hostname (CI sets a runner hash)."""
    target = hostname or socket.gethostname()
    try:
        status, body = _request("GET", "/containers/json", None, socket_path)
        if status != 200:
            return None
        for container in json.loads(body):
            if container.get("Config", {}).get("Hostname") == target:
                return container.get("Id")
            if container.get("Hostname") == target:
                return container.get("Id")
    except (OSError, ValueError):
        return None
    return None


def connect_network(
    network: str,
    *,
    container_id: str | None = None,
    socket_path: str = DEFAULT_SOCKET,
) -> bool:
    """Attach the calling container to an existing docker network (best-effort)."""
    cid = container_id or own_container_id(socket_path=socket_path)
    if not cid:
        print("event=perf_push skipped reason=container_not_resolved")
        return False
    try:
        status, body = _request(
            "POST", f"/networks/{network}/connect", {"Container": cid}, socket_path
        )
    except OSError as exc:
        print(f"event=perf_push skipped reason=docker_socket_error:{exc}")
        return False
    if status in (200, 204):
        print(f"event=perf_push network={network} attached")
        return True
    if status == 404:
        print(f"event=perf_push skipped reason=network_unavailable:{network}")
        return False
    detail = body.decode("utf-8", "replace")[:200] if body else ""
    print(f"event=perf_push skipped reason=connect_failed:{status}:{detail}")
    return False


def main(argv: list[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    connect_network(args[0] if args else "upcp-dev_default")
    return 0  # joining a network is best-effort by contract


if __name__ == "__main__":
    raise SystemExit(main())
