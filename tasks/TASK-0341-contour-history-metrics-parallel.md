# TASK-0341 — контур: история прогонов, метрики, параллельные гипотезы

**Spec:** SPEC-0036 (§2.4 бюджет, §9 практики)
**Design:** `## Design` ниже (standard, один контекст, только `tests/race/**`
+ операционные доки)
**Status:** done (2026-12-04)
**Level:** standard
**Branch:** `feature/SPEC-0036-TASK-0341-contour-ops`
**Base:** `feature/SPEC-0036-TASK-0340-contour-retention` (не `origin/develop`,
см. «Отклонение»)
**Created:** 2026-12-04
**Source:** `race-contour-maturity-gaps` — «осталось по эксплуатации»

## Goal

Сделать контур эксплуатируемым между запусками: (1) прогоны оставляют
durable-историю, по которой видно тренд и флейк; (2) метрики уходят в
pushgateway, когда оператор их включил; (3) гипотезы можно гонять
параллельно, не ломая порядок отчёта и правило бюджета.

## Non-goals

- Новые классы T7–T15 и области `quality`/`structure` — покрытие, не
  эксплуатация.
- Ротация/сжатие самого `history.jsonl` (файл растёт на сотни байт за ночь)
  и чтение истории из UI/API — отдельно, если понадобится.
- Изменение семантики вердиктов, порогов шума, канарейки, уведомлений.
- Метрики где-либо, кроме pushgateway: ни `/metrics` в приложении, ни
  новые дашборды.

## Current state

- `findings.json` живёт в `results/<run-id>/` и удаляется через 30 дней
  (`maintenance:cleanup`, TASK-0340) — значит, между прогонами памяти нет:
  повтор `flake` не отличить от первой находки.
- Метрик нет вообще: длительность и распределение вердиктов видны только
  глазами по артефактам.
- `run()` — строго последовательный цикл; длинная ночь складывается из
  ожиданий, хотя пробы не делят данные.

## Design

1. **История (`tests/race/history.py`).** Append-only JSONL
   `results/history.jsonl`: `run_id`, `profile`, `started_at` (UTC ISO из
   `run_id`), `duration_s`, `outcome`, `skipped`, `probes[{id, class,
   verdict, reproducibility}]`. `append_run` после отчёта, best-effort;
   `read_runs`/`probe_history` пропускают битые строки и не выпускают
   исключений. В `findings.json` — блок `history: {window: 20, probes: {id:
   {runs, last_verdicts}}}` по прошлым 20 прогонам (текущий в блок не
   входит: блок считается до записи). `maintenance:cleanup` исключает файл
   по имени (`! -name history.jsonl`), контрактный тест это держит.
2. **Метрики (`tests/race/metrics.py`).** Текст экспозиции без зависимостей:
   `upcp_race_run_duration_seconds{profile,outcome}`,
   `upcp_race_probe_verdicts_total{verdict,class}` (все вердикты прогона),
   `upcp_race_findings_total{verdict,class}` (только `bug`/`probabilistic
   bug`). Пуш `urllib` в `RACE_PUSHGATEWAY_URL/metrics/job/upcp_race_<profile>`;
   переменной нет — no-op без сетевого вызова; ошибка транспорта — строка
   `event=race_metrics status=failed`, exit-код не меняется. TYPE — `gauge`:
   pushgateway хранит последний пуш, счётчик-с-сбросом врал бы (`rate()`
   бессмысленен); это записано в докстринге и в runbook.
3. **Параллель (`RACE_PARALLEL`).** 1 по умолчанию, максимум 4, мусор → 1.
   `_execute`: пул воркеров + `asyncio.Semaphore`, индекс берётся под замком,
   бюджет проверяется **перед** взятием следующей гипотезы (запущенная
   доживает), findings раскладываются по индексам → порядок как в
   `selected`, `skipped` — нестартовавшие по порядку. При 1 ведёт себя как
   прежний последовательный цикл.

