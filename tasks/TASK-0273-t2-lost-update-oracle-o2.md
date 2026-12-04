# TASK-0273 — T2: потерянное обновление и оракул O2

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (таксономия: класс T2, оракул O2)
**Design:** `## Design` ниже (standard, в рамках SPEC-0036 — как T5 §16)
**Status:** done (2026-12-04) — O2 и проба T2 в nightly, калибровка мутантом
**Level:** standard
**Branch:** `feature/TASK-0273-t2-lost-update`
**Created:** 2026-12-04
**Source:** `docs/drafts/race-contour-analysis-2026-12-02.md` P2.6; пустой слот T2/O2 в `docs/ops/race-taxonomy.md`

## Проблема

Класс T2 («потерянное обновление») в таксономии объявлен, но пробы и оракула
нет: `oracles.py` знает только O1/O4/O5/O6. Классический сценарий — два
клиента правят **разные** поля одной строки, а второй записывает всю строку
из устаревшего снимка, затирая принятое изменение первого.

Сегодня `PATCH /api/v1/projects/{id}` безопасен: хендлер берёт
`body.model_dump(exclude_unset=True)`, сервис делает `setattr` только по
присланным полям, и SQLAlchemy обновляет только изменённые колонки. То есть
проблема **не воспроизводится сейчас** — проба нужна как регресс-защита от
рефакторинга в «прочитать строку → записать её целиком» (ORM `merge`,
`update().values(**)` из снимка, кеш), а O2 понадобится ещё T3 и T15.

## Design

### D1. Провокация

`PATCH` одной строки четырьмя клиентами за `asyncio.Barrier`, каждый — **своё**
поле проекта: `name`, `slug`, `description`, `status`. Значения уникальны
(`...-<seed>-<uuid>`), поэтому конфликтов уникальности нет: любой не-2xx —
нарушение, а не легитимный 409. После барьера — один `GET` по `id`.

Почему разные поля: при одном и том же поле «последний победил» — законный
контракт, потерянного обновления там нет.

### D2. Контракт наблюдений — добавить `payload`

`Observation` получает `payload: str = ""` (JSON-текст, additive-дефолт, как
`check` в TASK-0298):

- у `write` — тело, которое клиент отправил;
- у `readback` — тело, которое сервер вернул.

Оракул обязан сравнивать значения, а не коды; иначе O2 неотличим от O6.

### D3. Оракул O2

`o2_accepted_changes_are_visible`:

| Условие | Вердикт |
|---|---|
| нет `write`-наблюдений | `env` (проба не сделала работу) |
| `write` не 2xx | нарушение: «PATCH поля X ответил N» |
| нет `readback` или его `payload` не разбирается | `env` |
| `readback` не 2xx | нарушение: строка исчезла после принятых правок |
| значение принятого поля в `readback` ≠ отправленному | нарушение, с именем поля и обоими значениями |
| все принятые значения на месте | `ok` |

`env` важнее «нарушения»: сломанная проба не должна выглядеть дефектом
продукта (SPEC-0039 §шум).

### D4. Гипотеза и профиль

`delivery-t2-project-lost-update`, `class: T2`, `oracle: O2`, `profile: nightly`.
В smoke не идёт: класс T2 не входит в `PROFILE_CLASSES["smoke"]`, а
промоушен в гейт — отдельное решение после калибровки (P3.15 анализа).
`SEVERITY["T2"] = "medium"` — метаданные одной строки, не деньги и не
машина состояний (у T3 будет выше).

### D5. Калибровка (обязательна)

Честная сборка — `clean 0/5`. Мутант: в `ProjectService.update` снимок строки
берётся **до** паузы, затем пишутся все четыре колонки из снимка
(`time.sleep(0.05)` между чтением и записью) — это модель `session.merge`
отсоединённого объекта. Проба обязана дать `bug` (≥2 нарушения), иначе
оракул слеп и задача не закрывается. Стенд сносится в том же заходе.

