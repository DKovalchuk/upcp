"""Shared value objects of the race-hunting contour (SPEC-0036).

Kept apart from `runner` so that scenarios and the executor can share types
without importing each other (the runner is also executed as a script, where
its module name would be `__main__`).

The harness is imported as `race.*` (the `tests` package name is already taken
by `backend/tests` in this repo), so every entry point puts `tests/` on
sys.path and imports `race.<module>`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Observation:
    """One HTTP exchange as the client saw it.

    ``check`` marks the role in a persistence probe (TASK-0298): ``write`` is
    the call that must persist, ``readback`` is the proof it did. Oracles that
    need the pairing refuse to guess when the tags are missing.

    ``payload`` carries the JSON text an oracle must compare (TASK-0273): the
    body a ``write`` sent, or the body a ``readback`` returned. Status codes
    alone cannot tell "the change was accepted" from "the change is visible".
    """

    method: str
    path: str
    status: int
    connection: str = "primary"
    detail: str = ""
    check: str = ""
    payload: str = ""

    @property
    def ok_status(self) -> bool:
        return 200 <= self.status < 300


@dataclass(frozen=True)
class Verdict:
    """Outcome of one oracle over one observation set."""

    ok: bool
    detail: str
    env: bool = False


@dataclass
class RunContext:
    """Everything a scenario needs about the run and the stand."""

    base_url: str
    email: str
    password: str
    seed: int
    workers: int
    token: str = ""

    def auth_headers(self) -> dict[str, str]:
        if not self.token:
            raise RuntimeError("scenario ran before the runner authenticated")
        return {"Authorization": f"Bearer {self.token}"}

    def retries_for(self, repeats: int, profile: str) -> int:
        """Smoke keeps the gate fast; the night run uses declared repeats."""
        if profile == "smoke":
            return max(1, min(repeats, 5))
        return repeats
