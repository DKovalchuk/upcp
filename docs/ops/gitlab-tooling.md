# GitLab Tooling — Inventory and Usage Map

> Project: UPCP | Instance: self-hosted **GitLab CE 19.2.4** (`enterprise: false`)
> at `http://gitlab.local:8929`, project id `10` | Probed: 2026-11-13
> Source: read-only API probe (`GET`/GraphQL `query`) — evidence in §7

This is the map of what our GitLab actually offers, what is absent on CE, and
how each capability fits our processes. It exists so that we stop re-deriving
limits per task and stop building parallel mechanisms where GitLab already has
one (issues, artifacts, notes, schedules, environments).

## 1. Instance facts

| Fact | Value | Consequence |
|------|-------|-------------|
| Version / edition | CE 19.2.4, `enterprise: false` | All Premium features are absent: merge trains, approval rules, epics, iterations, DORA, insights, code-review analytics, Pages |
| Merge method | `merge`, squash **off** | Merge commits keep batch/MR provenance — used for perf attribution |
| Pipeline requirement | `only_allow_merge_if_pipeline_succeeds: true` | MR tier must stay green; no `--no-verify`-style bypass |
| Runner | docker executor with host `/var/run/docker.sock` | CI jobs act on the same daemon as dev/test stacks |
| Registry | `registry.gitlab.local:5050` | Image tags per branch (`dev`, `stage`) are the deploy contract |
| Pipeline schedules | id `1` — nightly `develop`, `QUALITY_PROFILE=full` (03:00 MSK) | The "slow tier" already exists; extend it, don't add a second scheduler |
| CI variables | exist; **never** read or print their values | Secrets stay in GitLab UI only |

## 2. Available capabilities (probed, HTTP 200)

| Capability | API | Current usage | Recommended usage |
|------------|-----|---------------|-------------------|
| Issues / work items | `GET /projects/:id/issues`; GraphQL `project { workItems }` | 1 open roadmap issue | Journal/assessment issues, backlog intents; GraphQL only when work-item typing is needed |
| Labels | `GET /projects/:id/labels` (`devops`, `security` exist) | Ad-hoc | Standard label set per process (`perf`, `perf-alert`, `quality`, `infra`); automate via API in the agent |
| Milestones | `GET /projects/:id/milestones` | Empty | Optional grouping for roadmap/audit issues; not a replacement for `PROJECT_STATUS.md` |
| Boards | `GET /projects/:id/boards` | None configured | Skip until issue volume justifies it; docs/planning stay authoritative |
| Releases | `GET /projects/:id/releases` | Unused (0.x, no tags by policy) | Keep unused until 1.0; `CHANGELOG.md` remains the release record |
| Environments + deployments | `GET /projects/:id/environments`, `/deployments` | `dev` environment present | Useful for deploy provenance; do not introduce deploy approvals (Premium) |
| Pipeline schedules | `GET /projects/:id/pipeline_schedules` | Nightly gate id 1 | Reuse for any recurring CI tier (e.g., weekly perf digest), not Qwen cron for CI work |
| Webhooks | `GET /projects/:id/hooks` | None | Optional later for push-driven agents; today the agent polls the API |
| MR notes / discussions | `GET/POST /projects/:id/merge_requests/:iid/notes` | Used by humans/CI bots | **Perf assessment on merged MRs** (SPEC-0035) |
| Issue notes / links / time tracking | `.../issues/:iid/notes`, `/links`, `/time_stats` | Ad-hoc | Rolling journal issue for assessments; links to merged MRs |
| Job artifacts + jobs API | `GET /projects/:id/jobs`, `/jobs/:job_id/artifacts` | 30-day artifacts (quality report, suite results) | **Transport for perf history** between pipelines (SPEC-0035 D5) |
| Packages + container registry | `/packages`, registry | Registry in use | No change |
| Protected branches | `GET /projects/:id/protected_branches` | `develop` protected (Maintainer) | Keep; no direct pushes |
| Snippets / wiki | `/snippets`, `/wikis` | Empty | Do not use for docs (repo `docs/` is the KB, TASK-0200) |
| Badges / feature flags | `/badges`, `/feature_flags` | Empty | Feature flags: only if a runtime toggle is needed; not for CI policy |
| KAS (Kubernetes agent) | `kas.enabled: true` | Unused | Out of scope |

## 3. Absent capabilities (HTTP 404 or CE-gated)

