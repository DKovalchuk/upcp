# TASK-0232 — у профиля `concurrency` нет оракула: инвариант «ровно один победитель»

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Design:** `## Design` ниже (standard)
**Status:** done (2026-12-04)
стенд не поднимался)
**Level:** standard
**Branch:** `feature/SPEC-0035-TASK-0232-concurrency-oracle`
**Created:** 2026-12-04
**Source:** инвентаризация перф-дорожки 2026-12-04 — «`quality:gate` не
проверяет конкурентность: профиль concurrency не запускается и не имеет
оракула»

## Находка

`tests/performance/config/profiles.yaml` объявляет профиль `concurrency`
(50 users × 3 min, `error_rate_pct: 15.0` с комментарием «Higher tolerance
for expected 409s»), но:

1. **Ни один джоб его не запускает.** `quality:gate` берёт
   `PERF_P=verdict` (quick) или `PERF_P=load` (full), `perf:verdict` —
   `PROFILE=verdict|load`. `concurrency` исполняется только вручную.
2. **Оракула нет.** `scenario_concurrency.py` считает успехом и 200/201, и
   409/403, а «гонки» не создаёт: `_get_shared_task()` заводит **свою**
   задачу на каждого пользователя, поэтому пользователи не конкурируют за
   один ресурс. Даже если бы конкурировали — у задачи статус `backlog`,
   а `WorkflowService.claim` требует `ready`, т.е. все claim'ы получают
   409 и ничего не проверяют.
3. **Два 2xx невидимы.** Locust складывает статусы в общую статистику:
   два «успешных» claim'а на один ресурс дают `error_rate 0` и остаются
   зелёными. Профиль измеряет только latency — ровно то, что не является
   его назначением.

Итог: `concurrency` — это нагрузочный генератор без инварианта. Ни один
дефект класса «два победителя» / «успех без записи» им не ловится.

## Goal

- **G1.** Профиль `concurrency` проверяет контентный инвариант, а не только
  latency: под нагрузкой на один ресурс ровно один писец выигрывает, отказы
  документированы, пост-состояние согласовано с числом успехов.
- **G2.** Оракул — чистая функция с юнит-тестами: позитив, негатив
  (два 2xx), границы (0 запросов, все отказы, 5xx = баг), env при
  отсутствии данных.
- **G3.** Вердикт оракула попадает в отчёт прогона (JSON + markdown +
  одна структурная строка лога), а не остаётся в логах Locust.
- **G4.** Не пересекаться с контуром гонок SPEC-0036: там провокация извне
  (свой стенд, свои агенты, N прогонов, классификатор flake/bug), здесь —
  инвариант под нагрузкой на том же стеке, что и остальные перф-профили.

## Non-goals

- Не включать `concurrency` в `quality:gate` (обоснование в Design, D4).
- Не менять `scenario_concurrency.py` за пределами новой группы (старые
  задачи остаются генератором нагрузки).
- Не менять latency-SLO профиля, пороги вердикта, спек-0037-механику.
- Не разбирать логи Locust и не восстанавливать статусы из CSV.

## Design

### Текущее состояние (карта кода)

- `tests/performance/runner.py::run_profile` — читает профиль, гоняет
  Locust в подпроцессе на каждый сценарий/repeat, затем разбирает
  `*_stats.csv` через `analyzer`; возвращает RC Locust.
- `tests/performance/locustfiles/scenario_concurrency.py` — 11 задач,
  статусы нигде не агрегируются по «эпизоду конкуренции».
- `tests/performance/locustfiles/common.py::UPCPBaseUser` — process-wide
  `_agent_token` (один агент на процесс) + `auth_headers()`.
- `tests/performance/verdict.py` — отдельный движок вердикта для
  `verdict|load`; `tests/performance/analyzer.py::generate_report` —
  markdown по CSV.
