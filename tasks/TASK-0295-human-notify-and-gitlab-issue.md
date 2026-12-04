# TASK-0295 — Находка контура: человеческое уведомление + самодостаточный GitLab issue

**Spec:** `specs/SPEC-0038-finding-delivery.md` (R1–R7, AC1–AC7)
**Design:** `design/DESIGN-0038-finding-delivery.md`; `## Design` ниже — as-built
**Status:** done (2026-12-04) — код и контракты; живой issue — на первой находке
**Level:** standard
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** требование владельца 2026-12-02; продолжение TASK-0220

## Требование (словами владельца)

1. Уведомление в Telegram должно быть **человеческим**: понятным тому, кто не
   в контексте, с простым объяснением «что случилось / почему плохо / что
   делать», и оформленным средствами Telegram (HTML, ссылки).
2. По находке создаётся **GitLab issue** с исчерпывающим описанием: чтобы
   владелец дал агенту номер issue, и агент по нему получил всё нужное —
   описание, логи, repro, ветку/коммит, вложения.
3. В уведомлении — **номер issue** (work item).

## Design

### Решения

- **D1. Два канала, один источник данных.** `findings.json` — единственный
  вход; `tests/race/explain.py` превращает находку в человеческий текст,
  `tests/race/gitlab.py` — в issue, `tests/race/notify.py` — в сообщение.
- **D2. Issue — долговечный артефакт, Telegram — пинок.** Issue содержит всё,
  что нужно для работы: контракт «ожидали/получили», команду воспроизведения,
  содержимое `repro.sh`, таблицу evidence (fingerprint, класс, endpoint,
  оракул, доля, severity, run_id, коммит, ветка, pipeline), хвост лога app
  (если есть), подозреваемый слой, чеклист фикса. Вложения (repro.sh,
  findings.json, лог) загружаются через `POST /projects/:id/uploads` и
  линкуются в описании.
- **D3. Один открытый issue на fingerprint.** Поиск по метке `race-finding`
  и маркеру `<!-- race-fingerprint:… -->`; повторный прогон добавляет note
  («снова на такой-то сборке, доля k/N») и не создаёт второй issue. Иначе
  ночная находка превращается в поток дублей.
- **D4. Issue только по находке продукта** (`bug` / `probabilistic bug`).
  `env` (стенд/логин) — повод для Telegram-сообщения, но не для issue:
  это инфраструктура, а не дефект.
- **D5. Уведомление после артефактов.** В CI `--notify-run <dir>` вызывается
  отдельным шагом **после** сбора app-логов (TASK-0303): иначе лог, ради
  которого всё затевалось, ещё не существует. Инлайновый `--notify`
  остаётся для ручных прогонов.
- **D6. Best-effort, как и раньше.** Нет токена/сети — шаг печатает
  `skipped`/`failed`, вердикт и код выхода не меняются.
- **D7. Telegram: HTML** (`parse_mode=HTML`) — `<b>`, `<code>`, `<a href>`;
  MarkdownV2 требует экранирования 18 символов и ломается на путях. Динамика
  экранируется `html.escape`, длина ≤ 3500 символов.

### Конфиг (env)

| Переменная | Значение |
|---|---|
| `GITLAB_TOKEN` | PAT/project token со scope `api`; без него issue не создаётся |
| `GITLAB_URL` | по умолчанию `CI_SERVER_URL`, иначе `http://gitlab.local:8929` |
| `GITLAB_PROJECT_ID` | по умолчанию `CI_PROJECT_ID`, иначе `10` |
| `RACE_APP_LOG` | путь к логу app для хвоста в issue |
| `RACE_ISSUE_ASSIGNEE` | id ассайни, по умолчанию 4 (как у perf) |
| `RACE_ISSUE_MENTION` | упоминание в issue, по умолчанию `@dmitry.kovalchuk` |

### Файлы

- `tests/race/explain.py` — заголовок, «что случилось», «почему плохо»,
  «что делать», по (класс, оракул) с общим фолбэком.
- `tests/race/gitlab.py` — `GitLab` (get/post/upload), `file_finding`
  (dedupe + note), `build_description`.
- `tests/race/notify.py` — HTML-сообщение с номером issue, оркестрация
  issue → Telegram.
- `tests/race/runner.py` — `context` (коммит/ветка/pipeline/job) в payload,
  `--notify-run <dir>`.
- `.gitlab-ci.yml` — notify-шаг после логов в `quality:gate` и `race:hunt`.

## Acceptance criteria

- [x] **AC1** Unit: сообщение — HTML, человеческие формулировки, содержит номер
      issue и ссылку; `env` не упоминает issue.
      `test_notify.py` (13 тестов: plain-words, escaping, parse_mode=HTML,
      issue-ссылка, «issue не создан» без токена).
- [x] **AC2** Unit: issue создаётся с маркером fingerprint, метками, полным
      описанием (ожидали/получили, repro, evidence, лог, чеклист), вложения
      загружены и слинкованы. `test_issue.py` (4 теста).
- [x] **AC3** Unit: повторная находка добавляет note и не создаёт второй issue.
- [x] **AC4** Unit: нет `GITLAB_TOKEN` → `failed`/`skipped`, Telegram уходит;
      сбой API → `failed`, код выхода не меняется
      (`test_no_token_degrades_to_telegram_only`, `test_a_telegram_outage…`).
- [x] **AC5** CI-контракт: notify-шаг после сбора app-логов в обоих джобах;
      `--notify-run` в контрактных тестах
      (`test_the_gate_race_run_notifies_after_the_logs`,
      `test_hunt_notifies_after_the_logs`).
- [x] **AC6** Живая проверка канала: токен `qwen-agent` (scope `api`,
      до 2026-12-31) читает issue проекта 10 → запись пройдёт; «живой» issue
      появится на первой находке (сейчас находок нет — прогоны чистые).

## Evidence (2026-12-02)

- `tests/race` + `tests/quality_gate`: **134 passed**, ruff clean.
- Read-only live: `GET /personal_access_tokens/self` → `qwen-agent`,
  scopes `['read_repository','write_repository','api']`; `GET /issues` — ok.
- MSG/issue текст собирается из `findings.json` (`run_id`, `profile`,
  `context`, `provocation`, `expected`) — проба обязана отдавать провокацию и
  ожидание, иначе агенту придётся читать харнесс.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: unit-тесты `test_issue.py` / `test_notify.py` пишутся первыми
- Open questions: 0
- Approved: Dmitry 2026-12-02 — требование в чате: «Сделай уведомления в
  телеграм более человечными… Создавай issue в GitLab… В уведомлении пусть
  будет номер issue или work item»

## Closure (2026-12-04)

Слито в develop (`130054a`, MR !183). `test_notify.py` (13) и `test_issue.py`
(4) зелёные; `tests/quality_gate tests/race` — **180 passed**. CI-шаг стоит
после сбора app-логов: на чистом прогоне 775 он печатает
`event=race_notify skipped run=20261204T114649Z-smoke reason=not_news` — находки
не было, issue не требовался.

**Операционный долг:** наличие masked-переменной `GITLAB_TOKEN` в проекте 10
не подтверждено (мой токен получает 403 на `/projects/10/variables`), а чистый
прогон канал не активирует по определению. Живая проверка «issue реально
создаётся» остаётся до первой находки в CI; без переменной шаг деградирует в
Telegram-only (AC4) и issue не заводится.
