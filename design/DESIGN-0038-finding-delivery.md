# DESIGN-0038 — Доставка находки: issue-карточка + уведомление

**Spec:** `specs/SPEC-0038-finding-delivery.md`
**Level:** feature
**Status:** approved (оформлено ретроспективно 2026-12-02 по факту реализации)
**Owner:** Dmitry
**Approved:** Dmitry 2026-12-02 — «Сделай уведомления в телеграм более человечными… Создавай issue в GitLab… В уведомлении пусть будет номер issue или work item»

> Контракты и решения. Код — только контракты, ≤10 строк.

## 1. Current state (verified against real files 2026-12-02)

### 1.1 Code map

| File | Key symbols | Responsibility |
|---|---|---|
| `tests/race/runner.py` | `Finding`, `_write_report`, `run_context`, `notify_only` | исполнение гипотез, `findings.json`, `--notify-run` |
| `tests/race/notify.py` | `notify_reason`, `build_message`, `send_message`, `notify_report` | решение «новость?», HTML, оркестрация |
| `tests/race/explain.py` | `headline`, `what_happened`, `why_it_matters`, `how_to_fix`, `env_explanation` | человеческие формулировки |
| `tests/race/gitlab.py` | `GitLab`, `from_env`, `file_finding`, `find_open_issue`, `build_description` | API, дедуп, описание, uploads |
| `scripts/perf_notify.py` | `TELEGRAM_API`, `telegram_credentials` | бот и 0600-файл кредов (переиспользуется) |
| `.gitlab-ci.yml` | `quality:gate`, `race:hunt` | шаги сбора логов и notify |

### 1.2 Flow

`run()` пишет `findings.json` → `notify_report()` решает, новость ли это →
`file_finding()` (issue/note + uploads) → `build_message()` → `sendMessage`.
В CI уведомление вызывается отдельным шагом после `docker compose logs` в
`tests/quality_gate/results/app-${CI_JOB_ID}.log` (гейт) и
`tests/race/results/app-hunt.log` (охота).

### 1.3 Data and external calls

`findings.json` (`run_id`, `profile`, `outcome`, `context`, `skipped_hypotheses`,
`findings[]`); GitLab API v4 (issues, notes, uploads); Telegram Bot API
(`sendMessage`); креды: env → `~/.config/upcp/perf-review.env` (0600).

### 1.4 Existing tests

`tests/race/test_notify.py` (13), `tests/race/test_issue.py` (4),
`tests/quality_gate/test_ci_gate_race_contract.py`,
`test_ci_race_hunt_contract.py` (CI-порядок шагов). Пробел: нет живого теста
создания issue (осознанно — не мусорим в трекере; проверено read-only).

### 1.5 Smells

`perf_notify.py` (perf lane) импортируется контуром — осознанная зависимость
ради единого места для секрета; при выделении общего `notify_telegram` — задача,
не сейчас.

## 2. Target design

### 2.1 Components

- `explain.py` — единственный источник формулировок; ключ `(class, oracle)`.
- `gitlab.py` — клиент с инъекцией `transport` (тесты), дедуп по маркеру,
  описание, uploads; `from_env()` возвращает `None` без токена.
- `notify.py` — порядок причин: находка важнее `env` (иначе бюджет/стенд
  замаскировал бы находку); HTML с экранированием.
- `runner.py` — пишет `context` (ветка, коммит, пайплайн, job) и
  `skipped_hypotheses`; `--notify-run <dir>` для CI.

### 2.2 Interfaces and contracts

```text
notify_report(report, *, run_dir, app_log, credentials, transport, gitlab)
  -> {"reason": "finding|env|None", "issue": "created|noted|failed|skipped",
      "issue_iid": int?, "telegram": "sent|skipped|failed"}
file_finding(gitlab, report, finding, *, app_log, run_dir) -> IssueRef(iid, url, created)
GitLab(path) : get_json / post_json / upload / path
```

Инварианты: доставка не бросает; отсутствие токена — не ошибка; `flake` не
создаёт issue и не пишет в Telegram (решает `notify_reason`).

### 2.3 Data model