- Контракт claim: `POST /api/v1/tasks/{id}/claim` → 201 `{id, task_id,
  agent_id, state, claimed_at}`; 409 «task is already claimed»; требует
  `task.status == 'ready'` (`backend/app/delivery/workflow.py:30-67`,
  SPEC-0041 — статус как точка сериализации). Пост-состояние читается
  `GET /api/v1/tasks/{id}/claims` → `{items: [{agent_id, state, ...}]}`.
- Задача создаётся сразу в `ready`: `TaskCreate.status` (pattern
  `^[a-z_]+$`) проходит в репозиторий без проверки таблицы переходов.

### Инвариант (что именно проверяет профиль)

Группа конкуренции `G` — это N ≥ 2 одновременных `POST …/claim` на один
свежесозданный ресурс в состоянии `ready`, плюс необязательное чтение
пост-состояния сразу после них.

| ID | Инвариант | Нарушение |
|----|-----------|-----------|
| I1 | `#2xx(G) == 1` при `expectation=one_winner`; `#2xx(G) <= 1` при `at_most_one_winner` | `two_winners` |
| I2 | `#5xx(G) == 0` — 5xx под конкуренцией всегда баг, независимо от I1 | `server_error` |
| I3 | каждый не-2xx — документированный отказ (409/403/422) | иначе группа **env** (`unexpected_status`), не баг |
| I4 | пост-состояние согласовано: `active_claims == #2xx` и агент активного claim'а = победитель | `phantom_claim` / `success_not_persisted` |

Почему не latency: два победителя или «201 без записи» не меняют p95 —
их видно только в отношении «статусы группы ↔ пост-состояние». Именно это
делает профиль осмысленным.

Почему I3 не баг: 404 (ресурс убрал reaper/сосед), 401 (протух токен),
429 (rate limit) — это дефект **пробы или окружения**, а не целевого
инварианта. Такая группа не судит и учитывается в `inconclusive`; если
судить нечего — вердикт `env`, а не ложный `clean`.

### Вердикт и отчёт

`verdict ∈ {clean, bug, env}`:

- `bug` — есть хотя бы одна группа с `two_winners` / `server_error` /
  нарушением I4;
- `clean` — все группы решаемы и чисты (≥1 решаемая группа);
- `env` — нет наблюдений, файл нечитаем/пуст, или все группы
  нерешаемы (0 победителей без пост-состояния, только unexpected-статусы,
  размер группы < 2).

Отчёт — `tests/performance/results/concurrency-verdict.json`
(`upcp-concurrency-verdict/v1`) + `concurrency-verdict.md`, плюс
markdown-секция в отчёте прогона (`--report`) и одна строка лога
`event=perf_concurrency_oracle verdict=… groups=… decidable=… findings=…`.

Exit code раннера: `bug → 3`, `clean|env → 0`. `env` печатается громко
(`WARN: concurrency oracle could not decide`), но не красит прогон — та же
конвенция, что `exit 2 = env` у контура гонок.

### Откуда оракул берёт данные (без разбора логов)

Сценарий пишет **структурный** журнал: одна JSON-строка на группу в
`tests/performance/results/concurrency_observations.jsonl`:

```json
{"schema": "upcp-concurrency-observations/v1", "run": "<run-id>",
 "group": "<uuid>", "target": "task_claim", "expectation": "one_winner",
 "attempts": [{"status": 201, "agent_id": "a1"}, {"status": 409, "agent_id": "a1"}],
 "post_state": {"active_claims": 1, "agent_id": "a1"}}
```

- `run` = `UPCP_PERF_RUN_ID` (раннер ставит timestamp текущего прогона),
  оракул фильтрует по нему — старый файл не даёт ложного вердикта.
- `post_state = null` допустимо (тогда I4 не проверяется, группа решаема
  по I1/I2).
- Оракул читает только этот файл; логи Locust не парсятся.

### Файлы и символы

