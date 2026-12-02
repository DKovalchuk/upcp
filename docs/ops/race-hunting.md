# Контур охоты за гонками — runbook

**Статус:** действует с 2026-11-24 (TASK-0224, SPEC-0036 / DESIGN-0036).
Таксономия (классы T1–T6, оракулы O1–O13, профили) — в спеке и дизайне;
здесь только как пользоваться.

## 1. Что это и чего это не делает

Контур гоняет параллельные провокации против **живого стенда** по
HTTP-контракту и выносит вердикт оракулами в коде (не моделью). Он ищет то,
чего не видят обычные тесты: гонки, потерянные обновления, частичную
видимость, дубли уникальных ключей, дедлоки.

Не делает: не заменяет `quality:gate` (профили perf/chaos/security), не
читает исходники продукта, не судит о коде — только о наблюдаемом
поведении.

## 2. Быстрый старт (5 шагов)

```bash
# 1. стенд: отдельные порты и данные, ничего общего с dev
cd <worktree> && cp .env.example .env.race   # UPCP_PORT_BACKEND=38084, UPCP_PORT_POSTGRES=35437,
                                             # UPCP_PORT_REDIS=36386, UPCP_PORT_FRONTEND=3220,
                                             # UPCP_DATA_POSTGRES=/tmp/upcp-race-postgres, ...
# 2. поднять (переменные экспортировать: shell env сильнее --env-file)
UPCP_PORT_BACKEND=38084 UPCP_PORT_POSTGRES=35437 UPCP_PORT_REDIS=36386 \
UPCP_PORT_FRONTEND=3220 UPCP_DATA_POSTGRES=/tmp/upcp-race-postgres \
UPCP_DATA_REDIS=/tmp/upcp-race-redis \
docker compose -f docker-compose.test.yml --env-file .env.race -p upcp-race up -d --build db redis app
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:38084/health   # ждать 200
# 3. сев (аккаунт для проб)
docker compose -f docker-compose.test.yml --env-file .env.race -p upcp-race --profile tools run --rm seeder
# 4. прогон
RACE_BASE_URL=http://localhost:38084 RACE_EMAIL=admin@example.com \
RACE_PASSWORD='TestAdmin123!' python tests/race/runner.py --profile smoke --report
# 5. снести стенд (обязательно, ресурсы ноутбука не резиновые)
docker compose -f docker-compose.test.yml --env-file .env.race -p upcp-race down --remove-orphans
docker run --rm -v /tmp:/t alpine:3.20 rm -rf /t/upcp-race-postgres /t/upcp-race-redis
rm -f .env.race
```

Стенд отказывается работать не на localhost: `_ensure_local` пропускает
только `localhost`, `127.0.0.1`, `app`, `nginx` (в CI — `app`).

## 3. CLI

```text
python tests/race/runner.py --profile smoke|nightly [--area delivery] [--only <hypothesis-id>] [--report]
```

| Флаг | Смысл |
|---|---|
| `--profile smoke` | T1/T4/T5 — быстрое подмножество; его гоняет `quality:gate` |
| `--profile nightly` | весь набор классов (T1–T6) |
| `--area` | только одна область (`delivery`, …) |
| `--only` | одна гипотеза по id — для разбора и повторного прогона |
| `--report` | писать `tests/race/results/<run_id>/` (`findings.json`, `repro.sh`) |
| `--notify` | отправить находку или `env` в Telegram (best-effort, §7.1) |

Коды выхода: **0** — нарушений нет, **1** — подтверждённая находка
(`bug` / `probabilistic bug`), **2** — прогон не состоялся (`env`:
health/логин/сеть). Гейт берёт в `GATE` только `1`.

Гипотезы — `tests/race/hypotheses/*.yaml`; сценарии —
`tests/race/scenarios/*.py`; контракт наблюдений — `tests/race/contract.py`.

## 4. Чтение отчёта

```text
delivery-t4-project-slug: probabilistic bug (3/5) — O4: 2 server error(s) instead of a conflict ([500])
```

- Вердикты: `clean`, `flake`, `env`, `probabilistic bug`, `bug` — что делать
  с каждым, см. skill `flake-triage`.
- `reproducibility` `3/5` — три нарушения в пяти повторах.
- `tests/race/results/<run_id>/findings.json` — машинный отчёт:
  `fingerprint`, `class`, `endpoint`, `oracle`, `verdict`, `detail`,
  `repro_path`, `suspected_layer`.
- `repro.sh` — повтор одной гипотезы без всего контура.

Правило: `env`-повтор не должен прятать подтверждённое нарушение —
классификатор ставит нарушения выше env.

## 5. Находка → задача

1. Прогнать `repro.sh` вне контура (curl-цикл) — находка должна жить без
   харнесса.
2. Если это 500 — взять `request_id` из тела и найти строку
   `Unhandled exception [request_id=…]` в логе app (гейт сохраняет логи при
   падении, TASK-0303).
3. Завести задачу `backlog` с: id гипотезы, вердикт и доля, путь к
   `findings.json`, путь к `repro.sh`, «подозреваемый слой» словами.
4. Утверждение и приоритет — у владельца; контур задач не двигает.

## 6. Промоушен (DESIGN-0036 D7)

- Сценарий попадает в постоянный набор **только при подтверждённой
  находке** (`bug` / `probabilistic bug`), а не «на всякий случай».
