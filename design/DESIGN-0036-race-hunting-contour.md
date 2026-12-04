# DESIGN-0036 — Контур охоты за гонками

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Level:** feature
**Status:** approved
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-13

> Только контракты и решения. Реализация появится в задачах TASK-0219…0224.

## 1. Current state

### 1.1 Code map (сверено 2026-11-13)

| File | Key symbols | Ответственность |
|------|-------------|-----------------|
| `.gitlab-ci.yml:560-640` | `quality:gate` | поднимает тестовый стек, гоняет e2e/chaos/security/perf, считает `RC_*`, публикует `quality-report.md` |
| `.gitlab-ci.yml:590-596` | выбор профилей | `full` → chaos full / sec full / perf load; иначе quick / baseline / smoke |
| `.gitlab-ci.yml:616-620` | вердикт | `GATE = max(RC_E2E, RC_E2E_FE, RC_CHAOS, RC_SEC[, RC_PERF на quick])` |
| `.gitlab-ci.yml:505-513` | `rules:` | schedule → `QUALITY_PROFILE=full`; `develop` → quick |
| `tests/quality_gate/aggregate.py:172-186` | `build_report` | `suites = {performance, chaos, security}` → md/json |
| `tests/performance/config/profiles.yaml:113-123` | `concurrency` | 50 users / 3m / `scenario_concurrency` / `error_rate_pct: 15.0` |
| `tests/performance/locustfiles/scenario_concurrency.py:57-69` | `race_claim` | допускает любой `200/201/409/403`, падает только на прочих — оракула нет |
| `backend/app/delivery/service.py:40-45` | `FeatureService.create` | TOCTOU по slug: `query` → `if existing` → `insert` |
| `backend/app/delivery/workflow.py:34-54` | `TaskWorkflow.claim` | check-then-insert: чтение, проверка статуса, поиск активного claim, вставка |
| `backend/app/delivery/models.py:118-125` | `uq_task_claim_active` | частичный уникальный индекс по `task_id` при `state='active'` |
| `backend/app/api/v1/task_workflow.py:61-86` | `claim_task` | HTTP-обёртка claim |
| `backend/tests/test_agent_role_catalog.py:47-48,109-151` | `_ALLOWED_TOOLS`, `test_fetching_roles_cannot_write` | контракт каталога ролей |
| `pyproject.toml:50-54` | `markers` | только `slow`, `integration`, `unit` |
| `scripts/gen_contracts.py` | генерация | `docs/contracts/openapi.json` (102 пути / 138 операций) |

### 1.2 Flow in plain language

Гейт поднимает `upcp-test-ci`, прогоняет последовательные наборы, собирает
RC и вердикт. Конкурентность не проверяется: профиль `concurrency`
существует, но не выбирается; его сценарий не имеет инварианта; допуск
`error_rate_pct: 15.0` скрывает редкие 500. Статический аудит TASK-0211
видит только «хендлер без явного commit», а семантические гонки
(check-then-insert, lost update) ему не видны.

### 1.3 Data and external calls

Таблиц не добавляем. Внешние вызовы — только HTTP к стенду; артефакты на
диске (`tests/race/results/<run-id>/`). Стенд — compose-проект контура
(изолированный, §2.5).

### 1.4 Existing tests

`backend/tests/` — 1697 unit/contract; `tests/performance|security|chaos|e2e` —
последовательные наборы; `backend/tests/test_engine_dedup.py` фиксирует
исключения для мультиengine-проб; `tests/quality_gate/test_aggregate.py` —
10 тестов на отчёт. Пробел: ни одного инварианта одновременности.

### 1.5 Relevant smells

- `aggregate.py` знает три набора жёстко (`suites = {...}`) — точка
  расширения есть, но без схемы.
- `race_claim` дублирует знание об ожидаемых кодах без проверки «ровно один».
- Каталог ролей фиксирует 9 записей; добавление роли требует обновления
  контракта (там же, где `_ALLOWED_TOOLS`).

## 2. Target design

### 2.1 Components and responsibilities

