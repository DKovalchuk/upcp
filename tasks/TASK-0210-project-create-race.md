# TASK-0210 — `POST /projects` отвечает до commit: цепочка «проект → feature» даёт FK 500

**Spec:** — (находка quality:gate)
**Design:** `## Design` ниже (standard)
**Status:** design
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
   features). Поиском проверяю остальные POST-эндпоинты, создающие
   «корни» сущностей (project/organization/agent…), и применяю ту же
   меру там, где отсутствует (диапазон фикса фиксируется в AC2).
2. Регрессионный red-тест: через API создать проект, затем в **отдельной
   сессии/соединении** вставить feature с этим `project_id` — до фикса
   падение FK (IntegrityError/500), после — успех. Повторяет приём
   TASK-0140 на новом корне.
3. Прогон perf smoke и полного `quality:gate` подтверждает исчезновение
   `POST …/features → 500` в failures.csv.

**AC ↔ tests.**

| AC | Проверка |
|----|----------|
| AC1 | красный тест на гонке падает до фикса, зелёный после |
| AC2 | список POST-эндпоинтов, добавивших commit, зафиксирован в задаче |
| AC3 | perf smoke в `quality:gate` зелёный без `…/features → 500` |
| AC4 | существующие тесты `projects`/`delivery` зелёные (1691 passed) |

**Risks:** commit на успешном пути — та же семантика, что у features;
исключения по-прежнему уводят в rollback teardown. Изменение может
ускорить видимость записей для последующих запросов — это и есть цель.

## Acceptance criteria

- [ ] AC1–AC4 с evidence (red → green, список правок, gate, сьют).
- [ ] Design approved до production-кода.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: (заполняется при старте)
- Open questions: 0 — фронт работ определён AC2
- Approved: — (ожидается)
