"""Provocation scenarios for the race-hunting contour (SPEC-0036).

A scenario is a coroutine `run(client, ctx) -> list[Observation]` that
provokes one hypothesis and returns what the client observed. It must not
import `app.*` and must not read `backend/app` — the contour is black-box.
"""