| Компонент | Путь | Ответственность |
|-----------|------|-----------------|
| H hypothesis-engine | `tests/race/hypotheses/<area>.yaml` | версионируемое знание: гипотеза → провокация → оракул |
| S scenario-generator | `tests/race/scenarios/test_<area>_<Tn>.py` | pytest-сценарии: barrier, seed, N воркеров |
| O oracles | `tests/race/oracles.py` | `O1..O13`, детерминированные проверки наблюдений |
| X executor | `tests/race/runner.py` | профили `smoke|nightly`, сбор наблюдений, классификация, отчёт |
| R reporter | `tests/race/results/<run-id>/` | `findings.json`, `repro.sh`, `logs/` |
| роль | `.qwen/agents/race-hunter.md` | генерация гипотез и сценариев, чёрный ящик |

### 2.2 Interfaces and contracts

```text
python tests/race/runner.py --profile smoke|nightly [--area delivery] \
       --base-url http://localhost:3xxx --report
exit 0 clean | 1 confirmed bug | 2 env failure
```

- **Гипотеза (YAML):** `id`, `class` (T1..T15), `area`, `endpoint`,
  `provocation`, `oracle` (O*), `expected`, `repeats`.
- **Оракул:** `callable(observation) -> Verdict(ok|violated, detail)`;
  реестр `ORACLES: dict[str, Oracle]`; ошибка в оракуле — `env`, не `bug`.
- **Наблюдение:** запрос (метод, путь, тело), ответ (код, тело),
  `connection_id`, `t_ms`, seed.
- **findings.json:** `run_id`, `profile`, `started_at`, `duration_s`,
  `tokens_used` (nullable), `findings[]` с `fingerprint`, `class`,
  `endpoint`, `oracle`, `reproducibility` (k/N), `verdict`
  (`bug|probabilistic bug|flake|env|expected`), `repro_path`, `severity`,
  `suspected_layer` (гипотеза).
- **fingerprint** = `sha1(class + method + path + oracle)`; повтор
  инкрементит счётчик, а не создаёт новую находку.
- **aggregate:** `suites["race"]` рядом с `performance/chaos/security`;
  гейт печатает `RC_RACE`.

### 2.3 Data model and migrations

Нет. Миграций нет; артефакты — файлы, чистятся по возрасту (30 дней).

### 2.4 Main and failure sequences

```text
H → S: гипотеза → сценарий (barrier + seed)
S → X: N воркеров одновременно
X → O: наблюдения
O → R: violated? → классификация (повторы) → findings.json + repro.sh
```

- **Стенд не поднялся / health ≠ 200:** все гипотезы `env`, exit 2,
  отчёт всё равно пишется.
- **Таймаут гипотезы (T гипотезы > 90 s):** гипотеза `env`, следующая.
- **Доля повторов < 1/20:** `flake`, в гейт не попадает.
- **Бюджет времени прогона (60 мин):** новые гипотезы не стартуют,
  частичный отчёт.

### 2.5 Config, security, observability

- `RACE_BASE_URL` обязателен; allowlist хостов — только локальные
  `localhost`/`127.0.0.1` и compose-имена контура; прод/stage запрещены
  кодом (`runner.py`), не соглашением.
- Отдельный compose-проект контура (не `upcp-test-ci`), свой префикс портов,
  данные помечаются `race-<run-id>-`; деструктив — только над созданными
  объектами.
- Наблюдаемость: `duration_s`, `repeats`, `verdict` в `findings.json`;
  строка `RCs: … race=…` в гейте; ссылка на артефакт в отчёте.
- Секретов нет: пароль стенда из env, как у существующих наборов.

## 3. Decisions