| Файл | Изменение |
|------|-----------|
| `tests/performance/concurrency_oracle.py` (новый) | `observations_path`, `append_observation`, `read_observations`, `evaluate` (чистая), `exit_code`, `render_markdown`, `write_verdict`, CLI `main` |
| `tests/performance/locustfiles/scenario_concurrency.py` | новая задача `contended_claim_group`: создать `ready`-задачу → N параллельных claim через `gevent.spawn` → чтение `/claims` → запись группы; defensive import (в compose-контейнере смонтирован только `locustfiles/`, там оракула нет → предупреждение, нагрузка продолжается) |
| `tests/performance/runner.py` | `UPCP_PERF_RUN_ID`; для `--profile concurrency` — вызов оракула, запись вердикта, секция в отчёт, RC 3 на `bug` |
| `tests/quality_gate/test_concurrency_oracle.py` (новый) | 18 юнит/контракт-тестов (матрица ниже) |
| `tests/performance/.gitignore` | `results/*.jsonl` |
| `tests/performance/README.md`, `docs/testing/performance-baselines.md`, `docs/ops/journal/perf.md` | по одной короткой записи |

### Решения и альтернативы

- **D1 — группа как единица наблюдения.** Один зелёный поток и N запросов
  из него (`gevent.spawn`) дают чёткую границу эпизода; группировка по
  времени между пользователями — эвристика, которую нельзя судить.
  Отвергнуто: склейка статусов по timestamp-бакетам.
- **D2 — структурный JSONL, а не лог.** Читаемо, тестируемо, не зависит от
  формата логов Locust; тот же приём, что `findings.json` контура гонок.
- **D3 — вердикт = чистая функция над записями.** Логика (I1–I4,
  агрегация, exit code) не знает ни про HTTP, ни про Locust → юнит-тесты
  без стека; живое измерение проверяется отдельно на пайплайне.
- **D4 — профиль НЕ включается в гейт.** SPEC-0035 G1/AC3 фиксируют
  гейтовые профили как `verdict` (quick) и `load` (nightly); §3 (non-goals)
  запрещает менять политику гейта, §9 требует записанного решения
  калибровки для любого усиления. Ни спека, ни владелец не просили
  добавить `concurrency` в гейт; вердикт `clean/bug/env` не откалиброван на
  живом трафике (нет истории, нет порога шума). Включение сейчас дало бы
  либо невидимый advisory, либо неожиданный красный гейт. Поэтому:
  оракул активен **только под профилем `concurrency`**, гейт не тронут;
  вопрос включения — отдельное решение владельца после калибровки
  (см. Open questions).
- **D5 — 5xx = баг всегда.** Отказ по определению (409/403/422) — часть
  контракта; 500 — необработанный путь, и под конкуренцией он не «шум
  нагрузки», а дефект (прецедент: TASK-0294 — `UniqueViolation` вместо
  409).
- **D6 — env вместо ложного clean.** Нерешаемая группа не судит; если
  решаемых нет — `env`. Это защита от «зелёного по недоразумению»
  (fail-closed для вердикта, но не для пайплайна).
- **D7 — один агент на процесс не мешает I1.** `common.py` делит
  `_agent_token` между пользователями; повторный claim того же агента
  даёт 409 («task is already claimed»), поэтому «ровно один 2xx» остаётся
  верным и проверяемым. Разные агенты и N ключей — работа контура гонок
  (TASK-0220/T6), не дублируем.

### Тестовая матрица (AC ↔ тест)

