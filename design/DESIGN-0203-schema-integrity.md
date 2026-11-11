# DESIGN-0203 — Schema integrity: duplicate FKs and reversible migrations

**Spec:** — (findings audit; parent `specs/SPEC-0032` not applicable)
**Task:** `tasks/TASK-0203-schema-integrity-migrations.md`
**Level:** feature
**Status:** approved
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-11 — "Поехали."

> Contracts and decisions only. Code snippets are limited to contracts and
> ≤ 10 lines.

## 1. Current state

### 1.1 Code map (verified against real files and live DBs 2026-11-11)

| File | Key lines | Responsibility |
|------|-----------|----------------|
| `backend/alembic/versions/0019_add_indexes_ondelete.py` | 28–59 indexes; 62–98 FK re-add; 100–145 downgrade | adds ON DELETE FKs + 17 indexes |
| `backend/alembic/versions/0008_add_fk_indexes.py` | downgrade 30–41 | drops indexes without `if_exists` |
| `backend/alembic/versions/0021_add_evidence_file_fields.py` | upgrade/downgrade | adds `evidence.file_*` (512) |
| `backend/alembic/versions/0023_add_evidence_file_fields.py` | upgrade 17–33; downgrade 35–38 | widens to 1024; rollback drops all `file_*` |
| `backend/alembic/versions/0016_add_notifications.py` | 19–35 | `notification.user_id varchar(255)`, no FK |
| `backend/alembic/versions/0018_add_agent_inbox_events.py` | 18–38 | `agent_inbox_event.task_id varchar(36)`, no FK |
| `alembic.ini` | 8 | `script_location = backend/alembic` |

### 1.2 Live data verified

| Check | dev (`upcp-dev-db-1`) | stage (`upcp-stage-db-1`) |
|-------|------------------------|---------------------------|
| alembic head | 0023 | 0023 |
| FK constraints total / named `fk_*` | 70 / **26** | 70 / **26** |
| Duplicate pairs (same table+columns) | **26** (e.g. `task_feature_id_fkey` + `fk_task_feature_id_feature`) | 26 |
| `notification` orphans (`user_id` not in `user_account`) | **39** | **0** |
| `max(length(notification.user_id))` | 36 | 36 |
| `agent_inbox_event.task_id` non-null rows | 0 | not checked |
| `user_account.id` / `task.id` | `varchar(36)` | `varchar(36)` |

### 1.3 Flow in plain language

A fresh `alembic upgrade head` runs 0001→0023. 0019 drops a constraint named
`fk_<table>_<col>_<ref>`, but Postgres/SQLAlchemy named the original
`<table>_<col>_fkey`, so the drop misses and 0019 **adds a second FK** on the
same column. Every database ends at 0023 with two FKs per affected column.
Downgrades are untested: 0019 drops indexes that 0008 owns, 0023 drops
columns that 0021 owns, and 0008 drops indexes without `if_exists`.

### 1.4 Existing tests

`backend:migrations` runs `alembic upgrade head` on an empty DB; no
integrity or reversibility assertions. No test inspects `pg_constraint`.

### 1.5 Relevant smells

- Duplicate FKs double FK triggers and re-validate on every write.
- `notification.user_id` is `varchar(255)` while `user_account.id` is
  `varchar(36)`; adding an FK requires a type change.
- 39 orphan notifications on dev make a plain FK with validation fail.
- Migration history is applied everywhere; editing `upgrade()` cannot fix
  existing DBs, so the fix must be a new revision.

## 2. Target design

### 2.1 Components and responsibilities

1. **`0024_normalize_fk_integrity.py`** (new head):
   - normalizes the 26 duplicated FKs: drop both the default
     `<table>_<col>_fkey` and the added `fk_<table>_<col>_<ref>`, then add
     one canonical `fk_…` with the ON DELETE from 0019’s fixed list;
   - narrows `notification.user_id` to `varchar(36)` and adds
     `fk_notification_user_id_user_account` (`ON DELETE CASCADE`) as
     **NOT VALID**; validates it only when no orphans exist;
   - adds `fk_agent_inbox_event_task_id_task` (`ON DELETE SET NULL`) and
     `ix_agent_inbox_event_task_id`, validating it;
   - `downgrade()` drops the named FKs added by 0024, restores a plain
     default-named FK only if the column has none, and drops the added index.
