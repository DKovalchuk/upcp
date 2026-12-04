# TASK-0211 — commit-до-ответа: системное решение для остальных POST-хендлеров

**Spec:** — (продолжение TASK-0210, AC2)
**Design:** `## Design` ниже (standard/feature — см. §Уровень)
**Status:** in_progress (approved 2026-12-04)
**Level:** standard
**Branch:** `feature/TASK-0211-commit-before-response-audit`
**Created:** 2026-11-13
**Source:** `tasks/TASK-0210-project-create-race.md` (Design п.3, AC2)

## Goal

Убрать класс гонки «ответ ушёл раньше commit» не по одному хендлеру, а
системно — так, чтобы новый POST-эндпоинт не мог снова породить FK 500
у клиента, который сразу дёргает зависимый запрос.

## Non-goals

- Не менять транзакционную модель БД (autocommit, retry, isolation level).
- Не переписывать read-эндпоинты.
- Не трогать поведение `GET …/features` на несуществующем проекте
  (отдельное решение из TASK-0210 Non-goals).

## Current state (находка TASK-0210, AC2)

`get_session` (`backend/app/shared/database.py:27-36`) коммитит в
yield-teardown, то есть **после** отправки ответа. Явный
`session.commit()` перед возвратом есть только в:

- `backend/app/api/v1/delivery.py` — features (`:88-99`), tasks;
- `backend/app/api/v1/structure.py` — components/modules (`:72`, `:171`);
- `backend/app/api/v1/projects.py` — `POST /projects` (TASK-0210, 2026-11-13).

Остальные ~29 POST-хендлеров (`projects` PATCH, `quality`, `task_workflow`,
`notifications`, `notification_channels`, `reporting`, `gitread`) живут на
teardown-commit и потенциально воспроизводят ту же гонку.

## Options to decide at design review

- **A. Per-handler commit** (текущий паттерн): явный `session.commit()`
  в каждом пишущем хендлере. Плюс — минимальный радиус, явно видно в
  диффе. Минус — забывается (эта задача существует именно из-за этого).
- **B. Commit в точке выхода запроса** (middleware или обёртка над
  `get_session`/`Depends`), гарантирующая commit до сериализации ответа.
  Плюс — по построению. Минус — одна ошибка ломает всё; нужен
  эквивалент «read-only сессий» и аккуратность с `StreamingResponse`,
  `FileResponse` и long-poll/SSE.
- **C. Гибрид**: системная гарантия + контрактный тест-страж, который
  падает на новом POST-хендлере без commit-до-ответа.

## Design questions

1. Какой вариант (A / B / C) и почему; как он уживается с SSE-стримами
   и `FileResponse`.
2. Можно ли проверить контракт статически (AST-тест «пишущий хендлер
   обязан коммитить до `return`») или только поведенческим тестом.
3. Поведение на исключении: rollback остаётся в teardown — подтвердить,
   что системный commit не маскирует ошибки.


## Design

### Уровень

По §4.1 это **feature**: 8 файлов `backend/app/api/v1/**` и шесть контекстов
(projects, delivery, quality, structure, notifications, reporting/gitread/
task_workflow). Но контракт один и правка механическая, поэтому дизайн живёт
в задаче, а работа идёт **этапами** (см. §План) — каждый этап оставляет
guard зелёным и сьют зелёным.

### Что измерено (2026-12-04, AST по `backend/app/api/v1`)

| Факт | Число |
|---|---|
| пишущих хендлеров (`post/patch/put/delete`) | **59** |
| с явным `commit(` в теле | **5** |
| на teardown-commit | **54** |

`get_session` (`backend/app/shared/database.py`) коммитит в yield-teardown;
явный commit есть у create projects/features/tasks/components/modules. Значит
класс «ответ ушёл раньше commit» открыт на 54 ручках, и новый POST-хендлер
воспроизведёт его по умолчанию.

### Решение — вариант C (системная гарантия через контракт-страж)

**A** (per-handler commit) — единственный паттерн, который сегодня реально
работает и не зависит от внутренностей FastAPI; его и берём как форму записи.
**B** (commit в middleware/обёртке) отклонён: глобальная правка меняет
поведение 54 ручек сразу, а хуже всего взаимодействует со `StreamingResponse`,
SSE (`notifications` stream) и `FileResponse` — там «до ответа» неоднозначно,
и одна ошибка ломает всё. **C** = A + AST-тест, который не даёт новому
хендлеру появиться без commit и не даёт списку долга вырасти.

