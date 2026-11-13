# TASK-0210 — `POST /projects` отвечает до commit: цепочка «проект → feature» даёт FK 500

**Spec:** — (находка quality:gate)
**Design:** `## Design` ниже (standard)
**Status:** done — AC1–AC4 закрыты с evidence; develop #664 подтвердил AC3
**Level:** standard
**Source:** develop pipeline **#661**, `quality:gate` (perf smoke) —
2026-11-13
**Created:** 2026-11-13

## Findings (evidence)

1. **Гейт красный на docs-only diff.** `#661 quality:gate` →
   `RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=1`,
   `SLO: 362/363 met`, `WARNING: scenario_mixed failed with exit code 1`.
   Остальное зелёное: e2e 0/0, chaos `4/4 PASS (MTTR=6.0s)`,
   security `55/55`, fuzz `55/55`.
2. **Что упало** (артефакт
   `tests/performance/results/smoke_20261113_074100_failures.csv`):

   ```text
   POST /api/v1/projects/<uuid>/features → LocustBadStatusCode(code=500),
   Occurrences=1
   ```

3. **Почему 500, а не 409:** `FeatureService.create` корректно поднимает
   `Conflict` при дубле slug (`backend/app/delivery/service.py:24-47`),
   значит 500 — это нарушение FK на ещё не закоммиченный проект.
4. **`POST /projects` не коммитит до ответа:**
   `backend/app/api/v1/projects.py:22-35` возвращает 201, а `session.commit()`
   выполняет teardown `get_session` **после** отправки ответа
   (`backend/app/shared/database.py:27-36`: `yield … session.commit()`).
5. **Цепочка в сценарии:** `ensure_project()` создаёт проект
   (`tests/performance/locustfiles/common.py:155-171`) → `GET …/features`
   не проверяет существование проекта (`delivery.py:145-169`) и возвращает
   пустой список → `POST …/features` падает FK, если проект ещё не виден
   другой сессии.
6. **Прецедент уже починен:** для features commit-до-ответа введён в
   TASK-0140 (комментарий `delivery.py:88-93`: «Commit BEFORE responding…
   probe: 37/40 rows not visible to another connection at response time») —
   для projects мера не перенесена.

## Goal

Любой клиент, шнурком выполняющий «создал проект → создал dependent-
сущность», не должен получать 500 из-за гонки на commit.

## Non-goals

- Не менять транзакционную модель (`autocommit`, retry-логику).
- Не чинить `GET …/features` (404 на несуществующий проект) — отдельное
  решение: поведение списка сейчас тоже «тихо пустое».
- Не трогать read-эндпоинты.

## Design (standard, 2026-11-13)

**Current state.** `create_project` отвечает без commit; commit — в
teardown сессии после ответа. Для features паттерн применён (TASK-0140),
для projects — нет. Наблюдаемое следствие: perf smoke ловит FK 500
(1 из 363 SLO), в проде та же гонка возможна у любого API-клиента.

**Target.**
1. `create_project` → `session.commit()` перед возвратом (зеркально
   features). **Единственный production-фикс этой задачи.**
2. Регрессионные red-тесты — уже написаны
   (`backend/tests/test_project_create_commit.py`, приём TASK-0140/0142:
   два engine поверх одного SQLite-файла, A = сессия запроса, B = немедленный
   следующий запрос клиента). **As-built:** FK-вставку из connection B
   воспроизвести нельзя — SQLite сериализует писателей и даёт
   `SQLITE_BUSY` вместо Postgres-гонки MVCC, поэтому вторая проба
   сформулирована как «у сессии не осталось открытой транзакции»
   (эквивалентный и не зависящий от БД контракт); FK-500 из #661 остаётся
   задокументированной симптоматикой в docstring.
3. **Аудит области фикса (AC2):** явный `session.commit()` есть только в
   `delivery.py` (features @99, tasks @203) и `structure.py` (@72, @171);
   остальные ~29 POST-хендлеров (включая `projects`, `quality`,
   `task_workflow`, `notifications`, `notification_channels`,
   `reporting`, `gitread`) полагаются на teardown. Этот список
   фиксируется в задаче, а **решение о расширении — отдельная задача**
   (см. альтернативы B/C), чтобы не раздувать diff стандартной задачи.
