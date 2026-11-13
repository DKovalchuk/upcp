# TASK-0192 — Синхронизировать bootstrap-генератор с Design Gate и Batch merges

**Spec:** `specs/SPEC-0030-design-gate.md` (AC9)
**Design:** `design/DESIGN-0030-design-gate.md` §5
**Status:** DONE 2026-11-13 — member !149 → batch, batch MR !151 →
develop `e628788`, develop #659 all-green, dev `:3073` healthy
**Level:** standard
**Depends on:** TASK-0190
**Created:** 2026-11-08

## Goal

Устранить расхождение между живыми правилами и встроенными копиями в
`bootstrap_upcp.py`: новые проекты должны получать Design Gate, P1–P17,
batch-правила, шаблоны (SPEC/DESIGN/TASK/BATCH) и preflight.

## Non-goals

- Не переписывать весь scaffold и не менять генерируемый стек.
- Не трогать живые `AGENTS.md` / `docs/04` (они — источник истины).

## Design

Варианты (выбрать при старте задачи, зафиксировать в `## Design`):

1. **Точечная синхронизация** — обновить `FILES["AGENTS.md"]` §4.1/§4.2,
   `FILES["docs/04-spec-flow.md"]`, `FILES["docs/10-git-conventions.md"]`,
   `FILES["prompts/01..."]`, добавить `FILES["docs/templates/*"]`,
   `FILES["docs/ops/merge-batches.md"]` и `FILES["design/README.md"]`.
2. **Retire bootstrap** — если генератор больше не используется, пометить
   deprecated и удалить в отдельной задаче.

Критерий выбора: используется ли `bootstrap_upcp.py` для новых проектов
после 2026-01-01 (проверить README/коммиты/упоминания).

## Design (standard, 2026-11-12)

**Ответ на open question.** `bootstrap_upcp.py` живой: дорабатывался
2026-10-25 (669a9c8, TASK-0170), имеет контракт-тест
`backend/tests/test_bootstrap_scaffold.py`. → **вариант 1, точечная
синхронизация**; retire отклонён (удалять то, что поддерживается — не
решение расхождения).

**Расхождение подтверждено:** в `bootstrap_upcp.FILES` 35 ключей;
`P1`/`P17`, Design Gate, batch-правила, `docs/templates/*`,
`docs/ops/merge-batches.md` — **0 вхождений**; `design/README.md` не
существует и в живом репо (пункт плана убран).

**Target.**
1. **Темы, которые должны быть идентичны живому репо** (шаблоны ×4,
   `docs/ops/merge-batches.md`) — добавляются в `FILES` как *копии из
   живого источника*: чтение `Path(__file__).parent / rel` при генерации,
   ошибка, если файла нет. Второго текста не возникает → дрейф исключён по
   построению.
2. **Генерика, которую нельзя копировать дословно** (`AGENTS.md`,
   `docs/04-spec-flow.md`, `docs/10-git-conventions.md`,
   `prompts/01-task-implementation-template.md`): встроенные тексты
   пополняются секциями Design Gate (три уровня, P1–P17 как критерий
   планирования), Batch merges и preflight-проверкой approval в промпте.
   Дословно их не переносим — живой `AGENTS.md` описывает UPCP
   (bounded contexts, проектные контексты), скелет должен оставаться
   общим для любых проектов.
3. **Дрейф-гейт:** `test_bootstrap_scaffold.py` генерирует scaffold во
   временный каталог и проверяет (a) 4 шаблона + `merge-batches.md`
   побайтово равны источникам, (b) `AGENTS.md` содержит секции Design
   Gate и Batch merges, (c) `prompts/01` содержит остановку без
   `APPROVED`, (d) маркеры P1–P17 присутствуют. Существующие 3 порт-теста
   остаются зелёными.

**AC ↔ tests.**

| AC | Проверка |
|----|----------|
| AC1 | решение (вариант 1) зафиксировано выше с rationale |
| AC2 | новый drift-тест (a–d) red до правок, green после + smoke-генерация |
| AC3 | не применяется (retire отклонён) |
| AC4 | `docs/INDEX.md` + `PROJECT_STATUS.md` обновлены |

