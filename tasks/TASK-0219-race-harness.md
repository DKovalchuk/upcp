# TASK-0219 — контур гонок: harness, оракул O1 и калибровка на T1

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (§2, D5/D6)
**Status:** done — каркас, оракулы и калибровка по G1 (мутационной) выполнены
**Level:** standard
**Branch:** `feature/TASK-0219-race-harness`
**Created:** 2026-11-13

## Goal

Появляется исполняемый скелет контура и **доказательство чувствительности**:
проба T1 обязана найти известный дефект commit-до-ответа на сборке без фикса
и не найти его на `develop`.

## Non-goals

- Никаких правок `backend/app`, CI и `quality:gate` — это TASK-0222/0223.
- Никаких гипотез кроме T1.

## Scope

- `tests/race/runner.py` — профили `smoke|nightly`, `--area`, `--report`,
  exit 0/1/2, `findings.json` по контракту DESIGN §2.2.
- `tests/race/oracles.py` — реестр `ORACLES`, оракул **O1** (2xx-create виден
  следующему запросу другого соединения).
- `tests/race/hypotheses/delivery.yaml` — гипотеза `T1` для `POST /projects`.
- `tests/race/scenarios/test_delivery_t1.py` — chain create → dependent create.
- `pyproject.toml` — маркер `race`.

## Acceptance criteria

- [x] **AC1** (G1 переформулирован 2026-11-16 на мутационную калибровку):
      мутант «201 без записи» → **`probabilistic bug 5/5`, exit 1**; честная
      сборка → **`clean 0/5`**. Pre-fix сборка TASK-0210 тоже чиста — дефект
      там не воспроизводится, поэтому старая формулировка G1 невыполнима
      (см. Finding).
- [x] **AC2** Exit-коды проверены: `env` при недоступном стенде → **2** и
      `findings.json` пишется; внешний хост → отказ allowlist'ом;
      схема `findings.json` соответствует DESIGN §2.2 (код-путь bug даст
      AC1-калибровка).
- [x] **AC3** Контракт-тесты №1–4 зелёные: `tests/race` — **14 passed**;
      №5 (`aggregates_the_race_suite`) остаётся красным до TASK-0223.

## Finding — калибровка AC1 (2026-11-16)

Стенд дорожки race поднят по правилам (`upcp-race`, nginx :3220, app :38084,
БД :35437, Redis :36386, отдельные `/tmp/upcp-race-*`, `docker compose stop`
по завершении). Сборка — worktree `239f7e8` (`c1e7cdc^`, без фикса TASK-0210,
проверено `docker exec … grep session.commit` → пусто), посеяна
`admin@example.com` / `TestAdmin123!`.

| Прогон | Результат |
|---|---|
| T1 на pre-fix (`239f7e8`) | **clean 0/5** — дефект не воспроизводится |
| T4 на pre-fix | `probabilistic bug 4/5` — slug-гонка воспроизводится (TASK-0227) |
| 200 параллельных цепочек create→dependent (сырой скрипт) | 200×201 и 200×201 — ни одного 500 |
| T1 на **мутанте** (create отвечает 201 без записи) | **`probabilistic bug 5/5`, exit 1** |
| T1 после возврата кода | **clean 0/5** |

**Почему pre-fix чист:** FastAPI закрывает yield-зависимости (`get_session`)
**до** отправки ответа, поэтому teardown-commit выполняется раньше, чем клиент
получит 201 — окна «ответ раньше commit» в этой версии нет. Значит 500 из
gate #661 имел другую причину (вероятно — shared/stale `project_id` в
Locust-сценарии), а фикс TASK-0210 корректен, но не был корнем.

**Что это значит для G1:** «контур обязан поймать известный дефект T1 на
сборке без фикса» в текущем виде невыполнимо — дефекта там нет. Варианты
(нужно решение владельца):

1. переформулировать G1 на **мутационную калибровку** (201 без записи) —
   чувствительность доказана, мутант воспроизводим;
2. завести задачу «найти истинную причину 500 в #661» (shared id в
   perf-сценарии) и калибровать T1 на ней;
3. оставить G1 как есть и считать AC1 заблокированным до появления
   воспроизводимого дефекта.

**Решение владельца (2026-11-16):** «1 + 2» — мутационная калибровка
становится нормой (G1 обновлён), плюс отдельная задача TASK-0270 на поиск
истинного корня 500 в gate #661.