| # | Тест | Тип | AC |
|---|------|-----|----|
| T1 | один 2xx + 3×409 → `clean` | unit positive | AC2 |
| T2 | два 2xx → `bug`, rule `two_winners` | unit negative | AC2 |
| T3 | 500 в группе → `bug`, rule `server_error` | unit negative | AC2 |
| T4 | 0 наблюдений → `env` / `no_observations` | unit boundary | AC2 |
| T5 | все группы 409 без пост-состояния → `env` / `no_decidable_group` | unit boundary | AC2 |
| T6 | `at_most_one_winner`, 0 победителей → `clean` | unit boundary | AC2 |
| T7 | 1 победитель, `active_claims = 0` → `bug` / `success_not_persisted` | unit negative | AC4 |
| T8 | 1 победитель, `active_claims = 2` → `bug` / `phantom_claim` | unit negative | AC4 |
| T9 | пост-состояние совпадает (агент победителя) → `clean`; чужой агент → `winner_mismatch` | unit positive | AC4 |
| T10 | 429/404 в группе → группа `inconclusive`, вердикт `env`, не `bug` | unit negative | AC3 |
| T11 | группа из 1 запроса → `skipped`, не судит | unit boundary | AC2 |
| T12 | `run_id`-фильтр отбрасывает чужие записи | unit boundary | AC3 |
| T13 | битая строка пропускается и считается; все битые → `env` | unit boundary | AC3 |
| T14 | `exit_code`: bug→3, clean/env→0 | unit | AC5 |
| T15 | `render_markdown` содержит вердикт, счётчики и находки | unit | AC5 |
| T16 | детерминизм: тот же вход → тот же JSON (findings отсортированы) | unit | AC5 |
| T17 | контракт сценария (текст): оракул импортируется, группа пишется с `expectation` | contract | AC1 |
| T18 | контракт раннера (текст): профиль `concurrency` зовёт оракул и возвращает 3 на `bug` | contract | AC1, AC6 |

### Риски

| Риск | Митигация |
|------|-----------|
| `gevent.spawn` внутри Locust-задачи искажает метрики сценария | задача с малым весом (`@task(3)`) и своим `name=` на каждый вызов группы |
| Рост `concurrency_observations.jsonl` | одна строка на группу, артефакт в `.gitignore`, никакой ротации (прогон = единицы тысяч строк) |
| В compose-контейнере (web UI) нет доступа к модулю | defensive import + явное предупреждение; живой путь — `runner.py` (host/CI) |
| Стена «стенд не поднят» → оракул не проверит себя вживую | вердикт считается по записям, юнит-тесты полные; живое измерение — на пайплайне/вручную (AC7, deferred evidence) |

### Рефакторинг

Триггер «file > 300 lines» превышен мягко: `runner.py` 279 → 333,
`scenario_concurrency.py` 191 → 339, новый `concurrency_oracle.py` 337.
Вынос сборки отчёта/CLI из `runner.py` и вынос probe-хелперов из сценария в
`locustfiles/contention.py` — долг с триггером «следующее касание этих
файлов» и сроком «до конца 0.19.x»; внутри фичи не рефакторю (AGENTS §3.2
разрешает мягкое превышение, жёсткий рефакторинг — отдельной задачей).

## Acceptance Criteria

- [x] **AC1** Сценарий `concurrency` создаёт группы конкуренции и пишет их
  в `results/concurrency_observations.jsonl` (run-id, expectation, attempts,
  post_state); раннер зовёт оракул для профиля `concurrency` и передаёт
  секцию в отчёт (`run_profile` → `run_concurrency_oracle`).
- [x] **AC2** `evaluate` — чистая функция: T1–T6, T11 зелёные (позитив,
  два победителя, 5xx, 0 запросов, все отказы, all-errors, размер 1).
- [x] **AC3** Env-семантика: T10, T12, T13 — unexpected-статусы, чужие
  записи и битые строки не дают `bug`.
- [x] **AC4** Пост-состояние: T7, T8, T9 — `success_not_persisted`,
  `phantom_claim`, согласованное состояние (+`winner_mismatch` в T9).
- [x] **AC5** Вердикт в отчёте: JSON-артефакт, markdown-секция, RC 3 на
  `bug` (T14–T16).
- [x] **AC6** Контракт связки: T17, T18; `pytest tests/performance
  tests/quality_gate` (112 passed) и `ruff` зелёные.
- [ ] **AC7** (deferred) Живое измерение: один прогон `--profile
  concurrency` на поднятом стеке даёт `clean` на честном коде; доказательство
  — артефакт `concurrency-verdict.json` из пайплайна/ручного прогона.
  Юнит-уровень закрыт сегодня, живой — на первом прогоне (сейчас стенд не
  поднимается по условиям задачи).

