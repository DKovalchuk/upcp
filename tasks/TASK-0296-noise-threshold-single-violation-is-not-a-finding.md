# TASK-0296 — Шумовой порог: одиночное нарушение — не находка

**Spec:** `specs/SPEC-0039-contour-trust.md` (R1–R4, AC1–AC4)
**Design:** `design/DESIGN-0039-contour-trust.md` (D1–D4); `## Design` ниже — as-built
**Status:** done (2026-12-04) — порог в develop, 16 тестов классификатора
**Level:** standard
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** анализ зрелости контура (P1.1), `docs/drafts/race-contour-analysis-2026-12-02.md`

## Проблема

`classify` при 5 повторах объявляет `probabilistic bug` уже при **одном**
нарушении: `len(violated) * 5 >= len(verdicts)` → 1×5 ≥ 5. Дальше это
создаёт GitLab issue и будит Telegram. Одно случайное нарушение (флак стенда,
таймаут, единичный 500) превращается в карточку, которую нужно разбирать.

Обратная сторона: выборка в 5 повторов слишком мала, чтобы отличать редкий
дефект от шума — «1 из 5» и «1 из 20» сейчас неразличимы, потому что 20
повторов никто не гоняет.

## Design

1. **Порог (classify).** Считаем по *содержательным* наблюдениям (не `env`):
   - нет содержательных → `env`;
   - нет нарушений → `clean`;
   - все содержательные нарушены и их ≥ 2 → `bug` (детерминированно сломано);
   - нарушений ≥ 2 **и** их доля ≥ 20 % → `probabilistic bug`;
   - иначе (в том числе одиночное нарушение) → `flake`.
2. **Авто-повтор (run_hypothesis).** Любое нарушение при выборке < 10
   добивается блоками по 5 повторов в том же прогоне, максимум 2 блока
   (`MIN_EVIDENCE=10`, `EXTENSION_BLOCK=5`, `MAX_EXTENSIONS=2`). Если уже `bug`
   — не добиваем: доказательство не нужно.
3. **Честные поля находки.** `reproducibility` — реальные нарушения к общему
   числу попыток (env-ошибки не выдаются за нарушения); `detail` берётся из
   содержательного нарушения, а не из транспорта.
4. **Молчание на `flake`.** Issue и Telegram — только для `bug` /
   `probabilistic bug`; `flake` остаётся в `findings.json` и в логе прогона.

**Почему так.** Это ровно риск SPEC-0036 §11: «флак-репутация гейта —
гейт перестанут читать». Одиночное нарушение остаётся информацией, но не
становится тревогой; уменьшать шум удалением данных нельзя.

## Acceptance criteria

- [x] **AC1** 1 нарушение из 5 → `flake` (issue и Telegram не создаются).
      `test_one_violation_in_five_is_a_flake`.
- [x] **AC2** 2 нарушения из 10 → `probabilistic bug`; 1 из 10 → `flake`.
- [x] **AC3** 5 из 5 (или все содержательные) → `bug` без добивки повторов
      (`test_a_deterministic_failure_keeps_its_five_repeats`).
- [x] **AC4** При первом нарушении прогон добивает выборку до 10
      (`test_judge_extends_the_sample_after_the_first_violation`), потолок —
      `MAX_EXTENSIONS=2`; чистая проба остаётся на 5.
- [x] **AC5** `detail` находки не подменяется транспортной ошибкой
      (`test_the_detail_prefers_a_real_violation_over_transport_noise`).

## Evidence (2026-12-02)

- Красные до реализации 10 тестов → 16 passed: `tests/race/test_classifier.py`.
- Полный `tests/race` + `tests/quality_gate`: **150 passed**, ruff clean.
- Обновлён контракт `test_contract.py`: два реальных провала из трёх попыток
  с одним `env` остаются `bug` — env не прячет нарушение, но и не считается
  им.
- Практический эффект: гейт и ночь краснеют только на воспроизведённом
  нарушении (≥2 из ≥10), одиночный сбой остаётся `flake` в отчёте и больше
  не создаёт issue и не будит Telegram.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: таблица классификатора — тесты пишутся первыми (текущий код
  даёт `probabilistic bug` на 1/5 и падает на AC1/AC2)
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Оформи шумовой порог отдельной задачей и
  сделай.»

## Closure (2026-12-04)

Слито в develop (`130054a`, MR !183). На develop-пайплайне **775** (`9d728db`)
все 9 проб smoke `clean (0/5)` (T6 и T2 идут только в nightly): порог не
потребовал ни одного добивочного блока,
`race=0`. Локально `tests/quality_gate tests/race` — **180 passed** (в т.ч.
`test_classifier.py`, 16 тестов).
