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
| `--notify` | отправить находку или `env` в Telegram сразу (ручной прогон; без лога) |
| `--notify-run <dir>` | разослать уведомление по готовому прогону (CI: после сбора логов) |

Коды выхода: **0** — нарушений нет, **1** — подтверждённая находка
(`bug` / `probabilistic bug`), **2** — прогон не состоялся (`env`:
health/логин/сеть). Гейт берёт в `GATE` только `1`.

Гипотезы — `tests/race/hypotheses/*.yaml`; сценарии —
`tests/race/scenarios/*.py`; контракт наблюдений — `tests/race/contract.py`.

## 4. Чтение отчёта

```text
delivery-t4-project-slug: probabilistic bug (2/10) — O4: 2 server error(s) instead of a conflict ([500])
```

- Вердикты: `clean`, `flake`, `env`, `probabilistic bug`, `bug` — что делать
  с каждым, см. skill `flake-triage`.
- `reproducibility` `2/10` — два реальных нарушения на десять попыток.
- `tests/race/results/<run_id>/findings.json` — машинный отчёт:
  `fingerprint`, `class`, `area`, `endpoint`, `oracle`, `verdict`, `detail`,
  `repro_path`, `suspected_layer`, `provocation`, `expected`, `probe`,
  `context` (ветка/коммит/пайплайн/джоб).
- `repro.sh` — повтор одной гипотезы без всего контура.

### Порог шума (TASK-0296)

Пять повторов слишком мало, чтобы отличать редкий дефект от сбоя стенда,
поэтому решение принимает выборка, а не первый сбой:

| Наблюдения | Вердикт |
|---|---|
| все содержательные провалились (≥2) | `bug` — доказательство не нужно |
| нарушений ≥2 **и** их доля ≥20 % | `probabilistic bug` |
| одно нарушение (или <20 %) | `flake` — информация, не тревога |
| ни одного содержательного ответа | `env` |
| всё чисто | `clean` |

При первом нарушении прогон **добивает** выборку блоками по 5 повторов до
10 (максимум 2 блока) — в том же прогоне, только для этой гипотезы. Чистая
и детерминированно сломанная проба свои повторы не растягивают.

Только `bug` и `probabilistic bug` дают exit 1, issue и Telegram; `flake`
остаётся в `findings.json` и в логе прогона. `env`-повтор не должен прятать
подтверждённое нарушение: env-ошибки не считаются нарушением, но и не
маскируют его (два реальных провала из трёх попыток остаются `bug`).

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
| `quality:gate` (develop) | `--profile smoke --report`, затем `--notify-run <dir>` | гейтит только exit 1; exit 2 → `WARN: race contour could not run` |
| `race:hunt` (джоб) | `--profile nightly --report`, затем `--notify-run <dir>` | свой стек, отчёт, мерж не блокирует |
| вручную (localhost) | любой профиль, `--notify` по желанию | для разбора и промоушена |

Юнит-тесты самого контура (`tests/race/test_*.py`: оракулы, контракт
сценариев, T6-проба, `notify`) гоняются в первом шаге `quality:gate` вместе
с `tests/quality_gate` — иначе красный оракул заметила бы только живая охота.

### 7.1 Уведомления (Telegram)

Контур говорит только о новостях — решение детерминированное, в коде
(`tests/race/notify.py`), не в модели:

| Причина | Что происходит |
|---|---|
| подтверждённая находка (`bug` / `probabilistic bug`) | создаётся (или дополняется) GitLab issue + короткое сообщение в Telegram с его номером |
| `env` — стенд не поднялся / логин не прошёл | только Telegram: issue не нужен, это не дефект продукта |
| `clean`, `flake` | ничего |

**GitLab issue — рабочая карточка.** Всё, что нужно для фикса, лежит в нём:
контракт «ожидали / получили», команда воспроизведения, таблица evidence
(класс, endpoint, оракул, доля, severity, прогон, ветка/коммит/пайплайн),
хвост лога app (с `request_id`), подозреваемый слой, чеклист фикса; вложения —
`repro.sh`, `findings.json` и лог. Поэтому владелец может отдать агенту
**номер issue** и не пересказывать контекст: `разбери !185` достаточно.

- **Один открытый issue на fingerprint.** Поиск по метке `race-finding` и
  маркеру `<!-- race-fingerprint:… -->`; повторный прогон добавляет note
  («снова воспроизвелось на такой-то сборке»), второй issue не создаётся.
- Метки: `race-finding`, `race`; assignee — `RACE_ISSUE_ASSIGNEE` (по
  умолчанию 4).
- В тексте — упоминание `RACE_ISSUE_MENTION` (по умолчанию
  `@dmitry.kovalchuk`).

**Telegram — короткое человеческое сообщение.** HTML (`parse_mode=HTML`):
что случилось простыми словами, почему это плохо, сколько повторов, где
endpoint, номер issue ссылкой, сборка. Рассчитано на чтение без контекста.

| Переменная | Значение |
|---|---|
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | env, иначе `~/.config/upcp/perf-review.env` (0600) |
| `GITLAB_TOKEN` | PAT со scope `api`; без него issue не создаётся, Telegram уходит |
| `GITLAB_URL` / `GITLAB_PROJECT_ID` | по умолчанию `CI_SERVER_URL` / `CI_PROJECT_ID`, иначе `http://gitlab.local:8929` / `10` |
| `RACE_APP_LOG` | путь к логу app для хвоста в issue |
| `RACE_ISSUE_ASSIGNEE` / `RACE_ISSUE_MENTION` | 4 / `@dmitry.kovalchuk` |

Доставка best-effort: сбой транспорта или API не меняет вердикт, отчёт и код
выхода (`event=race_notify … status=failed`); без креденшелов — `skipped`.

**Почему в CI уведомление — отдельный шаг.** `--notify-run <run_dir>`
запускается **после** сбора app-логов (TASK-0303), иначе issue пришёл бы без
трейсбека — то есть без главного. Инлайновый `--notify` остаётся для ручных
прогонов; в CI он не используется.

В CI переменные добавляются в masked variables проекта; до этого шаг печатает
`skipped`. В репозитории токенов нет.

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