## Tests

См. матрицу в Design (T1–T18). Файл:
`tests/quality_gate/test_concurrency_oracle.py` — 18 тестов.

Red evidence (до реализации): `ImportError: cannot import name
'concurrency_oracle' from 'tests.performance'` — collection error; после
модуля и до связки падали ровно два контракт-теста (T17, T18).

## As-built

- `tests/performance/concurrency_oracle.py` — `evaluate` (I1–I4), `read_*
  /append_observation`, `exit_code` (3 = только `bug`), `render_markdown`,
  `write_verdict`, CLI `python -m tests.performance.concurrency_oracle`;
  находки ограничены `MAX_FINDINGS = 20`, `findings_total` сохраняет счёт.
- Записи одного `group` дедуплицируются (последняя), записи чужого `run`
  считаются `counts.filtered`, битые строки — `counts.malformed`.
- `scenario_concurrency.py` — задача `contended_claim_group` (`@task(3)`):
  приватный `urllib`-запрос на greenlet (FastHttpUser-сессия не делится
  между greenlet'ами), `joinall` с таймаутом, пост-состояние через
  `/tasks/{id}/claims`; kill по таймауту пишется как статус 0 (env).
- `runner.py` — `UPCP_PERF_RUN_ID` = timestamp прогона, `ORACLE_PROFILES`,
  `run_concurrency_oracle` (строковое событие + артефакты + markdown),
  исключение оракула не съедает отчёт по нагрузке (RC 2, отчёт пишется).
- Проверка CLI вживую: журнал из двух групп (один победитель / два) →
  `verdict=bug`, `rc=3`, `concurrency-verdict.md` с находкой `two_winners`.
- Гейт: профиль `concurrency` **не** добавлен ни в `quality:gate`, ни в
  `perf:verdict` (D4); изменений в `.gitlab-ci.yml` нет.
- Тесты лежат в `tests/quality_gate/` (рядом с `test_perf_verdict.py`), а не
  в `tests/performance/`: CI-шаг гоняет `pytest tests/quality_gate tests/race`,
  и тест рядом с модулем не собирался бы. Красная фаза и `ruff` — см. отчёт.


## Open questions

1. **Включать ли `concurrency` в `quality:gate`** (и в каком виде —
   advisory-строка в `quality-report` или отдельный джоб) — решение
   владельца после калибровки: не менее 20 зелёных прогонов профиля и
   известный уровень шума. Сейчас: профиль вне гейта (D4).
2. Нужен ли `at_most_one_winner`-группам пост-состояние по умолчанию
   (`/claims` после release-цикла) — сейчас пост-состояние читается только
   для claim-групп.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: `tests/quality_gate/test_concurrency_oracle.py` — collection
  error `tests.performance.concurrency_oracle` отсутствует; контракт-тесты
  T17/T18 падают на отсутствии вызова в сценарии/раннере
- Open questions: 2 (не блокирующие реализацию: включение в гейт — решение
  владельца, реализация от него не зависит)
- Approved: Dmitry 2026-12-04 — «делай» (постановка задачи TASK-0232,
  включая «включение профиля в гейт — только если следует из
  SPEC-0035/владельца, иначе за флагом с объяснением»)

## Develop evidence (2026-12-04)

- Слито батчем — MR **!204**, merge commit `8a2a73ba`; членский !198 закрыт.
- develop-пайплайн **821**: `quality:gate` зелёный, `race=0` — профиль
  `concurrency` гейтом по-прежнему не запускается (по SPEC-0035 §3/§9 это
  отдельное решение после калибровки).
- `tests/performance` + `tests/quality_gate` на develop — 255 passed (вместе с
  `tests/race`).
- Открытый вопрос владельцу: включить `concurrency` в гейт после ≥20
  калибровочных прогонов (сейчас оракул доступен через
  `--profile concurrency`).
