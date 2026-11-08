# TASK-0189 — Quality gate: чистый старт тестового стека

**Spec:** mini-spec (AC ниже). Инцидент CI 2026-11-08: пайплайны 575/577.
**Status:** IN PROGRESS
**Branch:** `fix/TASK-0189-quality-gate-clean-start`
**Created:** 2026-11-08

## Проблема

Отменённый gate-job не выполняет `after_script`, поэтому контейнеры
`upcp-test-ci-*` остаются запущенными. Следующий gate делает
`docker compose up -d`, видит их как `Running`, переиспользует и падает за
~2 минуты на `container upcp-test-ci-redis-1 is unhealthy` — до запуска
каких-либо suite'ов (наблюдалось в 575 после отмены и в 577).

## Решение

Перед сборкой/запуском gate выполняет
`docker compose --env-file .env.ci down -v --remove-orphans || true`.
Это гарантирует эфемерный стек из текущего коммита и не зависит от того,
как завершился предыдущий job.

## Acceptance Criteria

- [ ] **AC1** в `quality:gate` teardown идёт до `up -d`.
- [ ] **AC2** контракт-тест `test_quality_gate_ci.py` падает до фикса и
      проходит после.
- [ ] **AC3** следующий develop-пайплайн проходит gate и deploy:dev.

## Test design

| # | Тест | Тип |
|---|------|-----|
| C1 | `down -v --remove-orphans` присутствует и стоит раньше `up -d` | позитив |

## Evidence

- `backend/tests/test_quality_gate_ci.py` — 1 passed (red до правки CI).
- (заполняется после зелёного gate)