- Новая гипотеза: запись в `tests/race/hypotheses/<area>.yaml` + сценарий;
  класс определяет, попадёт ли она в smoke (T1/T4/T5) или только в nightly.
- Проба обязана быть красной на сломанном поведении и зелёной на целом:
  проверять подменой обработчика в контейнере (`docker cp` + restart),
  без пересборки образа.
- Промоушен в smoke-класс — отдельное решение: он гоняется на каждом
  мерже в develop.

## 7. Где и когда запускается

| Место | Что | Политика |
|---|---|---|
| `quality:gate` (develop) | `--profile smoke --report --notify` | гейтит только exit 1; exit 2 → `WARN: race contour could not run` |
| `race:hunt` (джоб) | `--profile nightly --report --notify` | свой стек, отчёт, мерж не блокирует |
| вручную (localhost) | любой профиль | для разбора и промоушена |

Юнит-тесты самого контура (`tests/race/test_*.py`: оракулы, контракт
сценариев, T6-проба, `notify`) гоняются в первом шаге `quality:gate` вместе
с `tests/quality_gate` — иначе красный оракул заметила бы только живая охота.

### 7.1 Уведомления (Telegram)

Контур говорит только о новостях — решение детерминированное, в коде
(`tests/race/notify.py`), не в модели:

| Причина | Уходит ли сообщение |
|---|---|
| подтверждённая находка (`bug` / `probabilistic bug`) | да, со списком: класс, endpoint, оракул, доля, `repro.sh` |
| `env` — стенд не поднялся / логин не прошёл | да: молчащий контур хуже сломанного |
| `clean`, `flake` | нет |

Каналы: `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (env), иначе файл
`~/.config/upcp/perf-review.env` (0600) — тот же бот, что у perf-отчётов;
второго секрета не заводим. Доставка best-effort: сбой транспорта не меняет
вердикт, отчёт и код выхода (в лог — `event=race_notify … status=failed`).
Без креденшелов (локальный прогон) — `status=skipped`.

В CI переменные нужно добавить в masked variables проекта; до этого шаг
`--notify` просто печатает `skipped`. Дедупликации между прогонами нет:
ночная находка повторяется каждую ночь, пока не починена — это напоминание,
а не спам (гейт-прогон бывает только на мержах).

### Джоб `race:hunt`

Два пути: ночью — сам по расписанию (`schedule`), руками — кнопкой ▶ на
ручном джобе в develop-пайплайне.

```bash
# сыграть ручной джоб в конкретном develop-пайплайне
glab ci run <pipeline-id>            # либо ▶ в UI, либо Play в пайплайне
```

Почему не «Run pipeline» и не `POST /pipeline`: на free CE пайплайн с
источником `web`/`api` на `develop` матчит **все** правила
`CI_COMMIT_BRANCH == "develop"`, то есть вместо одной охоты запускает
полный тяжёлый пайплайн (проверено: пайплайн 745 — 19 джобов, `race:hunt`
среди них нет). Поэтому D8 реализован своим фолбэком: ручной джоб, который
ничего не стоит, пока его не нажали. В MR-пайплайнах джоба нет вообще.

Стек — свой: compose-проект `upcp-race-ci`, env-файл `.env.race-ci`, полоса
портов **3075 / 38085 / 35437 / 36387** (не пересекается с dev, stage, test и
гейтом), данные в `./data/race-ci-*` внутри workspace, снос `down -v` в
`after_script`. С гейтом джоб делит `resource_group: quality-gate` — два
тяжёлых эфемерных стека одновременно на одном хосте не поднимаются.

Вердикт не маскируется: джоб печатает `RC_RACE=0|1|2` и **выходит с этим
кодом**, так что подтверждённая находка оставляет красный джоб и артефакт
`tests/race/results/` (плюс `app-hunt.log`). `allow_failure: true` — чтобы
ночной прогон не блокировал ничего: для мержей авторитет — гейт (TASK-0223).

Порядок в гейте: прогон идёт после perf, лог пишется в
`/tmp/race_run.log` (хвост 30 строк в job-логе), результаты — в артефакт
`tests/race/results/`. Упавший прогон дополнительно тянет логи app+db
в артефакт (TASK-0303).

## 8. Выключение

1. Мягко: убрать `RC_RACE` из подсчёта `GATE` — контур остаётся
   report-only (прогон есть, мерж не блокируется).
2. Полностью: удалить шаг прогона из `quality:gate` и (при наличии) ночной
   job; файлы `tests/race/**` остаются как регрессионный инструмент для
   ручных прогонов.
3. Зафиксировать причину в журнале дорожки.

## 9. Журнал

`docs/ops/journal/race.md` — append-only. Запись на прогон, который что-то
изменил: дата, профиль, находки (id + вердикт), что заведено, что
промоушено, стенд погашен. Рутинные зелёные прогоны не журналируются —
их видно в артефактах пайплайна.

## 10. Стоимость и ограничения

- Smoke — секунды; nightly — минуты, но каждый повтор бьёт по стенду.
- `workers` по умолчанию 8; больше — только если стек выдержал (иначе
  получите `env` и ложные выводы).
- Стенд живёт только на время сессии: подняли → прогнали → снесли, в том же
  заходе. Root-owned данные в `/tmp` удаляются через контейнер.
- Один логин на прогон: `/auth/login` лимитирован 5/мин, сценарии берут
  токен из `ctx.auth_headers()`.
