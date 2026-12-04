"""Oracles for the race-hunting contour (SPEC-0036, DESIGN-0036 §2.2).

An oracle is a pure function over observations collected by a scenario. The
verdict is decided by code, never by the model (D6): the gate must not depend
on non-determinism. Every oracle returns `Verdict`; a malformed observation
set is an `env` problem, not a product bug.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from race.contract import Observation, Verdict  # noqa: E402

Oracle = Callable[[Sequence[Observation]], Verdict]


def o1_created_row_is_visible(observations: Sequence[Observation]) -> Verdict:
    """O1: a 2xx create is visible to the very next request on another connection.

    Expects exactly two observations: the create, then the dependent request
    that needs the created row. A 404/5xx on the dependent request means the
    write was not committed before the response (the TASK-0210 class).
    """
    if len(observations) != 2:
        return Verdict(False, f"O1 needs 2 observations, got {len(observations)}", env=True)
    create, dependent = observations
    if not create.ok_status:
        return Verdict(False, f"create answered {create.status} instead of 2xx", env=True)
    if dependent.ok_status:
        return Verdict(True, "created row is visible to the next request")
    return Verdict(
        False,
        f"{dependent.method} {dependent.path} answered {dependent.status} after a "
        f"successful create on {create.connection}",
    )


def o4_exactly_one_unique_create(observations: Sequence[Observation]) -> Verdict:
    """O4: with a unique key, exactly one concurrent create wins; the rest 409."""
    return _exactly_one_winner(observations, label="O4", losers=(409,))


def o5_exactly_one_claim(observations: Sequence[Observation]) -> Verdict:
    """O5: exactly one concurrent claim wins; the rest 409 (TASK-0220 D3).

    The claim contract answers 201/404/409/422, so a 403 inside the race is
    an unexpected status: it would let a broken authorization pass as a
    conflict and hide the very defect the probe is looking for.
    """
    return _exactly_one_winner(observations, label="O5", losers=(409,))


def _exactly_one_winner(
    observations: Sequence[Observation], *, label: str, losers: tuple[int, ...]
) -> Verdict:
    if len(observations) < 2:
        return Verdict(False, f"{label} needs at least 2 observations", env=True)
    winners = [o for o in observations if o.ok_status]
    server_errors = [o for o in observations if o.status >= 500]
    unexpected = [o for o in observations if not o.ok_status and o.status not in losers]
    if server_errors:
        return Verdict(
            False,
            f"{label}: {len(server_errors)} server error(s) instead of a conflict "
            f"({sorted({o.status for o in server_errors})})",
        )
    if unexpected:
        return Verdict(
            False,
            f"{label}: unexpected statuses {sorted({o.status for o in unexpected})} "
            f"outside {losers}",
        )
    if len(winners) == 1:
        return Verdict(True, f"{label}: exactly one winner among {len(observations)}")
    return Verdict(False, f"{label}: {len(winners)} winners among {len(observations)}")


def o6_success_then_visible(observations: Sequence[Observation]) -> Verdict:
    """O6: a 2xx write must be readable on the next request (TASK-0298).

    The class that bit the contour itself: claim answered 2xx eight times and
    persisted nothing (TASK-0293). Codes alone look healthy — only a read-back
    shows the write is gone. A non-2xx write is a violation here because the
    probe uses unique ids, so a create cannot legitimately conflict; untagged
    observations or a missing read-back are a probe bug (`env`), never a
    product verdict.
    """
    writes = [o for o in observations if o.check == "write"]
    readbacks = [o for o in observations if o.check == "readback"]
    if not writes:
        return Verdict(False, "O6: the probe tagged no write observation", env=True)
    failed = [o for o in writes if not o.ok_status]
    if failed:
        o = failed[0]
        return Verdict(False, f"O6: {o.method} {o.path} answered {o.status} — nothing was created")
    if not readbacks:
        return Verdict(False, "O6: a 2xx write was never read back", env=True)
    broken = [o for o in readbacks if not o.ok_status]
    if broken:
        o = broken[0]
        suffix = f" ({o.detail})" if o.detail else ""
        return Verdict(
            False,
            f"O6: {len(writes)} write(s) answered 2xx, but {o.method} {o.path} "
            f"answered {o.status} — success was not persisted{suffix}",
        )
    return Verdict(True, f"O6: every 2xx write is readable ({len(readbacks)}/{len(writes)})")


def o2_accepted_changes_are_visible(observations: Sequence[Observation]) -> Verdict:
    """O2: every field a 2xx PATCH accepted must be visible in the next GET.

    The lost-update class (T2, TASK-0273): two clients patch *different* fields
    of one row, and a writer that saves the whole row from a stale snapshot
    silently reverts the other's accepted change. Codes look healthy — only a
    field-by-field comparison sees it, so the probe sends what it wrote in
    ``payload`` and the read-back returns the row.

    A non-2xx write is a violation: the probe patches non-conflicting fields by
    construction, so a 409/5xx is not a legitimate loser. Missing tags or an
    unparsable payload is a probe bug (`env`), never a product verdict.
    """
    writes = [o for o in observations if o.check == "write"]
    readbacks = [o for o in observations if o.check == "readback"]
    if not writes:
        return Verdict(False, "O2: the probe tagged no write observation", env=True)
    failed = [o for o in writes if not o.ok_status]
    if failed:
        o = failed[0]
        return Verdict(
            False, f"O2: {o.method} {o.path} answered {o.status} — the change was not accepted"
        )
    if not readbacks:
        return Verdict(False, "O2: accepted changes were never read back", env=True)
    readback = readbacks[-1]
    if not readback.ok_status:
        return Verdict(
            False,
            f"O2: {len(writes)} accepted change(s), but {readback.method} "
            f"{readback.path} answered {readback.status} — the row is gone",
        )
    state = _json_object(readback.payload)
    if state is None:
        return Verdict(False, "O2: the read-back payload is not a JSON object", env=True)
    lost: list[tuple[str, object, object]] = []
    checked = 0
    for write in writes:
        sent = _json_object(write.payload)
        if sent is None:
            return Verdict(False, "O2: a write payload is not a JSON object", env=True)
        for field, value in sent.items():
            checked += 1
            if state.get(field) != value:
                lost.append((field, value, state.get(field)))
    if not checked:
        return Verdict(False, "O2: the writes carried no fields to check", env=True)
    if lost:
        field, sent_value, actual = lost[0]
        suffix = f" (+{len(lost) - 1} more)" if len(lost) > 1 else ""
        return Verdict(
            False,
            f"O2: {field} was accepted as {sent_value!r} but the read-back shows "
            f"{actual!r} — an accepted change was lost{suffix}",
        )
    return Verdict(True, f"O2: every accepted change is visible ({checked} field(s))")


def _json_object(payload: str) -> dict[str, object] | None:
    try:
        parsed = json.loads(payload)
    except (TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def o3_mutually_exclusive_transitions(observations: Sequence[Observation]) -> Verdict:
    """O3: two legal-but-exclusive transitions must not both land (TASK-0274).

    The write-skew class (T3): a task in ``ready`` may be claimed *or*
    cancelled, but the invariant "an active claim means ``claimed``" holds
    only if the two are serialised. Both paths read the status and write it
    unconditionally, so under READ COMMITTED they can both commit:
    ``cancelled`` plus a live claim, or an acknowledged cancel silently
    overwritten by the claim.

    The oracle judges the invariant, not the codes: the probe reads the task
    and its claims back, and O3 compares them with what it was told was
    accepted. Missing read-backs or unparsable payloads are `env` — a broken
    probe is not a product verdict, and `env` outranks a finding.
    """
    writes = [o for o in observations if o.check == "write"]
    readbacks = [o for o in observations if o.check == "readback"]
    if not writes:
        return Verdict(False, "O3: the probe tagged no write observation", env=True)
    task_readback = next((o for o in reversed(readbacks) if not o.path.endswith("/claims")), None)
    claims_readback = next((o for o in reversed(readbacks) if o.path.endswith("/claims")), None)
    if task_readback is None or claims_readback is None:
        return Verdict(False, "O3: the probe must read back the task and its claims", env=True)
    for readback in (task_readback, claims_readback):
        if not readback.ok_status:
            return Verdict(
                False,
                f"O3: {readback.method} {readback.path} answered {readback.status} after the race",
            )
    state = _json_object(task_readback.payload)
    claims = _json_object(claims_readback.payload)
    if state is None or claims is None:
        return Verdict(False, "O3: a read-back payload is not a JSON object", env=True)
    items = claims.get("items")
    if not isinstance(items, list):
        return Verdict(False, "O3: the claims read-back has no items list", env=True)

    status = state.get("status")
    active = [c for c in items if isinstance(c, dict) and c.get("state") == "active"]
    if status == "cancelled" and active:
        return Verdict(
            False,
            f"O3: the task is cancelled, but {len(active)} claim(s) stay active — write skew",
        )
    if status == "claimed" and len(active) != 1:
        return Verdict(False, f"O3: the task is claimed, but {len(active)} active claim(s)")

    accepted: list[str] = []
    for write in writes:
        if not write.ok_status:
            continue
        sent = _json_object(write.payload)
        if sent is None:
            return Verdict(False, "O3: a write payload is not a JSON object", env=True)
        if sent.get("claim"):
            accepted.append("claimed")
        elif sent.get("status"):
            accepted.append(str(sent["status"]))
    if not accepted:
        return Verdict(False, f"O3: none of {len(writes)} legal transitions was accepted")
    if len(set(accepted)) > 1:
        targets = ", ".join(sorted(set(accepted)))
        return Verdict(
            False, f"O3: mutually exclusive transitions were both accepted ({targets})"
        )
    return Verdict(True, f"O3: state and claims agree (status={status}, active={len(active)})")


def o7_exclusive_targets_are_serialised(observations: Sequence[Observation]) -> Verdict:
    """O7: two transitions aimed at *different* target statuses cannot both land.

    The T8 class (order of states): `POST /tasks/{id}/complete` and
    `PATCH /tasks/{id}` both move one row, and each path decides on its own
    whether the move is allowed. If both answer 2xx, one caller was told its
    transition happened and then had it overwritten — the client can never
    learn which. Unlike O3 this needs no side table: the probe says what each
    write intended (``payload={"status": ...}``) and reads the task back.

    Judgement is on the codes and the read-back, not on the model; a probe
    that aimed at one target or forgot the read-back is `env`.
    """
    writes = [o for o in observations if o.check == "write"]
    if len(writes) < 2:
        return Verdict(False, "O7: the probe tagged fewer than two write observations", env=True)
    readback = next((o for o in reversed(observations) if o.check == "readback"), None)
    if readback is None:
        return Verdict(False, "O7: the probe must read the row back", env=True)
    if not readback.ok_status:
        return Verdict(
            False, f"O7: {readback.method} {readback.path} answered {readback.status}", env=True
        )
    state = _json_object(readback.payload)
    if state is None:
        return Verdict(False, "O7: the read-back payload is not a JSON object", env=True)
    status = state.get("status")
    if not isinstance(status, str) or not status:
        return Verdict(False, "O7: the read-back payload has no status", env=True)

    intended: list[str] = []
    accepted: list[str] = []
    for write in writes:
        sent = _json_object(write.payload)
        if sent is None:
            return Verdict(False, "O7: a write payload is not a JSON object", env=True)
        target = sent.get("status")
        if not isinstance(target, str) or not target:
            return Verdict(False, "O7: a write payload carries no status target", env=True)
        intended.append(target)
        if write.ok_status:
            accepted.append(target)
    if len(set(intended)) < 2:
        return Verdict(False, "O7: the probe did not aim at two exclusive targets", env=True)

    if len(accepted) >= 2:
        targets = ", ".join(sorted(set(accepted)))
        return Verdict(
            False,
            f"O7: both exclusive targets were accepted ({targets}) and the row reads "
            f"'{status}' — one acknowledged transition was overwritten",
        )
    if len(accepted) == 1 and accepted[0] != status:
        return Verdict(
            False,
            f"O7: the accepted target '{accepted[0]}' is not visible (row reads '{status}')",
        )
    return Verdict(True, f"O7: at most one transition landed (status={status})")


ORACLES: dict[str, Oracle] = {
    "O1": o1_created_row_is_visible,
    "O2": o2_accepted_changes_are_visible,
    "O3": o3_mutually_exclusive_transitions,
    "O4": o4_exactly_one_unique_create,
    "O5": o5_exactly_one_claim,
    "O6": o6_success_then_visible,
    "O7": o7_exclusive_targets_are_serialised,
}
