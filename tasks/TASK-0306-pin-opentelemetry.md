# TASK-0306 — запинить opentelemetry: диапазон снова покраснил пайплайн

**Spec:** — (продолжение TASK-0308, тот же класс)
**Design:** `## Micro-design` ниже
**Status:** ready (ждёт команды на мерж — develop красный)
**Level:** micro
**Branch:** `fix/TASK-0306-pin-opentelemetry`
**Created:** 2026-12-04
**Source:** develop-пайплайн 814, job `backend:typecheck` (7297)

## Micro-design

**Что:** `backend/requirements.txt` — `opentelemetry-api`, `-sdk`,
`-exporter-otlp-proto-grpc` переведены с `>=1.0.0` на `==1.45.2`.

**Почему:** пайплайн 804 (develop `640e4bd8`, 15:00) был зелёным, пайплайн 814
(`241716f9`, 18:28) упал на `backend/app/shared/logging.py:90`:
`Module "opentelemetry.sdk._logs" has no attribute "LoggingHandler"`. В 18:00
на PyPI вышел **opentelemetry-sdk 1.46.0**: `opentelemetry.sdk._logs` стал
deprecated-алиасом `opentelemetry.sdk.logs` и `LoggingHandler` из него убран
(в колесе 1.46.0 этого класса нет вообще). Диапазон `>=1.0.0` позволил CI
подтянуть новую версию между двумя прогонами — ровно механика TASK-0308.

**Где:** один файл. 1.45.2 — версия локального venv, на которой `mypy
backend/app` чист и `backend/tests` зелёный.

**Как проверить:** `mypy backend/app` (123 файла, 0 ошибок) локально;
`backend:typecheck` в пайплайне MR и затем develop-гейт.

**Follow-up (не в этой задаче):** миграция на `opentelemetry.sdk.logs` +
отдельный пакет с `LoggingHandler` (или свой `logging.Handler`-мост) до
перехода на 1.46+; пин держит нас на 1.45.2.

## Evidence

- Локально: `mypy backend/app` → `Success: no issues found in 123 source files`;
  `opentelemetry-sdk==1.45.2`.
- Колесо 1.46.0 скачано и проверено: `grep -rn LoggingHandler` пуст,
  `sdk/_logs/__init__.py` — deprecated-алиас.
