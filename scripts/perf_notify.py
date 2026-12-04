"""Telegram delivery for perf event reports (TASK-0305).

Credentials never live in the repository: environment first, then a 0600
``KEY=VALUE`` file under ``~/.config/upcp``. Only ``send_telegram`` is exposed;
GitLab notes/issues are not part of the reporting path anymore.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import httpx

TELEGRAM_API = "https://api.telegram.org"
CREDENTIALS_FILE = Path.home() / ".config" / "upcp" / "perf-review.env"

# Tests inject a MockTransport here; production leaves it None.
TELEGRAM_TRANSPORT: httpx.BaseTransport | None = None


def telegram_credentials(
    environ: dict | None = None, path: Path | None = None
) -> tuple[str, str] | None:
    env = os.environ if environ is None else environ
    token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (env.get("TELEGRAM_CHAT_ID") or "").strip()
    if token and chat_id:
        return token, chat_id

    credentials = Path(path or CREDENTIALS_FILE)
    if not credentials.is_file():
        return None
    if credentials.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(f"event=perf_notify skipped reason=credentials_file_permissions path={credentials}")
        return None
    values: dict[str, str] = {}
    for line in credentials.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    token = values.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = values.get("TELEGRAM_CHAT_ID", "")
    return (token, chat_id) if token and chat_id else None


def send_telegram(
    creds: tuple[str, str],
    caption: str,
    document: Path,
    transport: httpx.BaseTransport | None = None,
) -> int:
    """Send the report as a document; plain caption (no parse_mode)."""
    token, chat_id = creds
    with httpx.Client(transport=transport or TELEGRAM_TRANSPORT, timeout=30.0) as client:
        response = client.post(
            f"{TELEGRAM_API}/bot{token}/sendDocument",
            data={"chat_id": chat_id, "caption": caption},
            files={"document": (document.name, document.read_bytes(), "text/markdown")},
        )
    response.raise_for_status()
    return response.status_code