| Capability | Probe | Reality |
|------------|-------|---------|
| Work items REST API | `GET /projects/10/work_items` → 404 | Work items exist in UI/GraphQL only; use `issues` REST for automation |
| Iterations | `/iterations` → 404 | Premium; use milestones/labels |
| Insights / DORA / code-review analytics | 404 | Premium; we compute our own metrics from `pipelines`/`jobs` APIs |
| GitLab Pages | `/pages` → 404 | Not enabled; reports are artifacts/issue notes |
| Service desk | disabled | Not needed |
| Merge trains, approval rules, deployment approvals, epics | CE has no such APIs | Merging stays `merge_when_pipeline_succeeds` + explicit verification that the merge landed |

## 4. Usage map by process

| Process | GitLab tool | Home document |
|---------|-------------|---------------|
| Planning / roadmap | Issues + labels + (rarely) milestones | `PROJECT_STATUS.md`, `docs/planning/` |
| Task / spec flow | Repo files (`specs/`, `design/`, `tasks/`) + MR descriptions | `docs/04-spec-flow.md` |
| MR review | MR discussions/notes; pipeline gates | `docs/10-git-conventions.md` |
| Batch merges | Batch MR + member MRs retargeted | `docs/ops/merge-batches.md` |
| Quality gates | `quality:gate` job, artifacts (`quality-report.*`, suite results) | `docs/ops/ci-quality-gates.md` |
| Performance assessment | `perf:verdict` artifacts → event gate → one Telegram report (no GitLab notes) | `docs/ops/perf-review-agent.md` (TASK-0305) |
| Releases / versioning | `CHANGELOG.md` + `VERSIONING.md`; releases API intentionally unused pre-1.0 | `VERSIONING.md` |
| Docs / knowledge | Repo `docs/` + generated contracts; wiki/snippets unused | `docs/INDEX.md` |
| Automation | Pipeline schedules for CI; GitLab-channel agent (todos) for interactive work | `docs/ops/perf-review-agent.md` |

## 5. Automation patterns we standardize on

1. **Token**: PAT/project access token with `read_api` + `api`; supplied via
   environment (`GITLAB_TOKEN`), never in code, specs, logs, or prompts.
2. **Transport between pipelines = job artifacts** (`perf-history.json` in
   `perf:verdict`); `GET /projects/:id/jobs/artifacts/:ref/raw/:file?job=...`
   returns the newest successful artifact on the branch.
3. **Durable communication = notes** (issue journal + merged-MR notes), not
   snippets or wiki pages.
4. **Interactive agent access = GitLab channel** (polls `/todos`, dispatches
   `mentioned` / `build_failed`), with `groups["*"].senders: allowlist`.
5. **CI-tier automation belongs to pipeline schedules**, not to laptop cron.
6. **Never** fetch or echo CI variable values through the API.

## 6. Cautions

- **Confidential notes**: a GitLab-channel agent processes internal note text
  but answers publicly — do not @mention the bot in confidential notes.
- **Merge evidence**: after arming `merge_when_pipeline_succeeds`, verify
  `state: merged` + `merge_commit_sha` + `git ls-remote` — the platform gives
  no merge-train guarantees on CE.
- **Artifact latency**: artifacts of the *current* pipeline are not complete
  while it runs; "previous run" always means the newest successful job on the
  branch.
- **No work-item REST**: any automation over work items must use GraphQL or
  plain issues.

## 7. Probe evidence (2026-11-13, project 10)

```text
200  /version                                   -> 19.2.4, enterprise:false
200  /projects/10                               -> merge_method=merge, only_allow_merge_if_pipeline_succeeds=true
200  /projects/10/issues?state=all              -> issues present
200  /projects/10/labels                        -> devops, security, ...
200  /projects/10/milestones                    -> []
200  /projects/10/boards                        -> []
200  /projects/10/releases                      -> []
200  /projects/10/environments                  -> dev
200  /projects/10/deployments                   -> present
200  /projects/10/pipeline_schedules            -> id 1 (nightly gate)
200  /projects/10/hooks                         -> []
200  /projects/10/protected_branches            -> develop (Maintainer)
200  /projects/10/pipelines                     -> pipeline records (sha/ref/status)
200  /projects/10/jobs                          -> job records (name/stage/artifacts)
200  /projects/10/issues/1/notes                -> notes present
200  /projects/10/merge_requests/148/discussions-> notes present
200  /projects/10/issues/1/links                -> []
200  /projects/10/issues/1/time_stats           -> no time spent
200  /projects/10/feature_flags                 -> []
200  /projects/10/badges                        -> []
200  /projects/10/snippets, /wikis, /packages   -> available
200  /api/graphql { project { workItems } }     -> work item nodes (issue-backed)
404  /projects/10/work_items                    -> absent (REST)
404  /projects/10/iterations                    -> absent (Premium)
404  /projects/10/insights                      -> absent (Premium)
404  /projects/10/dora/metrics                  -> absent (Premium)
404  /projects/10/analytics/code_review         -> absent (Premium)
404  /projects/10/pages                         -> absent
```