2. **Safe downgrades** (non-destructive edits of applied migrations):
   - `0008`: `drop_index(..., if_exists=True)`;
   - `0019`: downgrade drops its named constraints and recreates a plain
     default-named FK only when the column has no FK; indexes drop with
     `if_exists`;
   - `0023`: downgrade only narrows `file_path` back to 512 — it does not
     drop columns owned by 0021;
   - `0021`: downgrade drops a column only if it still exists (inspector
     guard; Alembic 1.20 has no `drop_column(if_exists)`).
3. **`scripts/check_schema_integrity.py`**: connects via `DATABASE_URL`,
   fails on duplicate FK definitions, on missing expected FKs, and reports
   NOT VALID constraints. Exit 0/1.
4. **CI**: `backend:migrations` runs upgrade head → integrity check →
   `downgrade 0021` → `upgrade head` → `downgrade 0018` → `upgrade head` →
   integrity check.

### 2.2 Interfaces and contracts

Migration contract (0024, fixed list — no dynamic discovery):

```text
for table, col, ref_table, ref_col, ondelete in FK_LIST_26:
    drop constraint <table>_<col>_fkey if exists
    drop constraint fk_<table>_<col>_<ref_table> if exists
    add constraint fk_<table>_<col>_<ref_table>
        foreign key (col) references ref_table(ref_col) on delete <ondelete>
```

Notification contract:

```text
alter notification.user_id type varchar(36) using user_id::varchar(36)
add constraint fk_notification_user_id_user_account
    foreign key (user_id) references user_account(id) on delete cascade not valid
if orphan_count == 0: validate constraint
```

Integrity checker output: one line per problem
`duplicate_fk: <table>(<columns>) x<n>` / `missing_fk: <table>.<col>` /
`not_valid: <constraint>`; non-zero exit when any problem exists.

### 2.3 Data model and migrations

- No new tables or columns except `ix_agent_inbox_event_task_id`.
- `notification.user_id` narrows 255→36 (verified max length 36 on dev and
  stage).
- 26 FK constraints replaced one-for-one; no ON DELETE semantics change.
- New FKs: notification→user_account (CASCADE, NOT VALID on dirty DBs),
  agent_inbox_event→task (SET NULL).
- Rollback: 0024 downgrade removes its named FKs and index; data untouched.
  39 orphan notifications on dev remain and are handled by TASK-0206.

### 2.4 Main and failure sequences

- **Upgrade on a fresh DB**: 0019 creates duplicates → 0024 collapses them
  to one canonical FK each; notification FK validates because the table is
  empty.
- **Upgrade on dev**: notification FK stays NOT VALID (39 orphans); new
  notifications are still enforced; TASK-0206 deletes/reassigns orphans,
  then `VALIDATE CONSTRAINT`.
- **Upgrade on stage**: no orphans → FK validated in the same run.
- **Downgrade chain**: `0023→0021→head` and `0019→0018→head` pass on an
  empty DB; indexes are dropped with `if_exists`; 0019 downgrade does not
  recreate a duplicate.
- **Partial failure**: 0024 runs in one transaction per Alembic default;
  a failure rolls the revision back. Locks are brief per table.

### 2.5 Config, security, observability

- No new env/flags/secrets. The checker reuses `DATABASE_URL`.
- Logs: migration prints per-table normalization and the orphan decision
  (`validate` vs `not valid: N orphans`) so the deploy log explains state.