**Ресурсы:** стенд `upcp-race` погашен (`docker compose down`), worktree
`~/sources/upcp-prefix-0210` удалён, `/tmp/upcp-race-*` и образ
`upcp-race-app` удалены. Рецепт восстановления — раздел «Калибровка» ниже;
поднимать только под конкретную проверку и гасить сразу после.

**Побочно найден и исправлен дефект классификатора:** один `env`-повтор из
пяти превращал подтверждённый 500 в `env` («O1 needs 2 observations» на
первом прогоне). Теперь нарушение старше env; закреплено
`test_one_env_repeat_does_not_bury_a_confirmed_violation`.

## Калибровка — как воспроизвести

```bash
git worktree add ../upcp-prefix-0210 239f7e8
cp .env.race ../upcp-prefix-0210/.env.race      # :3220 nginx, :38084 app, свои /tmp
(cd ../upcp-prefix-0210 && set -a && . ./.env.race && set +a && \
  docker compose -f docker-compose.test.yml --env-file .env.race -p upcp-race \
  up -d --build db redis app && \
  docker compose -f docker-compose.test.yml --env-file .env.race -p upcp-race \
  --profile tools run --rm seeder)
RACE_BASE_URL=http://localhost:38084 RACE_EMAIL=admin@example.com \
  RACE_PASSWORD=TestAdmin123! python tests/race/runner.py --profile smoke --report
```

Мутант для проверки чувствительности: `create_project` отвечает 201, ничего
не записывая (см. MR !170); ожидается `probabilistic bug`, после возврата
кода — `clean`. **После проверки** — `docker compose … down --remove-orphans`,
`git worktree remove`, удалить `/tmp/upcp-race-*`.

## As-built (2026-11-13)

- `tests/race/contract.py` — `Observation`, `Verdict`, `RunContext`.
  Пакет импортируется как `race.*`: имя `tests` в этом репозитории уже
  занято `backend/tests` (`pythonpath = ["backend"]`), поэтому `tests.race`
  резолвился в чужой пакет.
- `tests/race/oracles.py` — O1 (видимость после create), O4 (ровно один
  уникальный create, остальные 409), O5 (ровно один claim), реестр `ORACLES`.
- `tests/race/runner.py` — профили `smoke|nightly`, allowlist локальных
  хостов, повторы, классификация `bug/probabilistic bug/flake/env/clean`,
  `findings.json` + `repro.sh`, exit 0/1/2.
- `tests/race/hypotheses/delivery.yaml` — T1/T4/T6; T6 помечен
  `enabled: false` до TASK-0220 (claim требует agent-token, иначе оракул дал
  бы ложную находку на 401).
- `tests/race/scenarios/delivery_t1.py`, `delivery_t4.py` — HTTP-провокации
  за `asyncio.Barrier`, без импортов `app.*`.
- `pyproject.toml` — маркер `race`; `tests/race/results/` в `.gitignore`.
- **Первый живой прогон (2026-11-14, dev-стенд :38083)**: T1 — `clean 0/5`;
  T4 — **`probabilistic bug` 4/5**: 8 одновременных `POST /api/v1/projects`
  с одним slug дали **500 вместо 409** (3 из 8). Находка вынесена в
  **TASK-0227**; это и есть G1 спеки (метод ловит не только известный класс).
- **Login rate limit**: по одному входу на прогон (`rate_limit.py:28` —
  5/мин), иначе повторы топили пробу в `env`; закреплено
  `tests/race/test_contract.py`.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_contour_contract.py::test_runner_exposes_smoke_and_nightly_profiles` | contract | AC3 |
| T2 | `test_oracle_registry_covers_visibility_uniqueness_and_claim` | unit | AC3 |
| T3 | `test_oracle_o1_flags_a_stale_read` | unit | AC1 |
| T4 | калибровочный прогон pre-fix / develop | integration | AC1 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: `tests/race/test_contour_contract.py` — 5 failed (2026-11-13)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»

## Стенд: шаг «погасить» (TASK-0302)

Рецепт калибровки обязан заканчиваться гашением: `docker compose … down -v
--remove-orphans`, удаление worktree и `/tmp`-данных. Перед `up` — проверка
занятости портов (`ss -ltn`), а не `/health`: на штатном порту может
отвечать чужой CI-стек. Правило — `docs/ops/parallel-work.md` §10.
