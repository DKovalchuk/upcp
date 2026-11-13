#!/usr/bin/env bash
# Gate for the durable perf-review Scheduled Task (SPEC-0035 / TASK-0217).
#
# Runs outside the model at every fire and prints only when unprocessed
# verdict artifacts exist; a silent exit 0 skips the turn entirely.
# PATH-independent on purpose: the daemon environment may have no `python`
# (only `python3`), so prefer the project venv and fall back to python3.

set -euo pipefail

cd "$(dirname "$0")/.."

# The token is never printed; fall back to the git credential store so the
# gate works in any Qwen Code session without manual env setup.
if [ -z "${GITLAB_TOKEN:-}" ] && command -v git >/dev/null 2>&1; then
  GITLAB_TOKEN="$(printf 'protocol=http\nhost=gitlab.local\nport=8929\n\n' \
    | git credential fill 2>/dev/null | sed -n 's/^password=//p')"
  export GITLAB_TOKEN
fi

PYTHON="${PERF_REVIEW_PYTHON:-}"
if [ -z "$PYTHON" ]; then
  if [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

exec "$PYTHON" scripts/perf_review.py gate \
  --state "${PERF_REVIEW_STATE:-.qwen/state/perf-review.json}"
