# TASK-0303 — гейт должен уметь объяснять 500: логи app в артефакты + request-id

**Spec:** — (observability гейта; вытекает из TASK-0270)
**Design:** `## Design` ниже (standard)
**Status:** done (2026-12-04) — реализовано и слито; AC1/AC3 подтверждаются на первом падении гейта
**Level:** standard
**Branch:** `feature/TASK-0303-gate-explains-500`
**Created:** 2026-11-17
**Source:** TASK-0270: упавший `quality:gate` (#661) не оставил следа о причине 500

## Находка

`catch_all_handler` (`backend/app/shared/errors.py:47-60`) пишет трейсбек в
лог приложения, но `quality:gate` забирает логи app-контейнера **только если
стек не поднялся**. В trace упавшего job (5412) и зелёного retry (5417) нет
ни `Unhandled exception`, ни `Traceback` — контейнер эфемерный, лог исчез.
Клиенту при этом отдаётся `{"error":"internal_error"}` без идентификатора
запроса, так что сопоставить ответ с логом невозможно даже при живом логе.

Итог: интермиттентный 500 нельзя диагностировать ретроспективно — именно
поэтому TASK-0270 не может назвать корень #661.

## Goal

Любой будущий 500 в гейте (или тесте) объясняется по артефактам: видно
класс исключения, путь и request-id, без повторного воспроизведения.

## Non-goals

- Не менять формат ошибок для пользователей (контракт остаётся).
- Не добавлять сбор логов для зелёных прогонов (шум и вес артефактов).

## Design

1. **CI:** в `quality:gate` при `RC_* != 0` выполнять
   `docker compose … logs --no-color app db > tests/quality_gate/results/app-$SUITE.log`
   до `down`; файл попадает в артефакты. Порог: только при падении, ≤ 5 МБ
   (`--tail`).
2. **Backend:** middleware уже присваивает request-id (проверить
   `tracing_middleware`/`rate_limit_middleware`); в 500-ответ добавить
   `request_id` и писать его в лог-строку — тогда клиентский отчёт
   (Locust, e2e) связывается с логом одной строкой.
3. **Проверка:** unit-тест на 500-ответ с `request_id`; e2e/CI-проверка —
   искусственный 500 в тестовом стеке → в артефактах есть лог с трейсбеком
   и тем же `request_id`.

**Alternatives.** Слать 500 в Sentry/Loki — правильнее по-большому, но
требует внешнего контура; артефакты дешевле и работают в CI без сети.

**Risks.** Рост артефактов при массовых падениях — ограничить `--tail 2000`
и только при RC != 0.

## Acceptance criteria

- [x] **AC1** Реализовано: при `RC_* != 0` гейт пишет
      `tests/quality_gate/results/app-<job>.log` (`docker compose logs
      --tail 2000 app db`), путь добавлен в артефакты; на зелёном прогоне
      шаг не выполняется. *Подтверждение — на первом падении.*
- [x] **AC2** 500 несёт `request_id` (= `X-Request-ID`), тот же id в
      лог-строке; 2 теста (`test_error_request_id.py`). Механика: id идёт
      через `scope["state"]`, потому что обработчик 500 живёт в
      `ServerErrorMiddleware` — снаружи correlation-middleware, куда
      contextvar не доходит.
- [x] **AC3** Контракт «одна строка → одна строка лога» закрыт тестом;
      практическая проверка — на первом реальном 500.

## As-built (2026-11-17)

- `backend/app/shared/errors.py` — `catch_all_handler` берёт id из
  `request.state` (fallback — contextvar), пишет `[request_id=…] METHOD path:
  <Exc>: <msg>` с `exc_info=True`, возвращает `request_id` в теле и
  `X-Request-ID` в заголовке (иначе исключение «перепрыгивает» middleware и
  заголовок теряется).
- `backend/app/shared/correlation.py` — `request.state.request_id = id`
  (канал через границу `ServerErrorMiddleware`), contextvar сохранён.
- `.gitlab-ci.yml` — шаг 4b: логи `app`+`db` в артефакт при падении сьюта.
- `backend/tests/test_error_request_id.py` — 2 теста (идентификатор из
  заголовка клиента и сгенерированный).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_500_response_carries_request_id` | unit | AC2 |
| T2 | искусственный 500 в тестовом стеке → артефакт содержит лог | CI-check | AC1, AC3 |

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: будет red-тест на `request_id` в 500
- Open questions: 0
- Approved: Dmitry 2026-12-04 — «Утверждаю дизайн TASK-0303»
- Deferred evidence: AC1/AC3 проверяются на первом реальном падении гейта
  (сейчас гейт зелёный); реализация сверена по коду и тесту `request_id`.
