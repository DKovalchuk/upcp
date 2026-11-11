# TASK-0192 — Синхронизировать bootstrap-генератор с Design Gate и Batch merges

**Spec:** `specs/SPEC-0030-design-gate.md` (AC9)
**Design:** `design/DESIGN-0030-design-gate.md` §5
**Status:** backlog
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

- Используется ли `bootstrap_upcp.py` сейчас? Проверить при старте задачи.

## Design gate

- Level: standard
- Design: будет заполнен при старте (после выбора варианта)
- Approved: — (ожидается)

## DoD

- [ ] AC1–AC4 выполнены.
- [ ] Расхождение устранено или официально закрыто deprecation-путём.
- [ ] Evidence приложен.