### D6. Границы

- Не трогаем `delivery`/`structure` PATCH-ручки этой задачей — только
  `projects`; другие области — отдельные задачи (P2.7).
- Не меняем поведение продукта: вся правка — в `tests/race/**` + docs.
- Write skew (T3/O3) — отдельная задача, O2 не переиспользуется «на глазок».

## Acceptance criteria

- [x] **AC1** O2 на подставных наблюдениях: все значения на месте → `ok`;
      потеряно одно поле → красный с именем поля; не-2xx `write` → красный;
      `readback` 404 → красный; нет тегов/`payload` → `env`.
- [x] **AC2** Гипотеза объявлена (`class: T2`, `oracle: O2`), сценарий
      существует и размечает `write`/`readback`, контракт-тест зелёный.
- [x] **AC3** Живой прогон на стенде: честная сборка `clean 0/5`, мутант D5 —
      `bug`; стенд погашен.
- [x] **AC4** `docs/ops/race-taxonomy.md` (строка T2 → имя пробы; O2 →
      «реализован»), `SEVERITY["T2"]`, `PROJECT_STATUS.md`.
- [x] **AC5** `tests/race` + `tests/quality_gate` зелёные; `quality:gate` не
      меняется (класс T2 в smoke не входит).

## Evidence (2026-12-04, стенд `upcp-race` :38084)

| Прогон | Итог |
|---|---|
| честная сборка | `clean (0/5) — O2: every accepted change is visible (4 field(s))` |
| мутант: `update` пишет всю строку из снимка, взятого до `time.sleep(0.05)` | `bug (5/5) — O2: name was accepted as 'Lost update …' but the read-back shows 'Race T2 …' — an accepted change was lost (+2 more)` |

- Red evidence: `ImportError: cannot import name 'o2_accepted_changes_are_visible'`
  до реализации оракула.
- `tests/race` + `tests/quality_gate`: **187 passed** (было 180, +7).
- Стенд снесён: контейнеров `upcp-race` — 0, `/tmp/upcp-race-*` — 0,
  `.env.race` и мутант удалены; образ не менялся (`docker cp` правил только
  контейнер).

## Files

| Файл | Что |
|---|---|
| `tests/race/contract.py` | `Observation.payload` |
| `tests/race/oracles.py` | `o2_accepted_changes_are_visible`, `ORACLES["O2"]` |
| `tests/race/scenarios/delivery_t2_lost_update.py` | сценарий D1 |
| `tests/race/hypotheses/delivery.yaml` | гипотеза D4 |
| `tests/race/test_oracles.py` | 5–6 тестов O2 |
| `tests/race/test_contour_contract.py` | паритет гипотеза→оракул→сценарий |
| `tests/race/runner.py` | `SEVERITY["T2"]` |
| `docs/ops/race-taxonomy.md`, `docs/ops/race-hunting.md` | матрица и оракулы |

## Tests (red first)

| # | Test | Type | AC |
|---|---|---|---|
| T1 | `test_o2_passes_when_every_accepted_field_is_visible` | unit | AC1 |
| T2 | `test_o2_names_the_lost_field` | unit | AC1 |
| T3 | `test_o2_rejects_a_write_that_was_not_accepted` | unit | AC1 |
| T4 | `test_o2_a_row_that_vanished_after_accepted_changes_is_a_violation` | unit | AC1 |
| T5 | `test_o2_without_a_readback_is_environment` | unit | AC1 |
| T6 | `test_o2_refuses_to_guess_without_a_parsable_payload` | unit | AC1 |
| T7 | `test_the_lost_update_probe_is_wired_end_to_end` | contract | AC2 |

## Design gate

- Level: standard (в рамках SPEC-0036; прецедент — TASK-0272/T5 §16)
- Design: этот раздел
- Red evidence: тесты O2 пишутся первыми (оракула нет — красные)
- Open questions: 0
- Approved: Dmitry 2026-12-04 — «Утверждаю дизайн T2»
