# DESIGN-0039 — Доверие к контуру: порог, изоляция, O6, канарейка

**Spec:** `specs/SPEC-0039-contour-trust.md`
**Level:** feature
**Status:** approved (оформлено ретроспективно 2026-12-02 по факту реализации)
**Owner:** Dmitry
**Approved:** Dmitry 2026-12-02 — «Оформи шумовой порог…», «Оформи таймаут и изоляцию гипотез», «Оракул follow-up GET после 2xx — давай», «Оформи недельную мутация-канарейку»

> Контракты и решения. Код — только контракты, ≤10 строк.

## 1. Current state (verified against real files 2026-12-02)

### 1.1 Code map

| File | Key symbols | Responsibility |
|---|---|---|
| `tests/race/runner.py` | `classify`, `needs_more_evidence`, `_judge`, `_detail_and_rate`, `run`, `_write_report` | исполнение, классификация, отчёт |
| `tests/race/contract.py` | `Observation.check`, `Verdict`, `RunContext.retries_for` | value objects |
| `tests/race/oracles.py` | `o1`, `o4`, `o5`, `o6_success_then_visible`, `ORACLES` | инварианты |
| `tests/race/scenarios/delivery_t1_project_persisted.py` | `run` | проба «create → readback» |
| `tests/race/canary.py` | `ANCHOR`, `MUTANT`, `mutate`, `verify`, `main` | мутация и проверка канарейки |
| `tests/race/hypotheses/delivery.yaml` | T1×2, T4×3, T6 | версионируемое знание |
| `.gitlab-ci.yml` | `race:hunt` (+ canary-блок), `quality:gate` | исполнение в CI |

### 1.2 Flow

`run()` → бюджет → `run_hypothesis` → `_judge` (wait_for + изоляция + добор) →
`classify` → `_detail_and_rate` → `findings.json` → notify. Канарейка:
`verify(clean)` → `mutate` → restart → `verify(bug)`.

### 1.3 Data and external calls

`findings.json` (+ `outcome`, `skipped_hypotheses`, `context`, `provocation`,
`expected`); Docker (`compose cp`, `restart`); GitLab/Telegram — через SPEC-0038.

### 1.4 Existing tests

`test_classifier.py` (16), `test_isolation.py` (7), `test_oracles.py` (O6 ×5),
`test_canary.py` (12), `test_contour_contract.py` (паритет гипотеза→оракул→сценарий),
CI-контракты. Пробелы: нет живого CI-прогона канарейки (ждёт понедельника/play).

### 1.5 Smells

`runner.py` ≈ 500 строк (4 ответственности: исполнение, классификация, бюджет,
notify-плумбинг). Триггер рефакторинга — следующее расширение.

## 2. Target design

### 2.1 Components

- `classify` — чистая функция по содержательным попыткам.
- `needs_more_evidence` + `_judge` — добор выборки и изоляция попытки.
- `o6_success_then_visible` — инвариант «2xx читается».
- `canary.py` — мутация по якорю + verify с ожиданием `clean|bug`.

### 2.2 Interfaces and contracts

```text
classify(verdicts) -> "clean" | "flake" | "env" | "probabilistic bug" | "bug"
_judge(hypothesis, ctx, attempt, *, timeout) -> list[Verdict]
needs_more_evidence(verdicts) -> bool
Observation(..., check: "" | "write" | "readback")
canary mutate <path> -> 0 | 2 (anchor gone)
canary verify <run_dir> --expect clean|bug [--notify] -> 0 | 1 | 2
```

Правила (контракт):

```text
bug               := все содержательные провалились, их >= 2
probabilistic bug := нарушения >= 2 и доля >= 20% содержательных
flake             := есть нарушения, но ниже порога (в т.ч. 1 из 5)
env               := нет содержательных ответов
```

### 2.3 Data model

Без схемы. Новые поля отчёта: `outcome`, `skipped_hypotheses`, `context`,
`provocation`, `expected`, `probe`.

### 2.4 Sequences

- **Нарушение:** попытка → violation → `needs_more_evidence` (conclusive<10,
  не все провалились) → +5 → повторная классификация.