- No metric changes; the CI job result is the operational signal.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | Collapse each duplicate pair to one canonical `fk_…` with the 0019 ON DELETE | Keeps intended cascade semantics, removes double triggers |
| D2 | Do not rewrite `0019.upgrade`; fix forward in 0024 | 0019 is applied on dev/stage; history edits cannot repair them |
| D3 | Repair downgrades of 0008/0019/0021/0023 in place | Downgrades must work on empty DBs; no history change affects upgrades |
| D4 | Notification FK is added NOT VALID and validated only when clean | Avoids deleting 39 dev notifications inside a schema migration |
| D5 | Narrow `notification.user_id` to `varchar(36)` | Matches `user_account.id`; max observed value is 36 |
| D6 | `agent_inbox_event.task_id` uses `ON DELETE SET NULL` | Inbox history should survive task deletion; column is nullable |
| D7 | CI checks integrity and reversibility in `backend:migrations` | Empty DB is the cheapest place to prove both |
| D8 | Fixed 26-entry list in 0024, idempotent drops | Deterministic, reviewable; no dynamic SQL guessing |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Keep duplicates and document them | Double FK triggers and no integrity value |
| Delete orphan notifications in 0024 | Destructive for unknown production data |
| Add notification FK without NOT VALID | Migration fails on dev with 39 orphans |
| Squash/reset migration history | Breaks deployed environments |
| Dynamic discovery of duplicate FKs in SQL | Harder to review; misses intended ON DELETE |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Verification | Type | Sign |
|----|--------------|------|------|
| AC1 (no duplicate FK) | `scripts/check_schema_integrity.py` on fresh DB after upgrade head; dev after 0024 | CI-check + live | positive |
| AC2 (downgrades) | `alembic downgrade 0021 && upgrade head`, `downgrade 0018 && upgrade head` in `backend:migrations` | CI-check | negative/boundary |
| AC3 (missing FKs) | checker `missing_fk` assertions; live `pg_constraint` query | CI-check + live | positive |
| AC4 (reversible CI) | same `backend:migrations` job, final integrity check | CI-check | regression |
| AC5 (data safety) | dev: 39 orphans preserved, FK NOT VALID; stage: 0 orphans, FK validated | live | boundary |

### 4.2 Red evidence

`scripts/check_schema_integrity.py` run against the current dev DB before
the migration: expected exit 1 with `duplicate_fk: … x2` ×26 and
`missing_fk: notification.user_id`, `missing_fk: agent_inbox_event.task_id`.
Allowed before approval because it is a verification artifact, not a
migration.

### 4.3 Docs-only exception

Not applicable — schema migration and CI checks.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| 0019 FK list duplicated in 0024 | Yes | Accept: migrations are immutable snapshots; 0024 keeps its own reviewed list |
| 0021/0023 overlap | Yes | Fix 0023 downgrade now; no upgrade rewrite (D2) |
| Checker grows beyond 150 lines | No | Keep it single-purpose |

## 6. Rollout and rollback

1. Run `check_schema_integrity.py` on dev (red) → apply 0024 to dev →
   checker green; verify 39 notifications intact and FK `not valid`.
2. Merge; `deploy:stage` runs 0024 → stage checker green, FK validated.
3. `deploy:dev` reruns; no-op revision already applied.
4. Rollback: `alembic downgrade 0023` (removes 0024 FKs/index; duplicates
   do not return), redeploy previous image. Data unaffected.
5. TASK-0206 cleans dev orphans and validates the FK.

As built 2026-11-11: dev upgraded manually (head 0024, duplicates 0, 39
notifications preserved, notification FK `NOT VALID`, inbox FK validated);
the empty-DB chains passed locally; stage will apply 0024 on the next
`deploy:stage` and validate the notification FK (0 orphans).

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0203 | 0024 migration, safe downgrades, checker, CI job updates, dev/stage rollout evidence | — |
| TASK-0206 | Delete/reassign 39 dev orphan notifications, `VALIDATE CONSTRAINT`, document policy | TASK-0203 |

## 8. Open questions

None blocking. Orphan policy is deliberately delegated to TASK-0206; the
migration is safe either way.

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| 2026-11-11 | Review packet prepared | agent | — |
| 2026-11-11 | APPROVED | Dmitry | "Поехали." |
