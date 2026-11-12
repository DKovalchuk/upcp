# TASK-0208 — Остатки M15: REST context-pack и graceful drain

**Spec:** SPEC-0017 (M15), пункты 7.7 и 9.4
**Design:** `## Design` при старте (standard)
**Status:** backlog
**Level:** standard
**Source:** сверочный аудит TASK-0207 (2026-11-12); TASK-0098 закрыт как
umbrella, эти два пункта в него не входили фактически
**Created:** 2026-11-12

## Goal

Закрыть два реальных остатка M15, которые нельзя молча считать
выполненными:

1. **7.7 Context pack.** В SPEC-0017 заявлен REST
   `GET /tasks/{id}/context-pack`; фактически есть только MCP-ресурс
   `context_pack://project` (`backend/app/mcp/resources.py:11`,
   `app/mcp/context_pack.py`). Нужно решение: реализовать REST-дубль или
   зафиксировать MCP-only и поправить спеку/roadmap.
2. **9.4 Graceful shutdown.** `backend/app/main.py:50-52` делает
   `task.cancel()` без `await` — фоновые циклы (stale reaper, db pool
   metrics, task status metrics) могут не успеть корректно завершиться.
   Нужен drain с таймаутом и наблюдаемым логом.

## Open questions

- Q1: нужен ли REST-дубль MCP-ресурса? Если агенты ходят только через
  MCP, достаточно задокументировать это и снять пункт 7.7 (решение
  владельца).
- Q2: бюджет таймаута drain (предложение: 5 c, затем force-cancel с
  warning-логом).

## Acceptance Criteria

- [ ] AC1: решение по Q1 записано в SPEC-0017/roadmap (реализовать или
  снять пункт с rationale).
- [ ] AC2: при shutdown задачи отменяются и ожидаются с таймаутом;
  просрочка логируется structured-логом.
- [ ] AC3: тест: shutdown дожидается завершения coroutine / логирует
  timeout (red→green).
- [ ] AC4: docs/observability обновлены (что видно в логах при stop).

## DoD

- [ ] Design `## Design` + approval (standard).
- [ ] AC1–AC4 с evidence.
- [ ] PROJECT_STATUS обновлён.