### Контракт

- Каждая функция, декорированная `@router.post|patch|put|delete`, содержит
  `commit(` в теле **или** внесена в `EXEMPT` с причиной.
- `EXEMPT` — **сжимаемый** список: тест падает, если в нём появился новый
  хендлер; уменьшается по мере миграции.
- `commit` стоит до `return` (в теле функции, не в сервисе) — статически
  проверяется по AST, поведенчески — существующим e2e/perf.

### План (этапы, каждый — отдельный коммит в этой ветке)

| Этап | Файлы | Что |
|---|---|---|
| 1 | `backend/tests/test_commit_before_response.py`, `docs/ops/commit-before-response.md` | AST-guard + инвентарь 59 ручек с состоянием; `EXEMPT` = 54 на старте |
| 2 | `projects.py`, `structure.py` | PATCH/DELETE проектов и компонентов/модулей |
| 3 | `delivery.py` | feature/task/subtask/comment |
| 4 | `quality.py` | AC, DoD, evidence (включая upload), review |
| 5 | `task_workflow.py`, `notifications.py`, `notification_channels.py` | claim/release/heartbeat/progress, отметки, каналы |
| 6 | `reporting.py`, `gitread.py`, `reaper.py` | отчёты, провайдеры/связи, тик reaper |

После каждого этапа: `EXEMPT` уменьшается, guard зелёный, сьют зелёный.

### Риски

- Двойной commit (хендлер + teardown): безопасен, второй — no-op.
- `upload_evidence_file` пишет файл и строку БД: commit до ответа обязателен,
  но файл остаётся при откате БД — отдельный класс, в объёме этапа 4 отмечаем.
- Тесты не ловят «после ответа» на SQLite: контракт держит AST-тест, а
  поведение — perf smoke и e2e (FK-класс).

## Acceptance Criteria

- [x] **AC1** Design с решением (A/B/C) и матрицей рисков утверждён до
      production-кода.
- [x] **AC2** Контракт «commit до ответа» закреплён AST-тестом-стражем:
      новый пишущий хендлер без `commit(` падает, а `EXEMPT` не растёт.
- [ ] **AC3** Существующий бэкенд-сьют зелёный (**1769 passed**); perf smoke
      в `quality:gate` без `FK 500`-класса — подтверждается на develop-пайплайне
      после мержа (MR-пайплайн гейт не гоняет).
- [x] **AC4** Список всех пишущих хендлеров и их состояние (commit /
      teardown / явно исключён) приложен к задаче —
      `docs/ops/commit-before-response.md` (59 ручек, 54 в `EXEMPT`).

## Design gate

- Level: feature (8 файлов, 6 контекстов; дизайн — этот раздел)
- Design: `## Design` выше
- Red evidence: n/a (тесты появятся с design)
- Open questions: 0 (A/B/C решено: C)
- Approved: Dmitry 2026-12-04 — «Утверждаю, начинай с этапа 1»

## Stage log

| Stage | State |
|---|---|
| 1. guard + inventory | done 2026-12-04: AST-тест, `EXEMPT` = 54, инвентарь; red — 54 нарушения, green — 2 passed |
| 2. projects/structure | done 2026-12-04: 6 commit-ов, `EXEMPT` 54 → 48, 1769 passed |
| 3. delivery | done 2026-12-04: 10 commit-ов (feature/task/subtask/comment), `EXEMPT` 48 → 38, 1769 passed |
| 4. quality | done 2026-12-04: 17 commit-ов (AC/DoD/evidence/review), `EXEMPT` 38 → 21, 1769 passed |
| 5. task_workflow/notifications | done 2026-12-04: 13 commit-ов, `EXEMPT` 21 → 8, 1769 passed |
| 6. reporting/gitread/reaper | done 2026-12-04: 8 commit-ов, `EXEMPT` 8 → 0, `BASELINE` = 0 — контракт абсолютный |

## Final state (2026-12-04)

- **59/59** пишущих хендлеров коммитят до ответа; `EXEMPT` пуст, `BASELINE = 0`,
  контракт абсолютный.
- Инвентарь — `docs/ops/commit-before-response.md` (59 строк, все `explicit`).
- Страх: `backend/tests/test_commit_before_response.py` — падает на любом новом
  пишущем хендлере без `commit(`.
- Осталось AC3: perf smoke без FK-класса на develop-пайплайне после мержа.
