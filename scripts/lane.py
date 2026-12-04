"""Lane registry and enforcement for parallel work (TASK-0300, SPEC-0038 draft).

A lane is an independent stream of work: it owns paths, a reserved task-id
range, its own stand and its own journal. `parallel/lanes.yaml` is the single
source of truth; this module makes it enforceable:

    python scripts/lane.py list
    python scripts/lane.py which tests/race/runner.py
    python scripts/lane.py check --base origin/develop
    python scripts/lane.py worktree add race 228 parallel-lanes --slug parallel-lanes
    python scripts/lane.py journal add race "находка: ..."

`check` fails on a foreign path or a task id from another lane, fails on an
unowned path inside a `must_own` area (TASK-0304: code must have a named owner,
silence is not an answer), warns on shared/unowned paths elsewhere, and warns
when the base is stale (a stale base silently swallows a branch's own commits).
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = REPO_ROOT / "parallel" / "lanes.yaml"
BRANCH_TASK_RE = re.compile(r"TASK-(\d{3,4})")
SPEC_RE = re.compile(r"SPEC-\d{4}")
SLOT_SIZE = 10


class LaneError(Exception):
    """Registry or configuration problem — not a policy violation."""


@dataclass(frozen=True)
class Slot:
    """A reserved number block for one spec (or a lane's tail for non-spec work)."""

    reserved: tuple[int, int]
    spec: str | None = None
    tail: bool = False

    def owns(self, task_id: int) -> bool:
        low, high = self.reserved
        return low <= task_id <= high


@dataclass(frozen=True)
class Lane:
    name: str
    title: str
    reserved: tuple[int, int]
    paths: tuple[str, ...]
    extra_tasks: frozenset[int]
    journal: str
    stand: str
    branches: tuple[str, ...] = ()
    excluded: frozenset[int] = frozenset()
    slots: tuple[Slot, ...] = ()

    def owns_task(self, task_id: int) -> bool:
        low, high = self.reserved
        if task_id in self.extra_tasks:
            return True
        return low <= task_id <= high and task_id not in self.excluded


@dataclass(frozen=True)
class Registry:
    lanes: dict[str, Lane]
    shared: frozenset[str]
    neutral: frozenset[str] = frozenset()
    # Areas where an unowned path is an error, not a warning (TASK-0304).
    must_own: frozenset[str] = frozenset()


@dataclass
class Result:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _matches(path: str, pattern: str) -> bool:
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(f"{base}/")
    return fnmatch.fnmatch(path, pattern)


def load_registry(path: Path | str = DEFAULT_REGISTRY) -> Registry:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    shared = tuple(raw.get("shared") or ())
    if len(shared) != len(set(shared)):
        raise LaneError(f"duplicate shared file in {path}")

    lanes: dict[str, Lane] = {}
    for name, item in (raw.get("lanes") or {}).items():
        low, high = item["reserved"]
        if low > high:
            raise LaneError(f"lane '{name}': reserved range [{low}, {high}] is inverted")
        lane = Lane(
            name=name,
            title=item.get("title", name),
            reserved=(int(low), int(high)),
            paths=tuple(item.get("paths") or ()),
            extra_tasks=frozenset(int(t) for t in item.get("extra_tasks") or ()),
            journal=item.get("journal", f"docs/ops/journal/{name}.md"),
            stand=item.get("stand", "none"),
            branches=tuple(item.get("branches") or ()),
            excluded=frozenset(int(t) for t in item.get("exclude") or ()),
            slots=tuple(_parse_deslot(entry, name) for entry in item.get("slots") or ()),
        )
        if not lane.paths:
            raise LaneError(f"lane '{name}': no paths declared")
        lanes[name] = lane

    neutral = frozenset(raw.get("neutral") or ())
    must_own = frozenset(raw.get("must_own") or ())
    _reject_overlaps(lanes)
    _validate_slots(lanes)
    return Registry(lanes=lanes, shared=frozenset(shared), neutral=neutral, must_own=must_own)


def _parse_deslot(entry: dict, lane_name: str) -> Slot:
    if "range" not in entry:
        raise LaneError(f"lane '{lane_name}': slot without 'range'")
    low, high = entry["range"]
    spec = entry.get("spec")
    tail = bool(entry.get("tail"))
    if not tail and not spec:
        raise LaneError(f"lane '{lane_name}': slot [{low}, {high}] needs 'spec' or 'tail: true'")
    if tail and spec:
        raise LaneError(f"lane '{lane_name}': slot [{low}, {high}] cannot be both spec and tail")
    return Slot(reserved=(int(low), int(high)), spec=spec, tail=tail)


def _validate_slots(lanes: dict[str, Lane]) -> None:
    for name, lane in lanes.items():
        low, high = lane.reserved
        for slot in lane.slots:
            s_low, s_high = slot.reserved
            if s_low > s_high:
                raise LaneError(f"lane '{name}': slot [{s_low}, {s_high}] is inverted")
            if s_low < low or s_high > high:
                raise LaneError(
                    f"lane '{name}': slot [{s_low}, {s_high}] is outside the lane range [{low}, {high}]"
                )
            for task_id in lane.excluded:
                if slot.owns(task_id):
                    raise LaneError(
                        f"lane '{name}': slot [{s_low}, {s_high}] contains excluded TASK-{task_id:04d}"
                    )
        for index, first in enumerate(lane.slots):
            for second in lane.slots[index + 1 :]:
                if not (
                    first.reserved[1] < second.reserved[0] or second.reserved[1] < first.reserved[0]
                ):
                    raise LaneError(
                        f"lane '{name}': slots {list(first.reserved)} and {list(second.reserved)} overlap"
                    )


def find_slot(registry: Registry, lane: str, task_id: int) -> Slot | None:
    lane_obj = registry.lanes.get(lane)
    if lane_obj is None:
        return None
    return next((slot for slot in lane_obj.slots if slot.owns(task_id)), None)


def allocate_slot(
    registry: Registry, lane: str, spec: str, size: int = SLOT_SIZE
) -> tuple[int, int]:
    """First free block of `size` inside the lane range, aligned to its start."""
    lane_obj = registry.lanes.get(lane)
    if lane_obj is None:
        raise LaneError(f"unknown lane '{lane}'; known lanes: {sorted(registry.lanes)}")
    low, high = lane_obj.reserved
    taken = set(lane_obj.extra_tasks) | set(lane_obj.excluded)
    for other in registry.lanes.values():
        taken |= set(other.extra_tasks)
    for start in range(low, high - size + 2, size):
        block = range(start, start + size)
        end = start + size - 1
        if any(not (slot.reserved[1] < start or end < slot.reserved[0]) for slot in lane_obj.slots):
            continue
        if taken & set(block):
            continue
        return (start, start + size - 1)
    raise LaneError(f"lane '{lane}': no free slot of {size} numbers for {spec}")


def next_free_number(
    registry: Registry, lane: str, spec: str, used: set[int] | frozenset[int] = frozenset()
) -> int:
    lane_obj = registry.lanes.get(lane)
    if lane_obj is None:
        raise LaneError(f"unknown lane '{lane}'; known lanes: {sorted(registry.lanes)}")
    slot = next((item for item in lane_obj.slots if item.spec == spec), None)
    if slot is None:
        raise LaneError(f"lane '{lane}': no slot allocated for {spec}")
    for number in range(slot.reserved[0], slot.reserved[1] + 1):
        if number not in used:
            return number
    raise LaneError(f"lane '{lane}': slot {list(slot.reserved)} for {spec} is full")


def _reject_overlaps(lanes: dict[str, Lane]) -> None:
    """Ranges must not overlap, and every id must have exactly one owner.

    A range may contain an id already granted to another lane only when the
    lane lists it in `exclude` — that is how a later lane adopts a hole left
    by legacy tasks (race 219-239 around perf's 225/226).
    """
    names = sorted(lanes)
    for index, first in enumerate(names):
        for second in names[index + 1 :]:
            a, b = lanes[first], lanes[second]
            if not (a.reserved[1] < b.reserved[0] or b.reserved[1] < a.reserved[0]):
                raise LaneError(
                    f"ranges overlap: {first} {list(a.reserved)}, {second} {list(b.reserved)}"
                )
    for name, lane in lanes.items():
        low, high = lane.reserved
        for task_id in lane.excluded:
            if not low <= task_id <= high:
                raise LaneError(
                    f"lane '{name}': excluded TASK-{task_id:04d} is outside its range {[low, high]}"
                )
            if lane.owns_task(task_id):
                raise LaneError(f"lane '{name}': TASK-{task_id:04d} is both excluded and owned")
        for other in names:
            if other == name:
                continue
            for task_id in lanes[other].extra_tasks:
                if low <= task_id <= high and task_id not in lane.excluded:
                    raise LaneError(
                        f"lane '{name}': range {[low, high]} contains TASK-{task_id:04d} "
                        f"already granted to '{other}' — add it to exclude"
                    )
    for name, lane in lanes.items():
        for task_id in lane.extra_tasks:
            owners = [other for other, item in lanes.items() if item.owns_task(task_id)]
            if len(owners) > 1:
                raise LaneError(
                    f"TASK-{task_id:04d} is claimed by several lanes: {sorted(owners)} "
                    f"(declared in '{name}')"
                )


def parse_task_id(branch: str) -> int | None:
    match = BRANCH_TASK_RE.search(branch or "")
    return int(match.group(1)) if match else None


def resolve_lane(registry: Registry, task_id: int) -> str | None:
    for name, lane in registry.lanes.items():
        if lane.owns_task(task_id):
            return name
    return None


def lane_for_branch(registry: Registry, branch: str) -> str | None:
    """Task id first, then explicit branch globs (spec/track branches)."""
    task_id = parse_task_id(branch)
    if task_id is not None:
        owner = resolve_lane(registry, task_id)
        if owner is not None:
            return owner
    for name, lane in registry.lanes.items():
        if any(fnmatch.fnmatch(branch, pattern) for pattern in lane.branches):
            return name
    return None


def which_owns(registry: Registry, path: str) -> list[str]:
    return sorted(
        name for name, lane in registry.lanes.items() if any(_matches(path, p) for p in lane.paths)
    )


def classify(
    registry: Registry,
    *,
    lane: str,
    task_id: int | None,
    changed: list[str],
    task_spec: str | None = None,
) -> Result:
    if lane not in registry.lanes:
        raise LaneError(f"unknown lane '{lane}'; known lanes: {sorted(registry.lanes)}")
    result = Result()
    if task_id is None:
        result.warnings.append("branch carries no TASK-xxxx id — lane ownership is not enforced")
    else:
        owner = resolve_lane(registry, task_id)
        if owner is None:
            result.warnings.append(
                f"TASK-{task_id:04d} belongs to no lane — reserve a range in parallel/lanes.yaml"
            )
        elif owner != lane:
            reserved = registry.lanes[owner].reserved
            result.errors.append(
                f"TASK-{task_id:04d} is outside lane '{lane}' range {list(reserved)} "
                f"(it belongs to '{owner}')"
            )

    if task_id is not None:
        slot = find_slot(registry, lane, task_id)
        if slot is not None:
            if slot.tail:
                pass  # the tail is the designated home for non-spec work
            elif slot.spec and task_spec and slot.spec != task_spec:
                result.errors.append(
                    f"TASK-{task_id:04d} declares {task_spec} but its slot {list(slot.reserved)} "
                    f"belongs to {slot.spec}"
                )
            elif slot.spec and not task_spec:
                result.warnings.append(
                    f"TASK-{task_id:04d} has no '**Spec:**' line — cannot verify slot {slot.spec}"
                )

    for path in changed:
        if any(_matches(path, pattern) for pattern in registry.neutral):
            continue
        if path in registry.shared:
            result.warnings.append(f"{path}: shared file — edit only your lane's entry")
            continue
        owners = which_owns(registry, path)
        if not owners:
            area = next((p for p in sorted(registry.must_own) if _matches(path, p)), None)
            if area is not None:
                result.errors.append(
                    f"{path}: unowned path in a must-own area ({area}) — declare it in your "
                    f"lane or add a folder glob to parallel/lanes.yaml"
                )
            else:
                result.warnings.append(f"{path}: unowned path — add it to a lane or to shared")
        elif lane not in owners:
            result.errors.append(f"{path}: owned by lane(s) {owners}, not '{lane}'")
    return result


def _git(*args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    if completed.returncode != 0:
        raise LaneError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")
    return completed.stdout.strip()


def _used_task_ids() -> set[int]:
    used: set[int] = set()
    for path in (REPO_ROOT / "tasks").glob("TASK-*.md"):
        task_id = parse_task_id(path.name)
        if task_id is not None:
            used.add(task_id)
    return used


def _task_spec(task_id: int) -> str | None:
    matches = sorted((REPO_ROOT / "tasks").glob(f"TASK-{task_id:04d}-*.md"))
    if not matches:
        return None
    for line in matches[0].read_text(encoding="utf-8").splitlines():
        if line.startswith("**Spec:**"):
            found = SPEC_RE.search(line)
            return found.group(0) if found else None
    return None


def _changed_files(base: str) -> list[str]:
    output = _git("diff", "--name-only", f"{base}...HEAD")
    return [line for line in output.splitlines() if line]


def _stale_base_warning(base: str) -> str | None:
    try:
        _git("merge-base", "--is-ancestor", base, "HEAD")
    except LaneError:
        return f"base {base} is not an ancestor of HEAD — rebase before opening an MR"
    return None


def cmd_list(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    print(f"{'lane':10} {'tasks':12} {'stand':22} title")
    for name, lane in registry.lanes.items():
        low, high = lane.reserved
        legacy = f" +{len(lane.extra_tasks)}" if lane.extra_tasks else ""
        print(f"{name:10} {f'{low}-{high}{legacy}':12} {lane.stand:22} {lane.title}")
    print(f"shared: {', '.join(sorted(registry.shared))}")
    print(f"neutral: {', '.join(sorted(registry.neutral))}")
    if registry.must_own:
        print(f"must-own (unowned path is an error): {', '.join(sorted(registry.must_own))}")
    stands = [(name, lane.stand) for name, lane in registry.lanes.items() if lane.stand != "none"]
    if stands:
        print("stand lifecycle: raise it for one check, tear it down right after")
        for name, stand in stands:
            print(f"stand {stand}: raise it for one check, tear it down right after ({name} lane)")
    return 0


def _slot_row(lane: Lane) -> str:
    if not lane.slots:
        return "—"
    parts = []
    for slot in lane.slots:
        low, high = slot.reserved
        label = "tail" if slot.tail else (slot.spec or "?")
        parts.append(f"{low}-{high}:{label}")
    return ", ".join(parts)


def cmd_slot(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    if args.action == "list":
        for name, lane in registry.lanes.items():
            print(f"{name:10} {_slot_row(lane)}")
        return 0
    block = allocate_slot(registry, args.lane, args.spec)
    print(f"lane {args.lane}: slot {block[0]}-{block[1]} for {args.spec}")
    print("add it to parallel/lanes.yaml:")
    print(f"      - {{range: [{block[0]}, {block[1]}], spec: {args.spec}}}")
    return 0


def cmd_seat(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    used = _used_task_ids()
    number = next_free_number(registry, args.lane, args.spec, used)
    print(f"next free: TASK-{number:04d} ({args.spec}, lane {args.lane})")
    return 0


def cmd_which(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    owners = which_owns(registry, args.path)
    print(", ".join(owners) if owners else "unowned")
    return 0 if owners else 1


def cmd_check(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    branch = args.branch or _git("rev-parse", "--abbrev-ref", "HEAD")
    task_id = parse_task_id(branch)
    lane = args.lane or lane_for_branch(registry, branch)
    if lane is None:
        print(f"lane: unknown for {branch} — no ownership check, reserve a range in the registry")
        return 0

    changed = args.files if args.files else _changed_files(args.base)
    task_spec = _task_spec(task_id) if task_id is not None else None
    result = classify(registry, lane=lane, task_id=task_id, changed=changed, task_spec=task_spec)
    stale = _stale_base_warning(args.base)
    if stale:
        result.warnings.append(stale)

    print(f"lane={lane} branch={branch} task={task_id} files={len(changed)} base={args.base}")
    for warning in result.warnings:
        print(f"WARN  {warning}")
    for error in result.errors:
        print(f"ERROR {error}")
    print("lane check: " + ("OK" if result.ok else f"FAILED ({len(result.errors)} error(s))"))
    return 0 if result.ok else 1


def cmd_worktree(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    lane = registry.lanes.get(args.lane)
    if lane is None:
        raise LaneError(f"unknown lane '{args.lane}'; known lanes: {sorted(registry.lanes)}")
    if not lane.owns_task(args.task_id):
        low, high = lane.reserved
        raise LaneError(
            f"TASK-{args.task_id:04d} is outside lane '{lane.name}' range [{low}, {high}]"
        )

    slug = args.slug or "work"
    branch = f"{args.type}/TASK-{args.task_id:04d}-{slug}"
    target = REPO_ROOT.parent / f"upcp-{lane.name}-{args.task_id}"
    if target.exists():
        raise LaneError(f"worktree target already exists: {target}")

    _git("fetch", "--quiet", "origin")
    behind = int(_git("rev-list", "--count", f"HEAD..{args.base}") or 0)
    _git("worktree", "add", "-b", branch, str(target), args.base)
    lane.journal  # noqa: B018 - journals are created by `journal add`
    print(f"worktree: {target}")
    print(f"branch:   {branch} (based on {args.base}; {behind} commit(s) behind locally)")
    print(f"lane:     {lane.name} ({lane.title}), stand {lane.stand}")
    print(f"next:     cd {target} && python scripts/lane.py check --base {args.base}")
    return 0


def cmd_journal(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    lane = registry.lanes.get(args.lane)
    if lane is None:
        raise LaneError(f"unknown lane '{args.lane}'; known lanes: {sorted(registry.lanes)}")
    path = REPO_ROOT / lane.journal
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"- {stamp} — {args.text}\n")
    print(f"journal: {lane.journal}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parallel-work lanes (TASK-0300)")
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show lanes, ranges, stands")

    which = sub.add_parser("which", help="who owns a path")
    which.add_argument("path")

    check = sub.add_parser("check", help="enforce lane ownership on the current branch")
    check.add_argument("--lane", default=None)
    check.add_argument("--branch", default=None)
    check.add_argument("--base", default="origin/develop")
    check.add_argument("--files", nargs="*", default=None)

    worktree = sub.add_parser("worktree", help="create an isolated worktree for a lane task")
    worktree.add_argument("lane")
    worktree.add_argument("task_id", type=int)
    worktree.add_argument("--slug", default=None)
    worktree.add_argument("--type", default="feature")
    worktree.add_argument("--base", default="origin/develop")

    slot = sub.add_parser("slot", help="allocate and list task-number slots")
    slot.add_argument("action", choices=["new", "list"])
    slot.add_argument("lane", nargs="?", default=None)
    slot.add_argument("spec", nargs="?", default=None)

    seat = sub.add_parser("seat", help="next free task number inside a spec slot")
    seat.add_argument("lane")
    seat.add_argument("spec")

    journal = sub.add_parser("journal", help="append a line to the lane journal")
    journal.add_argument("action", choices=["add"])
    journal.add_argument("lane")
    journal.add_argument("text")

    args = parser.parse_args(argv)
    handlers = {
        "list": cmd_list,
        "which": cmd_which,
        "check": cmd_check,
        "slot": cmd_slot,
        "seat": cmd_seat,
        "worktree": cmd_worktree,
        "journal": cmd_journal,
    }
    try:
        return handlers[args.command](args)
    except LaneError as exc:
        print(f"lane: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