- **Таймаут:** `wait_for` → `env: timeout after Ns` → следующий повтор.
- **Сбой сценария:** исключение → `env: scenario crashed: …` → прогон идёт.
- **Бюджет:** перед гипотезой elapsed > budget → `skipped_hypotheses`, отчёт
  `budget_exhausted`, exit 0.
- **Канарейка:** honest verify clean → cp/mutate/cp/restart → verify bug →
  падение (exit 1) + Telegram.

### 2.5 Config, security, observability

`RACE_ATTEMPT_TIMEOUT` (90), `RACE_RUN_BUDGET` (2700), `RACE_CANARY` (флаг
расписания). Безопасность: мутация только в контейнере стенда; allowlist
localhost/`app`. Логи: `canary[...]`, `WARN budget`, `event=race_notify`.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | судить только по содержательным попыткам | env-шум не должен давать «bug» или прятать его |
| D2 | `bug` требует ≥2 провалов | один провал — лид, не доказательство |
| D3 | `probabilistic` = ≥2 и ≥20 % | редкий дефект не должен спамить; 1/5 — flake |
| D4 | авто-добор 5→10, ≤2 блока | выборка решает, ночь не удорожается без нарушений |
| D5 | таймаут попытки 90 с → env | зависание не убивает джоб |
| D6 | исключение сценария → env | сломанная проба не отменяет остальные |
| D7 | бюджет 45 мин + частичный отчёт | «час джоба» уходит на стек и снос; частичное честно помечено |
| D8 | O6 требует разметки write/readback | оракул не гадает, что чему соответствует |
| D9 | O6: не-2xx запись — тоже нарушение | slug уникален, конфликт невозможен |
| D10 | канарейка строго `bug` | probabilistic = проба еле видит мутант |
| D11 | мутант по якорю, не копия | устаревшая копия молчит, якорь падает громко |
| D12 | канарейка внутри `race:hunt` по флагу | не плодим второй стек и второй джоб |

### Alternatives

| Alternative | Why rejected |
|---|---|
| поднять повторы всем | дорого в зелёную ночь |
| 20 повторов всегда | T4/T6 умножают время, добор дешевле |
| мутант копией `service.py` | устаревает при рефакторинге молча |
| отдельный джоб канарейки | второй стек, дублирование bring-up |
| O6 без разметки (угадывать пары) | хрупко и ложно |

## 4. Tests

### 4.1 AC ↔ test

| AC | Test | Type |
|----|------|------|
| AC1–AC3, AC10 | `test_classifier.py` (16) | unit |
| AC4–AC7 | `test_isolation.py` (7) | unit |
| AC8 | `test_oracles.py` O6 ×5 + живой мутант | unit + manual pilot |
| AC9 | `test_canary.py` (12) + CI-контракт + живой прогон | unit + CI + manual pilot |

### 4.2 Red evidence

- Классификатор: 10 failed (`test_one_violation_in_five_is_a_flake` и др.).
- Изоляция: 6 failed (`_judge` без `timeout`, `run` без бюджета).
- O6: collection error — оракула не было.
- Канарейка: collection error + red-проверка `git stash` модуля.
- Живые калибровки: T6 мутант `bug 5/5` (TASK-0294), O6 мутант `bug 5/5`,
  канарейка `clean`/`bug` — до коммитов.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---|---|---|
| `runner.py` > 500 строк | да | вынести `_judge`+`classify` в `tests/race/judge.py` при следующем росте |
| `explain.py` тексты дублируют issue-текст | нет | issue использует те же функции |
| Канарейка знает путь приложения | да (осознанно) | якорь документирован; смена пути — обновить `canary.py` |

## 6. Rollout and rollback

- Rollout: merge → строже порог (меньше ложных красных), таймаут/бюджет
  действуют сразу, канарейка — по понедельникам.
- Rollback: revert `fix(race): a single violation…`, `fix(race): isolate…`,
  `feat(race): O6…`, `feat(race): a weekly canary…`; схема не менялась.
