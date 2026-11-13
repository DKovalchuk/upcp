"""Shared filesystem anchors for repository contract tests.

TASK-0205 item 10: `parents[2]` appeared in several contract tests; one
imported constant keeps them consistent if the tree ever moves.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
