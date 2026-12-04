# TASK-0272 — T5: двойной сабмит компонента (один объект, 409 на повтор)

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (§16, T5)
**Design:** `## Design` ниже (standard, в рамках SPEC-0036)
**Status:** done (2026-12-04) — проба в smoke, clean 0/5 на честной сборке
**Level:** standard
**Branch:** `feature/TASK-0272-t5-double-submit`
**Created:** 2026-12-03
**Source:** таксономия `docs/ops/race-taxonomy.md` (T5 — пустой слот в smoke); решение владельца «T5 в smoke»

## Проблема

Класс T5 («двойной сабмит / идемпотентность») входит в smoke-профиль
(`PROFILE_CLASSES`), но ни одной пробы класса нет: слот пуст с 2026-11-16.
Клиент, повторивший `POST` (ретрай после таймаута, двойной клик), сейчас ничем
не проверяется: второй объект или 500 прошли бы мимо гейта.

В UPCP нет `Idempotency-Key`, поэтому проверяемый контракт класса — «один
эффект, один объект» на уникальном ключе, который сервер выводит сам: slug
компонента из имени.

## Design

- **Сценарий** `delivery_t5_component_double_submit.py`: проект (сетап) →
  барьер из N=8 → все отправляют **один и тот же** payload компонента **без
  slug** (`{"name": "race dup <uuid> component"}`) → затем тот же payload
  повторяется один раз (ретрай клиента). Наблюдения — по одному на попытку,
  включая ретрай; O4 судит набор статусов.
- **Гипотеза** `delivery-t5-component-double-submit` в `hypotheses/delivery.yaml`:
  `class: T5`, `oracle: O4`, `profile: smoke` (класс T5 уже в smoke).
- **Ожидание:** один 201, все остальные 409, объект один; второй 201 или 500 —
  нарушение. `ComponentService.create` уже обёрнут `conflict_on_unique`
  (TASK-0290), поэтому проба должна быть зелёной — это регресс-защита и
  покрытие новой области (`structure`).
- **Контракт-тест** паритета: гипотеза объявлена, оракул O4, сценарий существует.

## Acceptance criteria

- [x] **AC1** Проба объявлена, `class: T5` → smoke, контракт-тест зелёный.
- [x] **AC2** Живой прогон: `clean (0/5) — O4: exactly one winner among 9`
      (8 параллельных + ретрай). Второго 201 нет.
- [x] **AC3** 500/второй 201 не найдены — фикс не потребовался
      (`ComponentService.create` уже обёрнут `conflict_on_unique`, TASK-0290).

## Evidence (2026-12-03, стенд `upcp-race` :38084)

| Сборка | Результат |
|---|---|
| честная | `clean (0/5)` — exactly one winner among 9 |
| мутант: `conflict_on_unique` убран из `ComponentService.create` (`docker cp` + restart) | `probabilistic bug (6/10)` — 1×500 вместо 409 |

Мутант ловится — значит проба чувствительна (в отличие от T1-проб: уникальный
индекс срабатывает в каждом повторе, окно открывается под конкуренцией).
Стенд погашен: контейнеры 0, `/tmp/upcp-race-*` 0, `.env.race` и мутант
удалены.

## Design gate

- Level: standard (в рамках SPEC-0036 §16)
- Design: `## Design` выше
- Red evidence: контракт-тест падает до появления гипотезы и сценария
- Open questions: 0
- Approved: Dmitry 2026-12-03 — «Сливай !183, потом T5 в smoke»

## Closure (2026-12-04)

Слито в develop (`91abb29`, MR !184). Подтверждено develop-пайплайном **775**
(`9d728db`): `success`, `quality:gate` `exit 0`,
`RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0 race=0`,
`delivery-t5-component-double-submit: clean (0/5) — exactly one winner among 9`.
Локально `tests/quality_gate tests/race` — **180 passed**.