4. Прогон perf smoke и полного `quality:gate` подтверждает исчезновение
   `POST …/features → 500` в failures.csv.

**AC ↔ tests.**

| AC | Проверка |
|----|----------|
| AC1 | красные тесты падают до фикса (уже), зелёные после |
| AC2 | аудит-список POST-эндпоинтов без явного commit записан в задаче; решение о расширении вынесено в отдельную задачу |
| AC3 | perf smoke в `quality:gate` зелёный без `…/features → 500` |
| AC4 | существующие тесты `projects`/`delivery` зелёные (1691 passed) |

**Risks:** commit на успешном пути — та же семантика, что у features;
исключения по-прежнему уводят в rollback teardown. Изменение может
ускорить видимость записей для последующих запросов — это и есть цель.

## Acceptance criteria

- [x] AC1 red → green: `backend/tests/test_project_create_commit.py`
      2 failed (`a358d11`) → 2 passed; отдельно отловлен и закрыт красный
      контракт `test_engine_dedup.py` (новый файл создавал свои engine —
      добавлен в документированные исключения, как TASK-0142).
- [x] AC2 аудит записан в `## Design` п.3; расширение вынесено в
      `tasks/TASK-0211-commit-before-response-audit.md` (backlog).
- [x] AC3 `quality:gate` зелёный без `…/features → 500`: develop-пайплайн
      **#664** (мерж `c1e7cdc`) — `SLO: 372/372 met`,
      `RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0`, `quality gate exit: 0`;
      в #661 было `SLO 362/363` + `scenario_mixed failed` (perf=1).
- [x] AC4 бэкенд-сьют зелёный, ruff / ruff format / mypy — чисто.
- [x] Design approved до production-кода (2026-11-13).

## As-built

- `backend/app/api/v1/projects.py:26-30` — `session.commit()` сразу после
  `ProjectService.create` и до сборки `ProjectResponse` (зеркально
  `create_feature`, TASK-0140). Одна строка кода + 3 строки комментария.
- Ответ собирается после commit, поэтому `expire_on_commit=True`
  перезагружает атрибуты проекта одним SELECT-ом на refresh — та же цена,
  что у features; на контракт «видимость до ответа» это не влияет.
- `backend/tests/test_engine_dedup.py` — `test_project_create_commit.py`
  добавлен в `ALLOWED_OWN_ENGINES` (+ строка в docstring): проба требует
  двух независимых engine, shared StaticPool этого не даёт. Без этого
  контракт-тест был красным уже на red-коммите.

## Evidence

```text
$ python -m pytest backend/tests/test_project_create_commit.py -q
2 passed  (до фикса: 2 failed, AssertionError «returned 201 while … uncommitted»)

$ python -m pytest backend/tests -q
1697 passed, 530 warnings in 86.37s

$ python -m pytest backend/tests/test_engine_dedup.py -q --no-cov
до исключения: 1 failed (виновник test_project_create_commit.py) → после: passed

$ ruff check backend && ruff format --check backend && mypy backend/app
All checks passed! / 298 files already formatted / Success: no issues found in 122 source files

# AC3 после мержа — develop pipeline #664, job quality:gate (5445)
Running: scenario_mixed
SLO: 372/372 met
RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0
quality gate exit: 0
```

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence (2026-11-13, красный коммит `a358d11`):

  ```text
  $ python -m pytest backend/tests/test_project_create_commit.py -q
  FAILED test_project_row_is_visible_before_the_response_returns
    AssertionError: create_project returned 201 while the row is still uncommitted …
  FAILED test_create_project_leaves_no_open_transaction
    AssertionError: create_project returned while its transaction is still open …
  2 failed
  ```

- Open questions: 0 — область фикса ограничена AC2, альтернативы в Design
- Approved: Dmitry 2026-11-13 — «Хорошо, утверждаю 0210»