**Red evidence:** (a) отсутствующие ключи `FILES`; (b) встроенный
`AGENTS.md` без секций; (c) `prompts/01` без проверки approval; (d)
P1–P17 отсутствуют.

**Risks:** копирование `AGENTS.md` с треков увело бы в UPCP-специфику →
адресовано п.2; побайтовое равенство для генерии шаблонов безопасно,
потому что они универсальны.

## Acceptance Criteria

- **AC1.** Выбранный вариант зафиксирован в задаче с rationale.
- **AC2.** Для варианта 1: `bootstrap_upcp.FILES` содержит актуальные
  §4.1/§4.2, P1–P17, batch-процесс, preflight и шаблоны; smoke-тест
  генерации проходит.
- **AC3.** Для варианта 2: deprecation-заметка в README и follow-up на
  удаление; расхождение больше не вводит в заблуждение.
- **AC4.** `docs/INDEX.md` и `PROJECT_STATUS.md` отражают решение.

## Verification

- `python -c "import bootstrap_upcp; print(sorted(k for k in bootstrap_upcp.FILES if 'templates' in k))"`
- smoke: сгенерировать scaffold во временный каталог и проверить наличие
  Design Gate и Batch merges (`grep`).
- `pytest backend/tests/test_bootstrap_scaffold.py`

## Refactor check

Триггер «дублирование правил в двух местах» уже сработал — задача и есть
устранение долга. Если выбран retire — отдельная задача на удаление, не
смешивать с синхронизацией.

## Open questions

- ~~Используется ли `bootstrap_upcp.py` сейчас?~~ — закрыто в Design:
  да (правка 669a9c8 от 2026-10-25, есть контракт-тест) → вариант 1.

## Evidence (2026-11-12)

**AC1 (вариант).** Точечная синхронизация, rationale — в Design;
retire отклонён.

**AC2 — Verification-команда:**

```text
$ python -c "import bootstrap_upcp as b; print([k for k in sorted(b.FILES) if 'templates' in k or 'merge-batches' in k])"
['docs/ops/merge-batches.md', 'docs/templates/BATCH-template.md',
 'docs/templates/DESIGN-template.md', 'docs/templates/SPEC-template.md',
 'docs/templates/TASK-template.md']          # FILES: 40 (было 35)
```

**Smoke-генерация** (`python bootstrap_upcp.py /tmp/scaffold-demo`):

```text
grep -c "Design Gate" AGENTS.md                     -> 1
grep -c "P17"        docs/04-spec-flow.md           -> 3
grep -c "APPROVED"   prompts/01-task-implementation -> 2
cmp live vs generated: SPEC-template.md, BATCH-template.md, merge-batches.md -> identical
```

**Red → green:**

```text
# d7a721f в чистом worktree (проверено лидером)
4 failed, 3 passed
  FAILED test_live_source_copies_generated_byte_for_byte
  FAILED test_generated_agents_md_has_design_gate_and_batch_merges
  FAILED test_generated_prompt01_stops_without_approved_design
  FAILED test_generated_spec_flow_carries_p1_p17_planning_markers

# HEAD
$ pytest backend/tests/test_bootstrap_scaffold.py -q
7 passed
$ ruff check backend && ruff format --check backend
All checks passed! / 295 files already formatted
```

**AC3:** не применяется (retire отклонён).
**AC4:** `PROJECT_STATUS.md` + `CHANGELOG.md` обновлены; `docs/INDEX.md`
уже содержал строки 32–35 (шаблоны) и 114 (`ops/merge-batches.md`) —
добавлена отсылка к scaffold в строке 20.

**As-built:** чтение живых источников (`LIVE_SOURCE_FILES`) происходит при
загрузке модуля генератора — при каждом запуске, что и требует
Verification-команда; отсутствие файла даёт `FileNotFoundError` с путём.

## Design gate

- Level: standard
- Design: `## Design` в этой задаче
- Red evidence: 4 failed на `d7a721f` (см. Evidence)
- Open questions: 0
- Approved: Dmitry 2026-11-12 — "Утверждаю TASK-0205 и TASK-0192."

## DoD

- [x] AC1–AC4 выполнены.
- [x] Расхождение устранено (variant 1 применён).
- [x] Evidence приложен.
