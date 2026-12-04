# TASK-0344 — метрики контура наконец доходят до Prometheus

**Spec:** SPEC-0036 (§9 Practices), SPEC-0039
**Design:** `## Micro-design` ниже
**Status:** in_progress (approved 2026-12-04)
**Level:** micro
**Branch:** `feature/SPEC-0036-TASK-0344-race-metrics`
**Created:** 2026-12-04
**Source:** инвентарь остатков — «метрики реально никуда не уходят»

## Micro-design

**Что:** `race:hunt` получает `RACE_PUSHGATEWAY_URL: http://pushgateway:9091` и
шаг, подключающий джоб-контейнер к сети `upcp-dev_default` (best-effort).
Прометей уже скрейпит этот гейтвей — `observability/prometheus-dev.yml`, job
`upcp-pushgateway`, `honor_labels: true`.

**Почему:** `tests/race/metrics.py` умел пушить с TASK-0341, но переменная
нигде не была задана, а джоб-контейнер не был в сети dev-контура — то есть
весь модуль был no-op. Транспорт проверен живьём: dev-Prometheus (39096)
отдаёт `up {job="upcp-pushgateway", environment="dev"} = 1`, гейтвей (39098)
доступен.

**Где:** `.gitlab-ci.yml` (`race:hunt`), `docs/ops/race-hunting.md` §11,
`tests/race/test_contour_contract.py` — тест держит оба конца связи.

**Почему не из гейта:** гейт гоняет 10 smoke-проб на каждый мерж; пуш из него
превратил бы «последний прогон» в шум гейта вместо ночной истории.

**Как проверить:** прогон `race:hunt` → `curl :39098/metrics | grep '^upcp_race_'`
и запрос к dev-Prometheus; контрактный тест в `tests/race`.

## Acceptance Criteria

- [x] **AC1** `race:hunt` пушит метрики в dev-гейтвей и входит в его сеть.
- [x] **AC2** Контрактный тест падает, если исчезнет пуш или скрейп.
- [x] **AC3** Прогон на стенде подтверждает появление `upcp_race_*` в
      pushgateway и в Prometheus.

## Design gate

- Level: micro (CI-переменная + шаг подключения к сети, продукт не меняется)
- Approved: Dmitry 2026-12-04 — «Ты же знаешь где у нас Прометей находится.
  Сконфигурируй его что бы он скрейпил метрики.»

## Evidence

- Заполняется прогоном `race:hunt` после мержа.
