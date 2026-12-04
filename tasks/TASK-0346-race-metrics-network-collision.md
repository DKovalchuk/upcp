# TASK-0346 — сеть dev-контура сломала логин пробы: пушим метрики снаружи

**Spec:** SPEC-0036 (§9), SPEC-0039 (доверие к вердиктам)
**Design:** `## Micro-design` ниже
**Status:** in_progress (approved 2026-12-04)
**Level:** micro
**Branch:** `fix/TASK-0346-race-metrics-network-collision`
**Created:** 2026-12-04
**Source:** live-прогон `race:hunt` (job 7479) — `RC_RACE=2`, лог: 401 Unauthorized на `/auth/login`

## Micro-design

**Что:** убрать `docker network connect upcp-dev_default` из джоба и переменную
`RACE_PUSHGATEWAY_URL` из его окружения; пушить метрики одноразовым контейнером
на dev-сети из готового `findings.json` (`python /race/metrics.py
--from-report … --url http://pushgateway:9091`).

**Почему:** TASK-0344 подключал **джоб-контейнер** к dev-сети, чтобы имя
`pushgateway` резолвилось. В dev-контуре тоже есть хост `app` (dev-приложение
на своей БД), и после подключения `http://app:8080` для проб начал указывать на
него: health-проверка через `docker compose exec app` проходила (это стенд), а
`/auth/login` отвечал `401`, потому что в чужой БД нет `admin@example.com`.
Прогон честно записал `RC_RACE=2`, карта покрытия и история при этом
отработали.

**Где:** `.gitlab-ci.yml` (`race:hunt`), `tests/race/metrics.py` (+CLI
`--from-report`), `tests/race/test_contour_contract.py` (страж: джоб не входит в
dev-сеть, pusher — на ней), `docs/ops/race-hunting.md` §11.

**Как проверить:** охота на develop после мержа — 14/14 проб и
`event=race_metrics status=pushed` в trace, `upcp_race_*` в pushgateway.

## Acceptance Criteria

- [x] **AC1** Джоб больше не подключается к `upcp-dev_default`; контрактный тест
      падает, если кто-то вернёт `docker network connect`.
- [x] **AC2** `metrics.py --from-report` пушит из отчёта; без URL — no-op.
- [ ] **AC3** Живой прогон: `RC_RACE=0`, `event=race_metrics status=pushed`,
      серии `upcp_race_*` видны в dev-Prometheus.

## Design gate

- Level: micro (правка CI-шага и CLI модуля метрик; продукт не меняется)
- Approved: Dmitry 2026-12-04 — «Сливай !206» + продолжение захода по остаткам
  контура (инцидент найден на живом прогоне, чинится тем же заходом)

## Evidence

- `pytest tests/race -q -o pythonpath:` — **160 passed**;
- причина инцидента: `env: authentication failed (401 Unauthorized)` при
  здоровом стенде; health шёл через `exec app`, логин — через `http://app:8080`.