**Отклонение от брифа.** Ветка создана не от `origin/develop`: шаг 4
`maintenance:cleanup` и запись 340 в реестре живут в ещё не слитой ветке
TASK-0340. Изменять шаг, которого нет в базе, и дублировать его — хуже, чем
встать сверху зависимой задачи (AGENTS §4.2: цепочка зависимых задач).
База — `origin/feature/SPEC-0036-TASK-0340-contour-retention`; MR 0341
зависит от мержа 0340.

## Acceptance Criteria

- [x] **AC1** После прогона в `results/history.jsonl` появляется ровно одна
      строка с контрактными полями; битые строки и пустой файл читаются как
      отсутствие данных, без исключений.
- [x] **AC2** `findings.json` несёт блок `history` по каждой пробе
      (`runs`, `last_verdicts`), окно — 20 прогонов.
- [x] **AC3** `maintenance:cleanup` не удаляет `history.jsonl`; контрактный
      тест проверяет исключение.
- [x] **AC4** Экспозиция содержит три метрики с метками; без
      `RACE_PUSHGATEWAY_URL` — no-op без сетевого вызова; ошибка сети/URL не
      роняет прогон.
- [x] **AC5** `RACE_PARALLEL`: одновременно не больше лимита, порядок
      findings детерминирован, после бюджета новые гипотезы не стартуют,
      дефолт 1 и максимум 4.
- [x] **AC6** `tests/race` + `tests/quality_gate` — **228 passed**;
      `ruff check tests/race` — All checks passed; `lane.py check` — OK.

## Design gate

- Level: standard (новые модули контура + два opt-in параметра; публичный
  контракт продукта, схема БД, auth не затронуты)
- Approved: Dmitry 2026-12-04 — «Давай добивать остатки»; выбранный блок —
  «История + метрики + параллель»
- Изменение базы (0340 вместо develop) — записано выше как отклонение, не
  меняет объём и AC.

## Evidence

- **Red:** `pytest tests/race/test_history.py tests/race/test_metrics.py
  tests/race/test_parallel_runner.py` — `ERROR ... ImportError: cannot import
  name 'history'/'metrics'` (модули отсутствовали).
- **Green:** `pytest tests/race tests/quality_gate -q -o pythonpath=.` —
  **228 passed** (196 до задачи + 32 новых: 14 history, 11 metrics,
  7 parallel).
- `ruff check tests/race` — All checks passed; `ruff format --check` вне
  контура CI (pre-commit/гейт форматируют только `backend/`).
- `python scripts/lane.py check` — `lane=race branch=feature/SPEC-0036-TASK-0341-contour-ops
  task=341 ... lane check: OK`.
- Живой стенд не поднимался: изменения проверяются юнит-тестами контура
  (пробы фейковые), живой прогон — в первом гейте/MR-пайплайне.
- Открытый вопрос (не блокирует): `*_total` объявлены `gauge`; если
  понадобятся настоящие счётчики, источник — `history.jsonl`
  (`probe_history`), а не последний пуш.

## Follow-up

- **Refactor (AGENTS §3.2, runner.py > 300 строк):** `tests/race/runner.py`
  вырос до 628 строк (было 523). Вынести исполнение (`run_hypothesis`,
  `_judge`, `_execute`) в `tests/race/executor.py`. Триггер — следующая
  правка runner.py объёмом больше ~30 строк; не сделано здесь, чтобы не
  смешивать рефакторинг с фичей.

## Develop evidence (2026-12-04)

- Слито в develop батчем — MR **!201**, merge commit `241716f9`; членский MR
  !196 закрыт (его коммиты в батч-ветке).
- develop-пайплайн **816**: `backend:test` и `quality:gate` зелёные; гейт
  гоняет smoke-профиль с историей, метрики — no-op без `RACE_PUSHGATEWAY_URL`.
- `RACE_PARALLEL` по умолчанию 1: гейт и ночь остались последовательными,
  поведение не изменилось.
