"""Tests for Telegram delivery and credentials (TASK-0305).

The module is deliberately small: environment or a 0600 file, and one
``sendDocument`` call. No GitLab, no trigger logic here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import perf_notify as PN  # noqa: E402


class FakeTelegram:
    def __init__(self, status: int = 200):
        self.status = status
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(
            {
                "url": str(request.url),
                "content_type": request.headers.get("content-type", ""),
                "body": request.content.decode("utf-8", errors="replace"),
            }
        )
        return httpx.Response(self.status, json={"ok": self.status < 400})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def write_env(path: Path, mode: int = 0o600) -> Path:
    path.write_text("TELEGRAM_BOT_TOKEN=TEST\nTELEGRAM_CHAT_ID=42\n")
    path.chmod(mode)
    return path


def test_credentials_from_environment():
    creds = PN.telegram_credentials({"TELEGRAM_BOT_TOKEN": "T", "TELEGRAM_CHAT_ID": "1"})
    assert creds == ("T", "1")


def test_credentials_from_a_0600_file(tmp_path: Path):
    path = write_env(tmp_path / "perf-review.env")
    creds = PN.telegram_credentials({}, path=path)
    assert creds == ("TEST", "42")


def test_credentials_file_must_not_be_group_or_world_readable(tmp_path: Path):
    path = write_env(tmp_path / "perf-review.env", mode=0o644)
    assert PN.telegram_credentials({}, path=path) is None


def test_missing_credentials_are_none(tmp_path: Path):
    assert PN.telegram_credentials({}, path=tmp_path / "absent.env") is None


def test_send_telegram_uploads_the_report(tmp_path: Path):
    fake = FakeTelegram()
    report = tmp_path / "event-700.report.md"
    report.write_text("### Perf assessment\n\np95 140.0 ms\n")

    status = PN.send_telegram(
        ("TEST", "42"), "Perf · pipeline #700", report, transport=fake.transport()
    )

    assert status == 200
    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert "/botTEST/sendDocument" in request["url"]
    assert "multipart/form-data" in request["content_type"]
    assert 'name="chat_id"' in request["body"]
    assert "pipeline #700" in request["body"]
    assert "p95 140.0 ms" in request["body"]


def test_send_telegram_raises_on_api_error(tmp_path: Path):
    report = tmp_path / "report.md"
    report.write_text("x")

    with pytest.raises(httpx.HTTPStatusError):
        PN.send_telegram(("TEST", "42"), "cap", report, transport=FakeTelegram(500).transport())
