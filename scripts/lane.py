"""Lane registry and enforcement for parallel work (TASK-0300, SPEC-0038 draft).

A lane is an independent stream of work: it owns paths, a reserved task-id
range, its own stand and its own journal. `parallel/lanes.yaml` is the single
source of truth; this module makes it enforceable:

    python scripts/lane.py list
    python scripts/lane.py which tests/race/runner.py
    python scripts/lane.py check --base origin/develop
    python scripts/lane.py worktree add race 228 parallel-lanes --slug parallel-lanes
    python scripts/lane.py journal add race "находка: ..."

`check` fails on a foreign path or a task id from another lane, warns on
shared/unowned paths, and warns when the base is stale (a stale base silently
swallows a branch's own commits).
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


class LaneError(Exception):
    """Registry or configuration problem — not a policy violation."""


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
        )
        if not lane.paths:
            raise LaneError(f"lane '{name}': no paths declared")
        lanes[name] = lane

    neutral = frozenset(raw.get("neutral") or ())
    _reject_overlaps(lanes)
    return Registry(lanes=lanes, shared=frozenset(shared), neutral=neutral)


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


def classify(registry: Registry, *, lane: str, task_id: int | None, changed: list[str]) -> Result:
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

    for path in changed:
        if any(_matches(path, pattern) for pattern in registry.neutral):
            continue
        if path in registry.shared:
            result.warnings.append(f"{path}: shared file — edit only your lane's entry")
            continue
        owners = which_owns(registry, path)
        if not owners:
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
    result = classify(registry, lane=lane, task_id=task_id, changed=changed)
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

    journal = sub.add_parser("journal", help="append a line to the lane journal")
    journal.add_argument("action", choices=["add"])
    journal.add_argument("lane")
    journal.add_argument("text")

    args = parser.parse_args(argv)
    handlers = {
        "list": cmd_list,
        "which": cmd_which,
        "check": cmd_check,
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