Схемы нет. `notification`-таблица не задействована (это inbox продукта, не
отчёты агента).

### 2.4 Sequences

- **Находка:** report → reason=finding → uploads (repro.sh, findings.json,
  app log) → поиск открытого issue по fingerprint → создание или note →
  сообщение с `#iid`.
- **Повтор:** поиск находит issue (маркер) → note «Снова воспроизвелось» →
  сообщение «он уже был, добавил новый прогон».
- **env:** reason=env → сразу сообщение, issue не создаётся.
- **Сбой API:** `issue=failed`, сообщение уходит с пометкой «Issue не создан».

### 2.5 Config, security, observability

Env: `GITLAB_TOKEN`, `GITLAB_URL|CI_SERVER_URL`, `GITLAB_PROJECT_ID|CI_PROJECT_ID`,
`RACE_APP_LOG`, `RACE_ISSUE_ASSIGNEE` (4), `RACE_ISSUE_MENTION`.
Секреты: только env/masked variables или 0600-файл; в тексты не попадают.
Логи: `event=race_notify …`, `event=race_issue created|noted iid=…`.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | issue — источник истины, Telegram — уведомление | карточка переживает прогон и годна для агента |
| D2 | один открытый issue на fingerprint (маркер + метка) | ночь не должна плодить дубли |
| D3 | тексты в коде, не в LLM | воспроизводимость формулировок |
| D4 | notify отдельным шагом после app-логов | карточка без трейсбека = слепое пятно TASK-0303 |
| D5 | вложения через `/uploads` | не зависим от срока артефактов |
| D6 | HTML, не MarkdownV2 | экранирование путей/скобок ломает MD |
| D7 | `env` не создаёт issue | операционка ≠ дефект продукта |
| D8 | креды Telegram переиспользуются у perf | один секрет, одно место |

### Alternatives

| Alternative | Why rejected |
|---|---|
| всё в теле Telegram | 4096 символов, нет поиска, нет вложений |
| issue на каждый прогон | поток дублей, шум |
| MarkdownV2 | 18 спецсимволов, хрупко на путях и JSON |
| свой бот/чат | второй секрет без пользы |

## 4. Tests

### 4.1 AC ↔ test

| AC | Test | Type |
|----|------|------|
| AC1 | `test_issue.py::test_issue_carries_everything_a_fix_needs`, `test_artifacts_are_uploaded_and_linked` | unit |
| AC2 | `test_issue.py::test_a_repeat_adds_a_note_instead_of_a_second_issue` | unit |
| AC3 | `test_notify.py::test_no_token_degrades_to_telegram_only` | unit |
| AC4 | `test_notify.py::test_an_env_run_speaks_but_files_no_issue` | unit |
| AC5 | `test_notify.py::test_a_telegram_outage_is_reported_not_raised`, `test_missing_credentials_skip_instead_of_raising` | unit |
| AC6 | `test_ci_gate_race_contract.py::test_the_gate_race_run_notifies_after_the_logs`, `test_ci_race_hunt_contract.py::test_hunt_notifies_after_the_logs` | CI-check |
| AC7 | `test_notify.py::test_dynamic_text_is_html_escaped` | unit |

### 4.2 Red evidence

Модулей не существовало → `ImportError` при сборе тестов.
**As-built отклонение:** реализация опередила тесты (TASK-0295); красная фаза —
отсутствие модулей, регресс держат 17 тестов. Зафиксировано, чтобы не выдавать
это за red-first.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---|---|---|
| Дублирование отправки Telegram (perf/race) | да | оставить: извлечение общего модуля — отдельная задача при третьем потребителе |
| `runner.py` > 500 строк | да | не сейчас; вынести `notify`-часть в `runner_notify` при следующем росте |
| GitLab-клиент дублирует `perf_review.GitLabClient` | частично | разные контракты; объединять только с perf-задачей |

## 6. Rollout and rollback

- Rollout: merge → notify-шаги в CI активны; без `GITLAB_TOKEN` печатают
  `skipped` (обратная совместимость).
- Rollback: revert коммитов `feat(race): a finding becomes a self-sufficient
  GitLab issue`; схема не менялась.