| ID | Решение | Почему |
|----|---------|--------|
| D1 | Отдельная роль `race-hunter`, а не расширение `cybersecurity-engineer` | чёрный ящик должен быть свойством allowlist, а не дисциплиной (владелец 2026-11-13) |
| D2 | Основной режим — ночной контур; в `quality:gate` только smoke-подмножество; on-demand — для инцидентов | тяжёлый пайплайн на батч дорог (AGENTS §4.2), ночная нагрузка дешевле и не блокирует (владелец) |
| D3 | Пилот без потолка токенов, с замером и потолком до M2 | на пилоте важна чувствительность метода, экономия преждевременна (владелец) |
| D4 | Пилот M0 — T1 (`POST /projects`) + T6 (`claim`) | T1 проверяет чувствительность на известном баге, T6 — на новую находку (владелец) |
| D5 | Гипотезы — YAML в git, сценарии — pytest | знание версионируется и ревьюится, а не живёт в прогоне LLM |
| D6 | Вердикт выносит код-оракул, LLM только предлагает гипотезы и объясняет | гейт не должен зависеть от недетерминизма модели |
| D7 | Промоушен сценария в постоянный набор — только с подтверждённым багом и repro; ревью — владелец (AGENTS §4.1) | иначе `tests/race/` превращается в свалку |
| D8 | On-demand — правила `trigger`/`web` в TASK-0222; fallback — ручной `glab api`-триггер, если rules не добавить | `workflow.rules` сейчас не содержит `trigger`/`web`; контур не должен от этого зависеть |
| D9 | Skills роли живут в `.qwen/skills/` и версионируются исключением в `.gitignore` (как `.qwen/agents/`) | сейчас skills только user-level (`~/.qwen/skills`), `.qwen/*` игнорируется — проектные навыки иначе не доедут до CI и других машин |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Включить профиль `concurrency` в гейт как есть | нет оракула: 15 % ошибок и любой из 200/201/409/403 считаются нормой |
| Полный набор в MR-пайплайне | +3–8 мин на MR, высокий флак, дублирует ночной контур |
| Только LLM-судья без оракулов | недетерминированный вердикт, гейт начнут игнорировать |
| Чинить все 29 POST-хендлеров в рамках этой спеки | смешивает контур наблюдения с продуктовым фиксом (TASK-0211) |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Test | Type | Позитив/негатив/граница |
|----|------|------|--------------------------|
| AC1 | `tests/race/scenarios/test_delivery_t1.py` + два прогона | integration | позитив (pre-fix находка), негатив (develop чисто) |
| AC2 | `test_oracles.py`, `test_delivery_t6.py` | unit + integration | негатив (два успеха), граница (один успех) |
| AC3 | джоб `race:hunt`, лог | CI-check | граница (60 мин, exit-коды) |
| AC4 | `test_dedup.py` | unit | позитив + повтор |
| AC5 | `test_classifier.py` | unit | 5 кейсов вердиктов |
| AC6 | журнал | manual pilot | 2 недели |
| AC7 | `test_agent_role_catalog.py` | CI-check | негатив (роль с записью в backend) |
| AC8 | гейт + `quality-report.json` | CI-check | позитив (ключ `race`) |

### 4.2 Red evidence

`tests/race/test_contour_contract.py` — 5 failed: нет `runner.py`,
`oracles.py`, `hypotheses/delivery.yaml`, `race` отсутствует в маркерах
`pyproject.toml` и в `build_report`. Прогон: `python -m pytest tests/race -q`.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| `aggregate.py` > 300 строк | нет (233) | debt: при добавлении 4-го набора — отдельная задача |
| `runner.py` > 300 строк | нет (новый) | порог: при превышении — разделить executor/classifier |
| Дублирование auth-хелперов `tests/performance/locustfiles/common.py` | да, риск | переиспользовать импортом, не копировать |

## 6. Rollout and rollback

1. M0–M1 — только локально/вручную, гейт не меняется.
2. M2 — джоб `race:hunt` (schedule + trigger), отчёт-артефакт, гейт не блокирует.
3. M3 — smoke-подмножество в `quality:gate` с `RC_RACE`; откат — вернуть
   `RC_RACE` в report-only (одна строка rules), затем удалить вызов.

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0219 | runner + oracles O1 + T1-калибровка (pre-fix/develop) | — |
| TASK-0220 | O4/O5 + T4 (slug) и T6 (claim) | 0219 |
| TASK-0221 | роль `race-hunter` + 2 skills + контракт каталога | — |
| TASK-0222 | джоб `race:hunt`: ночной + on-demand, изолированный стенд | 0219–0221 |
| TASK-0223 | `RC_RACE` + `suites["race"]` в гейте | 0222 |
| TASK-0224 | runbook, INDEX, журнал, промоушен-правила | 0223 |

## 8. Open questions

Нет. D7/D8 закрывают перенос вопросов Q5/Q6 из черновика; при возражении
владельца — `REOPENED`.

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| 2026-11-13 | Review (Q1–Q4) | Dmitry | место/роль/бюджет/пилот выбраны |
| 2026-11-13 | APPROVED | Dmitry | «Согласен. Подтверждаю.» |
