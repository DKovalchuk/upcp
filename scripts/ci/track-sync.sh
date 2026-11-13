#!/usr/bin/env bash
# Track freshness gate — SPEC-0032 / DESIGN-0032, TASK-0196.
#
# A track/<epic> branch must contain the current develop. Drift is measured
# from the OLDEST develop commit missing on the track: that is when the
# unsynchronised window started (merge-base age would flag a quiet develop
# even right after a sync).
#
# Exit codes: 0 = fresh or within the grace window, 1 = sync required,
# 2 = usage/environment error. TRACK_SYNC_MAX_AGE_HOURS (default 48) and
# TRACK_SYNC_NOW (epoch, for tests) are honoured only outside CI: an MR can
# edit its own pipeline variables, so a CI run always uses the real clock.
# The self-test opts in with TRACK_SYNC_SELFTEST=1.

set -euo pipefail

REPORT="${TRACK_SYNC_REPORT:-}"

ci_controlled() {
  [ -n "${CI:-}" ] && [ "${TRACK_SYNC_SELFTEST:-}" != "1" ]
}

resolve_limits() {
  if ci_controlled; then
    MAX_DRIFT_HOURS=48
    NOW=$(date +%s)
  else
    MAX_DRIFT_HOURS="${TRACK_SYNC_MAX_AGE_HOURS:-48}"
    NOW="${TRACK_SYNC_NOW:-$(date +%s)}"
  fi
}

say() { printf 'sync: %s\n' "$*"; }

fetch_ref() {
  local ref="$1"
  git fetch --no-tags origin "+refs/heads/${ref}:refs/remotes/origin/${ref}" >/dev/null 2>&1
}

subject_ref() {
  if [ -n "${CI_MERGE_REQUEST_SOURCE_BRANCH_NAME:-}" ]; then
    fetch_ref "$CI_MERGE_REQUEST_SOURCE_BRANCH_NAME"
    printf 'origin/%s' "$CI_MERGE_REQUEST_SOURCE_BRANCH_NAME"
  else
    printf 'HEAD'
  fi
}

check() {
  local ref="$1" branch="$2" behind oldest drift msg status
  behind=$(git rev-list --count "${ref}..origin/develop")
  if [ "$behind" -eq 0 ]; then
    msg="ok age=0h behind=0"
    status=0
  else
    oldest=$(git log --format=%ct "${ref}..origin/develop" | sort -n | sed -n '1p')
    if [ -z "$oldest" ]; then
      say "error: cannot read develop history (shallow clone?)"
      return 2
    fi
    drift=$(( (NOW - oldest) / 3600 ))
    if [ "$drift" -gt "$MAX_DRIFT_HOURS" ]; then
      msg="required age=${drift}h behind=${behind} — merge origin/develop into ${branch}"
      status=1
    else
      msg="pending age=${drift}h behind=${behind} — sync before the slice MR"
      status=0
    fi
  fi
  say "$msg"
  if [ -n "$REPORT" ]; then printf '%s\n' "$msg" > "$REPORT"; fi
  return "$status"
}

main() {
  local ref branch
  fetch_ref develop
  ref=$(subject_ref)
  branch="${CI_MERGE_REQUEST_SOURCE_BRANCH_NAME:-${CI_COMMIT_BRANCH:-$(git branch --show-current)}}"
  check "$ref" "$branch" || exit 1
}

self_test() {
  local tmp now pass=0 total=3
  now=$(date +%s)
  MAX_DRIFT_HOURS=48
  NOW=$now
  tmp=$(mktemp -d)
  # shellcheck disable=SC2064
  trap "rm -rf '$tmp'" EXIT
  export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com
  export GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
  now=$(date +%s)

  git init -q --bare "$tmp/origin.git"
  git init -q "$tmp/work"
  cd "$tmp/work"
  git remote add origin "$tmp/origin.git"
  git symbolic-ref HEAD refs/heads/develop
  GIT_COMMITTER_DATE="@$((now - 864000)) +0000" \
    git commit -q --allow-empty -m base
  git push -q origin develop

  git checkout -q -b track
  check HEAD track >/dev/null && pass=$((pass + 1))

  GIT_COMMITTER_DATE="@$((now - 3600)) +0000" \
    git commit -q --allow-empty -m recent
  git push -q origin develop
  git checkout -q track
  # Behind, but drift started one hour ago: within the 48 h grace window.
  check HEAD track >/dev/null && pass=$((pass + 1))

  git checkout -q develop
  GIT_COMMITTER_DATE="@$((now - 259200)) +0000" \
    git commit -q --allow-empty -m stale
  git push -q origin develop
  git checkout -q track
  if check HEAD track >/dev/null; then
    :
  else
    pass=$((pass + 1))
  fi

  if [ "$pass" -eq "$total" ]; then
    printf 'self-test: %s/%s passed\n' "$pass" "$total"
    return 0
  fi
  printf 'self-test: %s/%s passed\n' "$pass" "$total"
  return 1
}

assert_sha() {
  local head expected="${CI_COMMIT_SHA:-}"
  if ! head=$(git rev-parse HEAD 2>/dev/null); then
    say "error: not a git checkout"
    return 2
  fi
  if [ -z "$expected" ]; then
    say "error: CI_COMMIT_SHA is not set"
    return 2
  fi
  say "sha=${head} expected=${expected}"
  if [ "$head" != "$expected" ]; then
    say "error: HEAD differs from the pipeline commit; refusing to gate another tree"
    return 1
  fi
}

effective_values() {
  printf 'effective: max_drift_hours=%s now=%s\n' "$MAX_DRIFT_HOURS" "$NOW"
}

resolve_limits

case "${1:-}" in
  --self-test) self_test ;;
  --assert-sha) assert_sha ;;
  --effective-values) effective_values ;;
  "") main ;;
  *) say "usage: $0 [--self-test|--assert-sha|--effective-values]"; exit 2 ;;
esac
