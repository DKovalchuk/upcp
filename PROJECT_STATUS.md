# PROJECT_STATUS

Updated: 2026-12-04
Version: 0.22.0 (see `VERSIONING.md` for scheme)
Milestone: M19 ✅ DONE; M20 ✅ DONE (0.22.0 bumped 2026-10-17)

**Контур гонок закрыт по эксплуатации и покрытию: 14 проб, гейт 10 проб,
найдена и починена потеря перехода (2026-12-04, TASK-0340…0343)**. Заход
«добить остатки» дал четыре задачи и один реальный дефект.

- **TASK-0340** (!195): `maintenance:cleanup` шаг 4 удаляет
  `tests/race/results/*` старше 30 дней (обещание SPEC-0036 §9); в runbook §6
  записан критерий промоушена. Уточнено после мержа: в smoke ведут **два**
  пути — по классу (T1/T4/T5 выбираются автоматически) и по решению
  (находка + 10 `clean` ночей + минуты + решение владельца).
- **TASK-0341** (!196 → батч): история прогонов `results/history.jsonl`,
  opt-in метрики (`RACE_PUSHGATEWAY_URL`), `RACE_PARALLEL` (по умолчанию 1).
- **TASK-0342** (!199 → батч): **находка** — проба
  `quality-t8-complete-vs-cancel` дала `bug (5/5)`: `POST /tasks/{id}/complete`
  и конкурентный `PATCH` оба отвечали 2xx, и один признанный переход молча
  исчезал (`complete` писал статус без графа и без CAS). **Фикс:** `complete`
  идёт `validate_transition` (422) + `apply_status` (409), исключение
  реэкспортировано из `app.delivery.service`; новый оракул **O7**. Калибровка:
  honest `bug` → после фикса `clean (0/5)` → мутант снова `bug (6/10)`.
- **TASK-0343** (!200 → батч): область `structure` — `structure-t4-module-slug`
  (O4), honest `clean`, мутант без `conflict_on_unique` — `bug` с `[500]`.

**Слияние:** !195 слит `0bf178e8`; батч **!201** слит `241716f9`; пин
opentelemetry (!202, TASK-0306) — `c18f19b9`, без него развивался дрейф
зависимостей (`1.46.0` убрал `LoggingHandler`).

**Мёрж-проверки:** develop-пайплайн **816** — `success`, `quality:gate`
(7335) `exit 0`, `RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0 race=0`,
**10** smoke-проб `clean (0/5)` (новая T4-проба вошла по классу
автоматически), `backend:test` зелёный. Ручной **`race:hunt`** (7337) —
**14/14 проб `clean (0/5)`**, `RC_RACE=0`, первая строка
`results/history.jsonl` (13.6 с, 14 проб).

Открыто по контуру: классы T7 (дедлок — нужен latency-инвариант) и T9–T15;
включение перф-профиля `concurrency` в гейт (оракул готов, MR !198 ждёт).

**Дорожки и перф закрыты следом (2026-12-04, TASK-0304 + TASK-0232, MR !204 →
`8a2a73ba`)**: `lane.py` теперь владеет `backend/**` и `docs/contracts/**`
(дорожка platform) и падает **ERROR**, если правка бэкенда не заявлена ни одной
дорожкой (`must_own`); профиль `concurrency` получил оракул (один победитель,
ноль 5xx, согласованное пост-состояние) и остаётся вне гейта до решения
владельца. В том же батче — пип-настройки CI (`PIP_TIMEOUT=60`,
`PIP_RETRIES=10`, `PIP_DISABLE_PIP_VERSION_CHECK=1`): четыре джоба за вечер
умирали на `ReadTimeoutError` к `files.pythonhosted.org` и требовали ручного
ретрая. Проверки: пайплайн **821** — `success`, включая `lane:check` и
`quality:gate` (`race=0`, 10 smoke-проб `clean`); ручная охота **7397** —
**14/14 `clean (0/5)`**, `RC_RACE=0`; `backend/tests` — 1780 passed.

**Контур помнит прогоны, умеет метрики и параллель (2026-12-04, TASK-0341)**:
`tests/race/results/history.jsonl` — append-only регистр прогонов (одна
JSON-строка: run_id, profile, started_at UTC ISO, duration_s, outcome,
skipped, probes), пишется после отчёта best-effort; `maintenance:cleanup`
щадит файл по имени, иначе 30-дневная чистка TASK-0340 стирала бы
единственную память между прогонами. `findings.json` получил блок `history`
по каждой пробе (`runs`, `last_verdicts`) по последним 20 прогонам. Метрики
(`tests/race/metrics.py`) без зависимостей пушатся в `RACE_PUSHGATEWAY_URL`
(job `upcp_race_<profile>`): длительность прогона, вердикты проб, находки;
переменной нет — чистый no-op, сбой сети не меняет ни вердикт, ни exit-код.
`RACE_PARALLEL` (дефолт 1, максимум 4) включает параллельные гипотезы:
порядок findings детерминирован, бюджет проверяется перед стартом каждой
новой гипотезы; дефолт 1 — потому что перекрёстная нагрузка на стенд может
превратить `clean` в шум. `tests/quality_gate` + `tests/race` — **228
passed**; `lane.py check` зелёный. Ветка стоит на ещё не слитой TASK-0340
(шаг cleanup живёт там), MR зависит от её мержа.

**Обещанное контуром стало правдой: хранение артефактов и критерий промоушена
(2026-12-04, TASK-0340)**: `maintenance:cleanup` получил шаг 4 — удаляет
`tests/race/results/*` старше 30 дней (SPEC-0036 §9 обещал это «по образцу
cleanup», а джоб про каталог не знал; он gitignored и живёт в build-каталоге
раннера, поэтому только рос). В `docs/ops/race-hunting.md` §6 записан критерий
промоушена пробы в smoke: подтверждённая находка + 10 подряд `clean` ночей в
nightly + smoke остаётся минутами + решение владельца в файле пробы; иначе —
nightly. Страж: два контрактных теста в `tests/race/test_contour_contract.py`.
`tests/quality_gate` + `tests/race` — **196 passed**. Открытыми по контуру
остаются: реестр истории между прогонами, метрики контура, параллельные
гипотезы (нужно решение — где хранить), пустые классы T7–T15, области
`quality`/`structure`, TASK-0304.

**Статусы задач приведены к факту, гейт на пинах зелёный (2026-12-04)**:
develop-пайплайн **775** (`9d728db`) — `success`, `quality:gate` `exit 0`,
`RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0 race=0`, все 9 проб smoke
`clean (0/5)` (T6 и T2 живут в nightly и в гейт не входят). Десять файлов
задач получили статус `done` с блоком
`## Closure` и ссылкой на этот пайплайн: TASK-0272, 0280, 0281, 0295–0299,
0300, 0301; у 0300/0301 закрыты последние AC (`lane:check` зелёный в MR
764/768/774 и в develop). Локально `tests/quality_gate tests/race` — **180
passed**. TASK-0303 тоже закрыт: approval записан задним числом («Утверждаю
дизайн TASK-0303»), AC1/AC3 подтверждаются на первом реальном падении гейта
(реализация сверена по коду и тесту `request_id`). Открытыми остаются только
TASK-0302/0304 (backlog).

**Контракты больше не зависят от окружения (2026-12-04, TASK-0308)**: develop
дважды краснел на `docs:contracts` без изменения схемы — CI разрешал
`fastapi 0.165.1 / pydantic 2.14.4 / starlette 1.10.0`, а локальный venv держал
`0.162.0 / 2.14.2 / 1.3.1`, и upload-поле рендерилось с `format: binary` и без.
Версии запинены в `backend/requirements.txt`; проверка `contracts: OK` теперь
одинакова в venv (3.14) и в свежем `python:3.12-slim`. После апгрейда starlette
1.3→1.10: backend **1760 passed**, `tests/race`+`tests/quality_gate` 180 passed.
Апгрейд этих зависимостей — отдельный MR с перегенерацией контрактов.

**Write skew закрыт: статус пишется условно (2026-12-04, SPEC-0041 /
TASK-0275)**: `apply_status` делает `UPDATE … WHERE id=:id AND status=:expected`;
проигравший получает `409`, не публикует событие и не оставляет claim.
`claim` пишет статус **до** вставки заявки; `PATCH`/`move` отдают 409, контракт
перегенерирован (`docs/contracts/openapi.json`). Проверки: проба
`delivery-t3-claim-vs-cancel` на стенде — `clean (0/5) — state and claims
agree (status=claimed, active=1)`; `backend/tests` — **1765 passed**;
5 новых тестов на шве `apply_status`. Фронтенд: `409` от `/move` даёт
«Задача изменилась — обновляю» и refetch (TASK-0276; весь фронтенд —
**504 passed**).

**Стенд получил жизненный цикл (2026-12-04, TASK-0302)**: правило «поднял —
погасил» в `docs/ops/parallel-work.md` §10, напоминание в `lane.py list`, и
главное — предпроверка портов в `quality:gate`: при занятом host-порте печатается
`event=stand_port_busy port=… holders=…` и строка `stand could not start … this
is not a quality verdict`, вместо сырого `bind: address already in use` (инцидент
793). Порты `UPCP_PORT_*` не тронуты — изоляция прогонов остаётся отдельным
решением. `tests/parallel_lanes` — **25 passed**.

**T3 подтвердил write skew: отменённая задача с живой заявкой (2026-12-04,
TASK-0274)**: проба `delivery-t3-claim-vs-cancel` — агент клеймит задачу в
`ready`, человек в тот же момент её отменяет, один `asyncio.Barrier` — дала
`bug (5/5)`: `O3: the task is cancelled, but 1 claim(s) stay active`. Причина
по коду: `VALID_TRANSITIONS["ready"]` разрешает и `claimed`, и `cancelled`;
`claim` и `PATCH`/`move` читают `status` и пишут его безусловно, а уникальный
индекс охраняет только строку claim. Находка: fingerprint `1cb1f6731903be6f`,
severity high. Фикс по D5 — отдельная feature-задача: условная запись с
`409` меняет контракт `PATCH`. `tests/race`+`tests/quality_gate` —
**194 passed**; стенд снесён.

**Класс T2 закрыт, оракул O2 в контуре (2026-12-04, TASK-0273)**: проба
`delivery-t2-project-lost-update` — четыре клиента за барьером патчат **разные**
поля одного проекта (`name`/`slug`/`description`/`status`), затем read-back;
`Observation.payload` несёт отправленный и возвращённый JSON, поэтому O2
сравнивает значения, а не коды ответов. Честная сборка — `clean (0/5) — every
accepted change is visible (4 field(s))`; мутант «запись всей строки из
устаревшего снимка» (пауза 50 мс между чтением и записью) — `bug (5/5)` с
именем потерянного поля. В smoke пробу не продвигали: T2 живёт в nightly.
`tests/race`+`tests/quality_gate` — **187 passed**. Develop-пайплайн **782**
(`d4dd3a2`) — `success`, `quality:gate` `exit 0`, `RCs: … race=0`, 9 проб smoke
`clean (0/5)`: T2 в гейт не входит, как и задумано.

**Контур слит в develop и закрыл пустой слот T5 (2026-12-03)**: MR **!183**
слит (`130054a`), контур в develop. Следом — `delivery-t5-component-double-submit`
(SPEC-0036 §16, TASK-0272): 8 клиентов отправляют один payload компонента
**без slug** за барьером и затем ретрай; ожидание — один 201 и остальные 409.
Честная сборка `clean 0/5` (9 попыток), мутант без `conflict_on_unique` —
`probabilistic bug 6/10` (1×500), значит проба чувствительна. Слот T5 в smoke
закрыт: smoke покрывает T1/T4/T5. Таксономия — 10 проб.

**T4 в identity — дюжина 500 вместо 409, найдено и починено (2026-12-02,
TASK-0281, SPEC-0040 R6)**: проба `identity-t4-agent-name` (8 воркеров, одно
имя) дала `bug (4/5)` — 7×500 вместо 409: `create_agent` делал `flush` без
маппинга уникального нарушения. Фикс — `conflict_on_unique` вокруг `flush`
(паттерн TASK-0227/0290); регресс-тест
`test_a_duplicate_agent_name_is_a_conflict_not_a_server_error` красный до
(IntegrityError) и зелёный после (Conflict). После пересборки проба `clean 0/5`
(«exactly one winner among 8»); backend **1760 passed**. Класс T4 → проба в
smoke гейта. Таксономия: 9 проб (T1 ×4, T4 ×4, T6 ×1).

**Область identity в контуре (2026-12-02, SPEC-0040, TASK-0280)**: две пробы
класса T1 на существующем O1 — `identity-t1-agent-then-token` (агент создан →
токен выдан сразу; класс gate 3296) и `identity-t1-token-then-use` (свежий ключ
сразу работает на `GET /agent/me`; класс TASK-0143). N цепочек за барьером, O1
судит представительную пару; класс T1 → обе в smoke гейта. **Калибровка
честная:** honest `clean 0/5`, но мутант без `db.commit()` тоже `clean 0/5` при
8 и 50 воркерах — окно «ответ → teardown-commit» в однопроцессном uvicorn не
открывается. Значит пробы защищают ручки (404/401/500, scope/auth), а класс
закрывает статический аудит TASK-0211; это записано в SPEC-0040, DESIGN-0040
§4.2 и таксономии. Матрица покрытия — 8 проб (T1 ×4, T4 ×3, T6 ×1); новый
слот 280–289 под SPEC-0040.

**Работа контура оформлена как спеки и дизайны (2026-12-02, ретроспективно)**:
`SPEC-0038` + `DESIGN-0038` — доставка находки (issue-карточка + человеческое
уведомление, TASK-0295); `SPEC-0039` + `DESIGN-0039` — доверие к контуру
(порог шума, таймаут/изоляция/бюджет, оракул O6, канарейка; TASK-0296…0299).
Оба документа оформлены задним числом по факту реализации: постановка, методы,
контракты, R/AC с названными тестами, D-решения с альтернативами, риски и
откат. Честно зафиксировано отклонение от red-first в TASK-0295 (тесты после
модуля). Задачи 0295–0299 переведены на свои спеки/дизайны; полосы (lanes)
заявили новые пути `specs/SPEC-0038*`, `specs/SPEC-0039*`,
`design/DESIGN-0038*`, `design/DESIGN-0039*`.

**Таксономия контура в репозитории (2026-12-02, TASK-0271)**: классы T1–T15 и
оракулы O1–O13 перенесены из незакоммиченного черновика в
`docs/ops/race-taxonomy.md` — «класс → провокация → контракт → оракул → проба»,
таблица оракулов, матрица покрытия (6 проб: T1 ×2, T4 ×3, T6 ×1; smoke T1/T4/T5,
пустой слот T5 виден) и рецепт добавления пробы. Зафиксировано
переопределение O6 (TASK-0298, персистентность) и что инвариант черновика «нет
5xx/таймаутов» разложен по общим правилам; SPEC-0036 §15, runbook и INDEX
ссылаются на документ. Контрактные тесты держат паритет: каждая гипотеза →
зарегистрированный оракул + существующий сценарий. `tests/race`+
`tests/quality_gate` — **178 passed**.

**Недельная мутация-канарейка (2026-12-02, TASK-0299)**: контур теперь
доказывает, что не ослеп. В `race:hunt` при `RACE_CANARY=1` (недельное
расписание, переменная; обычная ночь не меняется) выполняются две половины
калибровки: честная сборка → `canary.py verify --expect clean` (проба не
залипла красной), затем мутант «2xx без записи» (`docker compose cp` +
restart) → `--expect bug` (контур видит класс). Мутант — патч по якорю
`ProjectService.create`: если обработчик переписали, команда падает с
«update the mutant», а не молчит. Провал канарейки красит джоб и шлёт
Telegram «канарейка не сработала» (best-effort). Живой прогон на стенде:
`canary[clean]: honest build: probe is green` и `canary[bug]: mutant: probe is
red (bug)`; стенд погашен. `tests/race`+`tests/quality_gate` — **176 passed**.

**Оракул персистентности O6 (2026-12-02, TASK-0298)**: класс «2xx без записи»
(тот, что вскрылся в TASK-0293 руками через Postgres) теперь ловится
чёрным ящиком. `Observation` несёт метку `check` (`write`/`readback`), оракул
`O6` требует: каждая 2xx-запись читается по id на следующем запросе; readback
404/5xx → «success was not persisted», не-2xx запись → «nothing was created»,
наблюдения без разметки → `env` (ошибка пробы, не вердикт). Новая гипотеза
`delivery-t1-project-persisted` (T1, 8 воркеров, уникальные slug) входит и в
smoke гейта. Калибровка на стенде: честная сборка `clean 0/5`, мутант
`ProjectService.create` (2xx + delete) — `bug 5/5` с точным detail; стенд
погашен (0 контейнеров, 0 каталогов). `tests/race`+`tests/quality_gate` —
**163 passed**.

**Таймаут, изоляция и бюджет прогона (2026-12-02, TASK-0297)**: одна
зависшая проба больше не съедает ночь. Каждая попытка идёт под
`asyncio.wait_for` (`RACE_ATTEMPT_TIMEOUT`, 90 с): таймаут — `env`-вердикт, не
нарушение. Любое исключение сценария тоже изолируется (`scenario crashed: …`),
прогон идёт к следующей гипотезе; отмена джоба по-прежнему не глотается.
`RACE_RUN_BUDGET` (45 мин) проверяется перед каждой гипотезой: после него
новые не стартуют, `findings.json` получает `outcome: budget_exhausted` и
`skipped_hypotheses`, exit 0 без находок. Частичный прогон честно сообщается
(Telegram: что не проверено; issue не заводится), а находка, подтверждённая до
бюджета, получает issue с припиской о частичности. 7 тестов изоляции (6
красных до реализации), `tests/race`+`tests/quality_gate` — **157 passed**.

**Шумовой порог контура (2026-12-02, TASK-0296)**: одиночное нарушение больше
не тревога. `classify` считает только содержательные попытки: `bug` — все
содержательные провалились (≥2), `probabilistic bug` — ≥2 нарушения и доля
≥20 % выборки, иначе `flake` (1 из 5 — лид, а не находка). При первом
нарушении прогон добивает выборку блоками по 5 до 10 в том же прогоне
(максимум 2 блока); чистая и детерминированно сломанная проба повторы не
растягивают. `flake` не создаёт issue и не пишет в Telegram, но остаётся в
`findings.json` и отчёте гейта; `reproducibility` — реальные нарушения к
попыткам, `detail` не подменяется транспортом. Гейт и ночь краснеют только на
воспроизведённом нарушении. 16 тестов классификатора (красные до реализации:
10 failed), `tests/race`+`tests/quality_gate` — **150 passed**.

**Находка контура = GitLab issue + человеческое уведомление (2026-12-02,
TASK-0295)**: находка теперь живёт в GitLab issue (метка `race-finding`,
маркер fingerprint, «ожидали/получили», команда воспроизведения,
evidence-таблица, хвост app-лога с `request_id`, подозреваемый слой, чеклист
фикса; `repro.sh`, `findings.json` и лог — вложения через `/uploads`).
Повторная находка того же fingerprint добавляет note, а не второй issue.
Telegram-сообщение стало коротким и человеческим (HTML: что случилось, почему
плохо, сколько повторов, номер issue ссылкой, сборка) — читается без
контекста; `env`-прогон говорит, но issue не заводит. В CI уведомление —
отдельный шаг `--notify-run` **после** сбора app-логов, иначе issue приходил
бы без трейсбека. Тексты — `tests/race/explain.py` (код, не модель), каналы —
`tests/race/gitlab.py` / `tests/race/notify.py`. Проверено: 134 теста
`tests/race`+`tests/quality_gate`, живой read-only доступ к API проекта 10
(токен `qwen-agent`, scope `api`) — запись пройдёт; первый живой issue
появится на первой находке.

**Контур гонок — T6-проба, Telegram-уведомления, две находки (2026-12-02,
TASK-0220/0270/0292/0293/0294)**: механизм доведён до рабочего состояния.
T6 (`claim`) реализован по D1/D2/D3: N разных агентов с N ключами
(`POST /agents` → `POST /agents/{id}/tokens`, `X-Agent-Token`), контрольный
claim отделяет `env` от находки, O5 ужесточён до `losers=(409,)`. Проба нашла
**два реальных дефекта**: (1) TASK-0293 — `NotificationTrigger` писал
`user_id='system'`, FK `notification → user_account` это отвергал, проглоченная
ошибка отравляла транзакцию запроса: claim отдавал 2xx (8/8 «победителей») и
ничего не сохранял; (2) TASK-0294 — проигравший гонку claim получал
`UniqueViolation` → 500 вместо 409. Оба починены (SAVEPOINT + пропуск
недоставляемого получателя; `conflict_on_unique` в claim). Итог живых прогонов:
T6 8/8 фантомных → 4/5×500 → **clean 0/5**, nightly 5/5 clean, smoke 4/4;
backend **1758 passed**, стенд погашен в том же заходе. Уведомления:
`tests/race/notify.py` + `--notify` в гейте и `race:hunt` — подтверждённая
находка или `env` уходят в Telegram (`event=race_notify status=sent`
проверено вживую), `clean`/`flake` молчат. Юнит-тесты контура теперь гоняются
в первом шаге `quality:gate`. TASK-0270 закрыт с переписанной AC2 (корень #661
не воспроизведён 0/1200, падений гейта после TASK-0303 нет; класс 500 теперь
наблюдаем: request_id + app-логи + Telegram). TASK-0292 — `db-schema.md`
показывает уникальности. Runbook: `docs/ops/race-hunting.md` §7.1.

**Process — Design Gate (SPEC-0030, 2026-11-08)**: standard/feature работы
проходят обязательный design review и approval Дмитрия до production-кода;
три уровня (micro / standard / feature), P1–P17 как критерий завершения
планирования, red-тесты разрешены до approval, материальные изменения
reopen gate. Правила: `AGENTS.md` §4.1, `docs/04-spec-flow.md`, шаблоны
`docs/templates/`; дизайн: `design/DESIGN-0030-design-gate.md`. Долг:
TASK-0192 (bootstrap sync). TASK-0190/0191 DONE 2026-11-08; evidence —
V1–V5 в `tasks/TASK-0190-design-gate-rules.md`.

**Quality gate — SPEC-0035 performance assessment (2026-11-13, design
review pending)**: этап `perf:verdict` в develop-пайплайне — детерминированный
вердикт `improved/neutral/regressed/insufficient_data` на каждый мерж
(advisory), история через carry-forward артефакта (`perf-history.json`, ≤5),
Pushgateway в dev-контуре → Grafana «Perf Trends» (dev-only provider), ночной
load через тот же путь, LLM-агент (`.qwen/skills/perf-review` +
`scripts/perf_review.py`, durable Scheduled Task в `qwen serve`) публикует
оценку в журнал-issue и заметки на слитых MR. Инструментарий GitLab
инвентаризирован (`docs/ops/gitlab-tooling.md`). Артефакты Phase 1:
`specs/SPEC-0035-quality-gate-perf-assessment.md`,
`design/DESIGN-0035-quality-gate-perf-assessment.md`, TASK-0212…0218.
Design Gate **approved** Dmitry 2026-11-13 — «Подтверждаю.»; реализация
TASK-0213…0218 в ветке `feature/SPEC-0035-perf-assessment` (MR !153):
движок вердикта (16 тестов), CI-джоб (5 контрактных), pushgateway dev +
Engine-API join (3), дашборд (4), агент (9) — **47 passed** в
`tests/quality_gate`, ruff clean; rc=0 на fixture-репетиции. Red-кадр:
11 failed + 2 collection error (`design/DESIGN-0035` §4.2). Первый live-прогон 2026-11-13 (локальный стек :38080, 3×45 s): вердикт
`regressed` (reference = baseline), push в pushgateway 39098, в Prometheus
`upcp_perf_verdict{profile="verdict"}=-1` и p95 по сценариям, дашборд
`upcp-perf-trends` загружен в папку **UPCP Dev**; gate агента — `due: 5
pipeline(s)`, `prepare` — 0 паков (в реальных пайплайнах ещё нет
`perf:verdict`-артефактов). Найдены и исправлены два дефекта: `python` нет в
PATH демона (gate-обёртка `scripts/perf_review_gate.sh`) и provisioning-файлы
создавались `0600` (Grafana не стартовала; требуется `0644`). Durable
Scheduled Task зарегистрирован в `qwen serve` (`qm7xthh6`, cron `7,37 * * * *`).
TASK-0215/0216 — done; TASK-0214 (live история/артефакты) и TASK-0217 (первый
publish) ждут первого develop-пайплайна после батча. Baseline-документ `docs/testing/performance-baselines.md`
готов, TASK-0163 закрыт.

**Perf review — алерты и отчётность (2026-11-14, TASK-0226, approved
«Утверждаю.»)**: частота агентской задачи снижена с 48 до 2 запусков в сутки
(durable `4eeyyzil`, `17 9,18 * * *`). `publish` теперь всегда пишет
`.qwen/state/perf-review/pipeline-<id>.report.md` и **детерминированно** (код,
не модель) поднимает алерт при `verdict=regressed` или регрессии, которой не
было в прошлом обработанном прогоне: GitLab issue `perf regression` (метки
`perf,perf-alert`, assignee, mention) + Telegram `sendDocument` с файлом
отчёта (токен из env или `~/.config/upcp/perf-review.env`, 0600; сбой доставки
не блокирует публикацию). Оценка — свободная форма, юмор допустим; контракт:
заголовок `### ` и цифры только из пака. 15 новых тестов,
`tests/quality_gate` — **67 passed** (`-o pythonpath=`), ruff clean.
Live: pipeline **#681** (`regressed`) → journal + MR !159 notes, report file,
alert **issue #3**, `telegram=skipped` до появления файла кредов.

**Process — Batch merges (SPEC-0031, 2026-11-08)**: MR в `develop` идут
логическими батчами 2–5 одной спеки/области (≤ 48 ч) через
`batch/<area>-<slug>` и один batch MR; member MR retarget; тяжёлый
`quality:gate` + `deploy:dev` — один раз на `develop` после батча. CI не
менялся. Правила: `AGENTS.md` §4.2, `docs/10-git-conventions.md`,
`docs/ops/merge-batches.md`; шаблон `docs/templates/BATCH-template.md`.
TASK-0193/0194 DONE 2026-11-08; TASK-0195 (retrospective) — backlog.

**Dev infra — SPEC-0032 branch graph (2026-11-11)**: добавлены
`track/<epic>` и `spike/<topic>`. `track/*` push получает свой пайплайн
(lint/typecheck/test/migrations + advisory `sync:check:track`), slice-MR
блокируется `sync:check` (дрейф > 48 ч) и требует ручного
непрерываемого `promote:slice`; джоб только гейт, мержит владелец. Шаг
`promote` между quality и build; mainstream и `quality:gate` не менялись.
`spike/*` — только lint+typecheck, time-box обязателен в задаче.
DESIGN-0032 approved 2026-11-11. Live evidence: `track/pilot-ci` push #605
(`sync: ok age=0h behind=0`) + MR !130 pipeline #606 (`promote:slice`
manual → played job 4879 → pipeline success); `track/pilot-stale` #607/#608
(`sync: required age=75h behind=23`, promote skipped, MR failed);
`spike/pilot-demo` #600 (только lint+typecheck); develop #596 success без
новых джобов; CI Lint `valid: true`; контракт-тесты **9 passed** (red 8),
self-test **3/3**. Пилот выявил дефект раннера (`dubious ownership`, exit
128) → фикс `safe.directory` + регрессионный тест, MR !132. Delivery:
!125/!126/!127 (process docs, vision, SPEC-0032/33/34, DESIGN-0032),
!128/!132 (CI), !129 (docs) — merged. TASK-0196/0197 DONE 2026-11-11;
evidence — `tasks/TASK-0196-track-spike-ci-gates.md`,
`tasks/TASK-0197-branch-graph-docs.md`. Дальше: DESIGN-0033/0034 +
TASK-0198..0201; backlog — TASK-0192, TASK-0195.

**Dev infra — SPEC-0033 agent roles (2026-11-11)**: девять проектных ролей
в `.qwen/agents/` (planner, backend/frontend developer, database-architect,
qa-engineer, aspect-reviewer, cybersecurity-engineer, doc-researcher,
documenter). Read-only роли заперты дважды (allowlist + `approvalMode:
plan`), у разработчиков нет `agent`/`cron_*`/`send_message`; `model` не
задан — наследование, маршрутизация у лидера (D1). У каждой роли —
контракт выхода; `aspect-reviewer` сохранил fan-out-таблицу. Каталог
версионируется (`.qwen/*` + `!.qwen/agents/`), `settings.json` остаётся
ignored. DESIGN-0033 approved 2026-11-11; TASK-0198 — контракт-тест **16
passed** (red 2), роли 52–63 строки, live-делегирование в `planner`
вернуло контракт. Delivery: !135. Пилоты **TASK-0199 DONE**: 9/9 ролей
(10 записей) — documenter добавил секцию «Roles and model routing» в
`docs/13-model-routing.md`; backend — guard версии, qa — secret-scan,
database — аудит миграций (**TASK-0203**: 26 дублей FK, сломан
downgrade), frontend — a11y Delivery (**TASK-0204**). Fan-out:
**8 агентов, 7/7 аспектов, 0 failed**; major закрыты, minor/nit —
**TASK-0205**. Негатив allowlist подтверждён. Дальше: DESIGN-0034 +
TASK-0200/0201; backlog — TASK-0192/0195/0202..0205.

**Data — schema integrity (TASK-0203, 2026-11-11)**: миграция **0024**
устранила 26 дублей FK (0019 дропал не то имя), добавила
`notification.user_id → user_account` (`CASCADE`, `NOT VALID` из-за 39
orphan-строк на dev) и `agent_inbox_event.task_id → task` (`SET NULL`) +
индекс; `user_id` сужен до `varchar(36)`. Починены downgrade 0008/0019/
0021/0023; `backend:migrations` проверяет целостность и обе цепочки
отката. Red: checker на dev — **28 проблем**; после — 0 дублей. Пустая
БД: upgrade head + `0023→0021→head` + `0019→0018→head` — checker OK.
dev: notifications 39→39, FK `NOT VALID`, inbox-FK validated, head 0024.
Stage (0 орфанов) валидируется при следующем `deploy:stage`. Долг —
TASK-0206 (очистка 39 уведомлений и `VALIDATE`). Delivery: MR **!139
merged** (`86f0432`); CI #627 `backend:migrations` — upgrade, обе
downgrade-цепочки и checker success. TASK-0203 **DONE 2026-11-11**.
Evidence: `tasks/TASK-0203-schema-integrity-migrations.md`.

**Knowledge base — layer 1 (TASK-0200, 2026-11-12)**: сгенерированные
контракты `docs/contracts/{openapi.json, api-endpoints.md, db-schema.md,
migrations.md}` из `app.main` (**102 пути, 38 таблиц** против 9 в
`alembic/env.py`, head 0024) с жёстким гейтом `docs:contracts`;
`docs/kb/library-notes.md` (**8 версионных пинов**) + freshness-гейт
`kb_sync_docs.py --check`; `docs/kb/README.md` — карта ретрива, иерархия
конфликтов и триггеры layer 2 (pgvector не начат). Red: `missing ×4`,
`stale note: fastapi`, CI падал дважды до фиксов (`GIT_DEPTH=1`,
`CI_COMMIT_SHA` приоритетнее `git log`), потом — **CI #638
`docs:contracts`: contracts OK (4), notes OK (8)**. Документация:
`api-design.md` (пути `/openapi.json`, ссылка на инвентарь),
`data-model.md` (баннер), INDEX. TASK-0200 **DONE 2026-11-12**; MR **!142**.
Evidence: `tasks/TASK-0200-kb-layer1.md`. Дальше: TASK-0201 (golden +
eval).

**Knowledge base — eval gate (TASK-0201, 2026-11-12)**: `scripts/kb_search.py`
(BM25-lite, только stdlib, контракт `search_kb`) + golden-набор **25
запросов по 4 источникам** + гейты **recall@5 ≥ 0.80 / MRR ≥ 0.60**.
Baseline: **recall@5 = 0.980, MRR = 0.827**. Red: collection error до
`kb_search`; при итерациях красные прогоны чинили скорер (стеммина,
разделение идентификаторов, стемм имён файлов), пороги не снижались. CI:
пайплайн **#641**, `kb:eval` success (4 passed, JUnit), `docs:contracts`
success. TASK-0201 **DONE 2026-11-12**; MR **!143**. Evidence:
`tasks/TASK-0201-kb-eval.md`.

Три спеки dev-infra (SPEC-0032/0033/0034) сданы. Backlog: TASK-0192,
TASK-0195, TASK-0202, TASK-0204, TASK-0205.

**Data — orphan-notifications cleanup (TASK-0206, 2026-11-12, micro)**:
закрыт долг миграции 0024. На dev все 39 уведомлений оказались
недоставимыми (`default` 21, `system` 17, удалённый аккаунт 1) — это была
вся таблица, валидных строк не было. Политика D1 = удалить (backup
`/tmp/upcp-orphan-notifications-2026-11-12.tsv`), затем
`VALIDATE CONSTRAINT fk_notification_user_id_user_account` одной
транзакцией. После: `orphans=0`, `convalidated=true`, checker
`schema integrity: OK (0 warning(s))`, counts остальных 10 таблиц
без изменений; stage уже был валиден. TASK-0206 **DONE 2026-11-12**.
Следствие для контракта уведомлений (`system`/`default` теперь отбиваются
FK, как на stage) дописано в TASK-0164 (O4).

**Process — legacy status audit (TASK-0207, 2026-11-12)**: шесть задач
M11–M15 сверены с кодом, а не с полем Status. **Закрыты:** TASK-0094
(6/7 AC; bundle budget 433/469 kB raw не выполнен → TASK-0209 AC6),
TASK-0095 (7/8; lazy-mount диалогов → TASK-0209), TASK-0098 (umbrella,
M15 4/4 DONE; 7.7 REST context-pack и 9.4 graceful drain → TASK-0208).
**Сужены до реального остатка:** TASK-0088 (deep links сущностей,
URL-табы, j/k; SavedViews — obsolete), TASK-0093 (2.7 `response_model`,
3.7 UUID, 3.8 ReviewVerdictCard), TASK-0099 (только B7 dependency CRUD).
Evidence: 86 targeted backend tests, frontend `npm run build` RC=0 и
**493 tests passed**, spot-checks в задаче. `docs/AUDIT_FOR_AGENTS.md`
помечен историческим, M15 исправлен. TASK-0207 **DONE 2026-11-12**.

**Process — promote-gate hardening (TASK-0202, 2026-11-12)**:
DESIGN-0202 approved («Утверждаю.»), вариант **B′**. CI-часть сделана:
`TRACK_SYNC_*` игнорируются при `CI` (self-test — `SELFTEST=1`),
`--assert-sha` привязывает вердикт к `CI_COMMIT_SHA`, все 8 образов
запинены digest'ом, git ставится с `--no-install-recommends`,
`.gitlab/CODEOWNERS` фиксирует владение (в CE не enforced). Red: 4 новых
контракт-чека падали; green — **13 passed**, CI Lint `valid`. **H1
применён 2026-11-12** через `glab api` с `GITLAB_HOST=gitlab.local:8929`
(владелец, не Developer-bot): protected `develop`/`main`
(push/merge = Maintainers, без force-push),
`only_allow_merge_if_pipeline_succeeds=true`,
`only_allow_merge_if_all_discussions_are_resolved=true`; снимок —
`docs/ops/branch-tracks.md`. AC1–AC5 закрыты. Батч:
`batch/dev-infra-hardening` (0202 → 0205 → 0192 → 0204), member **!147**.

**Agents — role catalog polish (TASK-0205, 2026-11-12)**: закрыты
minor/nit fan-out-находки без изменения поведения ролей: общий
`backend/tests/_secret_scan.py` (7 паттернов + JWT) вместо двух копий,
общий `backend/tests/_paths.py` вместо `parents[2]`, один
`git check-ignore --stdin -z` вместо ~10 спавнов, fan-out-контракт
проверяется только внутри блока заголовка, канонические команды запинены
в `qa-engineer` + `aspect-reviewer` получил сентинел `чисто` внутри блока
формата. `app_info` теперь читает `app.version` (четвёртая копия версии
убрана). Решения: роли остаются само-содержательными, `lsp` —
privileged (D3), контракты остаются в `backend/tests` (D5). Red **7
failed** → green **45 passed** по контрактам, **1691 passed** весь
бэкенд; каталог — 21 тест (было 16). TASK-0205 **DONE 2026-11-13**.

**Process — bootstrap sync (TASK-0192, 2026-11-12)**: `bootstrap_upcp.py`
(35 → **40** ключей `FILES`) отдаёт `docs/templates/{SPEC,DESIGN,TASK,
BATCH}-template.md` и `docs/ops/merge-batches.md` **копиями из живого
репо при каждом запуске** — второго текста нет, дрейф исключён по
построению. Встроенная генерика дополнена: §4.1 Design Gate
(micro/standard/feature, P1–P17 как критерий планирования), §4.2 Batch
merges (2–5 MR одной области ≤48 ч), `## Design gate` в `docs/04`,
`## Batch merges` в `docs/10`, preflight-остановка без `APPROVED` в
`prompts/01`. Дословного переноса живого `AGENTS.md` нет — скелет
универсален. Red **4 failed** на `d7a721f` (проверено в чистом worktree)
→ green **7 passed**; smoke-генерация: `Design Gate`/`P17`/`APPROVED`
присутствуют, шаблоны побайтово идентичны. TASK-0192 **DONE 2026-11-13**.

**Frontend — Delivery accessibility (TASK-0204, 2026-11-12)**: открытие
задачи доступно с клавиатуры — в названии строки списка и в заголовке
карточки доски теперь настоящий `<button>` с `aria-label` и явным
Enter/Space (мышной `onClick` и e2e-селекторы сохранены); чекбоксы строк
и select-all получили `role=checkbox` + `aria-checked` (включая
`mixed`); skeleton — `role=status`/`aria-busy` с именем, bulk-панель —
`aria-live=polite`, поиск — `type=search` + `aria-label`; хит-зоны 44×44
на мобиле (`min-h-[44px] … sm:min-h-7`, `min-h-11 … sm:min-h-8`),
хедер `flex-wrap`, загрузочная доска `grid-cols-1 sm:2 lg:4`. Открытый
вопрос закрыт: 44 обязательно на мобиле, на десктопе минимум 24 (WCAG
2.2 SC 2.5.8). Red **8 failed** → green **9/9**; весь фронтенд **502
passed** (было 493), `npm run build` RC=0. TASK-0204 **DONE 2026-11-13**.

**Batch — BATCH-20261112-dev-infra-hardening (2026-11-13)**: первый
боевой батч по SPEC-0031. Четыре member'а слиты по порядку (!147 →
!148 → !149 → !150, пайплайны #653/#655/#656/#657 success), batch
заморожен на `4a85ebd`, batch-MR **!151** зелёный (#658) и слит в
`develop` **`e628788`** — мерж шёл **сессией владельца**
(`GITLAB_HOST=gitlab.local:8929`), потому что protected `develop`
(merge = Maintainer) — прямое следствие H1 из TASK-0202; `glab mr merge`
на этом remote молча не находит remote, поэтому мерж через API
`PUT /merge_requests/151/merge`. Develop **#659 success** (16 джоб:
quality:gate, build:backend/frontend, deploy:dev, docs:contracts,
kb:eval); dev проверен: `/health` → `{"status":"ok", db, redis}`, root 200.
Журнал: `docs/ops/merge-batches.md` §8. Задачи 0202/0205/0192/0204 →
**DONE 2026-11-13**. TASK-0195 (retrospective) триггер ещё не сработал:
это пилотный батч 1/2, второй батч либо 2026-11-22.

**Reliability — commit-до-ответа для projects (TASK-0210, 2026-11-13)**:
`POST /api/v1/projects` коммитит до сборки ответа
(`backend/app/api/v1/projects.py:30`) — закрыт класс гонки, который
поймал `quality:gate` **#661** на docs-only диффе: perf smoke получил
`POST …/features → 500` (1 из 363 SLO) из-за FK на ещё не видимый проект
(`GET …/features` при этом отвечал 200 `[]`, поэтому был виден только 500
на вставке). Red: `backend/tests/test_project_create_commit.py` — **2
failed** на `a358d11` (два engine на одном SQLite-файле); FK-вставку из
второго соединения воспроизвести нельзя — SQLite сериализует писателей и
даёт `SQLITE_BUSY` вместо Postgres-MVCC, поэтому второй ассерт —
`not session.in_transaction()`. Green: **2 passed**, бэкенд-сьют
**1697 passed** (86 s), ruff + format + mypy чисто. По пути закрыт второй
красный контракт: `test_engine_dedup` ругался на новый файл (свои engine)
— добавлен в `ALLOWED_OWN_ENGINES` с обоснованием. Аудит области (AC2):
явный commit есть только в `delivery`/`structure`/`projects`, ~29
POST-хендлеров живут на teardown-commit → отдельная задача
`tasks/TASK-0211-commit-before-response-audit.md` (backlog, design
pending). AC3 (гейт без `…/features → 500`) подтверждается на
`develop`-пайплайне после мержа — гейт не запускается на MR.
TASK-0210 **DONE 2026-11-13** (MR **!154**, мерж `c1e7cdc`); AC3 подтверждён
develop-пайплайном **#664**: `SLO: 372/372 met`, `RCs: … perf=0`,
`quality gate exit: 0` — против `362/363` + `scenario_mixed failed` в #661.

**Quality — контур охоты за гонками (SPEC-0036, 2026-11-13, Phase 1)**:
предложение владельца оформлено в `specs/SPEC-0036-race-hunting-contour.md`
+ `design/DESIGN-0036-race-hunting-contour.md` + задачи TASK-0219…0224.
Решения владельца: ночной контур как основной + smoke-подмножество в
`quality:gate`, отдельная роль `race-hunter` (чёрный ящик по allowlist),
пилот без потолка токенов, пилот M0 — T1 (`POST /projects`) + T6 (`claim`).
Диагноз: профиль `concurrency` существует (`profiles.yaml:113-123`), но
гейт берёт `smoke|load` (`.gitlab-ci.yml:590-596`), а `race_claim` принимает
любой `200/201/409/403` (`scenario_concurrency.py:57-69`) при
`error_rate_pct: 15.0` — оракула нет. Red-кадр: `tests/race/` — **5 failed**
(нет `runner.py`, `oracles.py`, гипотез, маркера, ключа `race` в
`build_report`). **Design Gate пройден** 2026-11-13: «Согласен. Подтверждаю.»
(SPEC-0036, DESIGN-0036 §9, TASK-0219…0224 → ready). **TASK-0219 сдан**
(MR **!157** → ветка спеки, `6009c68`): `tests/race/` — contract/oracles
(O1/O4/O5)/runner (`--profile smoke|nightly`, allowlist localhost,
`findings.json` + `repro.sh`, exit 0/1/2), T1/T4-сценарии на
`asyncio.Barrier`, маркер `race`; **14 passed, 1 failed** (агрегация в
гейте — TASK-0223). Пакет импортируется как `race.*`, а не `tests.race`:
имя `tests` занято `backend/tests`. Открыто: AC1 — калибровка против
pre-fix сборки на стенде. CI не менялся.

**Process — параллельные дорожки (TASK-0300, 2026-11-16)**: механизм
параллельной работы — не документ, а контур с проверкой. `parallel/lanes.yaml`
(единственный источник истины: `reserved`/`extra_tasks`/`exclude` диапазоны
номеров, `paths` владения, `branches` для спек, `stand`, `journal`),
`scripts/lane.py` (`list`/`which`/`check`/`worktree add`/`journal add`),
13 контрактных тестов и джоб **`lane:check`** в MR-пайплайнах и на `develop`.
Диапазоны разведены по факту потраченных номеров: **race 270–299**
(219–224, 227 — `extra`), **perf 232–269** (225–231 — `extra`),
**platform 300–339**. Поводом стала живая коллизия: perf занял 0228–0231,
пока platform держал 0228 — номер переехал в 0300. Worktree-рецепт печатает
отставание базы (та самая ловушка, где reset «съедает» коммиты), `check`
предупреждает про общий/бесхозный путь. Документ:
`docs/ops/parallel-work.md` (+2 строки указателя в `AGENTS.md` — файл ровно
400, следующий процессный пункт идёт в `docs/ops`). Продуктовая идея
управления работой зафиксирована черновиком
`docs/drafts/work-management-capability.md` (индекс работ, техдолг как
сущность, трассируемость спека↔задачи), номер спеки не занят.

**Quality — калибровка T1 на стенде (2026-11-16)**: стенд дорожки race
(`upcp-race`, nginx :3220, app :38084, свои `/tmp` данные) поднят из
worktree `239f7e8` (сборка **без** фикса TASK-0210) и посеян
(`admin@example.com`). Итог: T1 на pre-fix — **clean 0/5**, T4 — `probabilistic
bug 4/5` (TASK-0227), 200 параллельных цепочек create→dependent — без единого
500. Причина: FastAPI закрывает yield-зависимости **до** отправки ответа,
поэтому teardown-commit успевает раньше 201 — окна «ответ раньше commit» в
этой версии нет; 500 из #661 имел другую причину (вероятно shared/stale
`project_id` в Locust). Чувствительность метода доказана **мутантом** (201 без
записи → `probabilistic bug 5/5`, после возврата кода — снова clean). Побочно
исправлен классификатор: один env-повтор больше не топит подтверждённое
нарушение (тест). **Решение владельца 2026-11-16: «1 + 2»** — G1
переформулирован на **мутационную калибровку** (SPEC-0036 REOPENED →
approved), поиск истинного корня 500 в #661 вынесен в **TASK-0270**.
Ресурсы освобождены в тот же день: стенд `upcp-race` погашен
(`compose down`), worktree `upcp-prefix-0210` удалён, `/tmp/upcp-race-*` и
образ `upcp-race-app` удалены; правило «поднимать под проверку и гасить
сразу» фиксируется в **TASK-0302** (platform, backlog).

**Reliability — расследование #661 (TASK-0270, 2026-11-17)**: гипотезы
проверены по артефактам упавшего attempt'а (job 5412, `failures.csv`: 1 отказ
из 363, `POST …/features`, 07:41:02). H1 (shared/stale `project_id`) и H2
(удаление проекта) **опровергнуты** кодом сценария, H3 маловероятна
(слаг 36^6), ведущая — **H4: транзиентная ошибка БД после chaos**
(`db_restart` в 07:40:03, отказ в 07:41:02, retry зелёный). Воспроизведение
требует стенда (по рецепту TASK-0219, гасить по TASK-0302) — задача
`in_progress`. Вскрыто слепое пятно: гейт не сохраняет app-логи, поэтому
трейсбек #661 утерян; закрытие — **TASK-0303** (логи app в артефакты при
падении + `request_id` в 500), реализовано, ждёт подтверждения на первом
падении гейта.

**Reliability — гонка на slug → 409 вместо 500 (TASK-0227, 2026-11-17,
done)**: первая находка контура гонок закрыта. `ProjectService.create` и
`FeatureService.create` ловят `IntegrityError` вокруг `flush`, откатывают
сессию и отдают доменный `Conflict` с тем же сообщением, что и pre-check;
не-unique нарушение (FK) пробрасывается дальше — иначе feature на
несуществующий проект отвечал бы «slug already exists». Единицей
доказательства стал стенд: до фикса (файл из `HEAD` через `docker cp`)
`delivery-t4-project-slug` — `probabilistic bug 3/5` (2×500), после —
`clean 0/5`; для features добавлена проба `delivery-t4-feature-slug` +
`scenarios/delivery_t4_features.py`: `probabilistic bug 2/5` (4×500) →
`clean 0/5`. Юнит-тесты `test_slug_conflict_race.py` (5, red→green, включая
негативный «FK не маскируется» и «сообщение совпадает с последовательным
путём»), полный бэкенд-сьют 1725 passed. Стенд погашен в том же заходе.
Открытые хвосты того же класса: **TASK-0290** (`update()` со slug, create
component/module) и **TASK-0291** (модели не объявляют три slug-уникальности
из миграции 0011).

**Schema — паритет моделей и миграции 0011 (TASK-0291, 2026-11-18, done)**:
`Feature.__table_args__` (`uq_feature_project_slug`), `Component`
(`uq_component_project_slug`), `Module` (`uq_module_component_slug`) — имена
и колонки взяты из миграции, новых миграций нет. Причина: герметичные тесты
строят схему из моделей, поэтому дубль `(родитель, slug)` проходил там, где
Postgres его отвергает — из-за этого в TASK-0227 пришлось подменять
`Session.flush`. Доказательство — 4 теста `test_schema_unique_parity.py`:
паритет в обе стороны (тест парсит `op.create_unique_constraint` из файла
миграции, список не дублируется) и поведение (дубль → `IntegrityError`, тот
же slug в другом проекте/компоненте проходит, сессия жива после нарушения).
Полный бэкенд-сьют **1731 passed** — ни одна фикстура не сеяла дубли, риск
«`create_all` начнёт падать в чужих тестах» не реализовался.

**Reliability — дубль slug на любом пишущем пути = 409 (TASK-0290, 2026-11-18,
done)**: класс 500 из TASK-0227 закрыт целиком. `app/shared/integrity.py` —
`conflict_on_unique(session, message)`: `rollback()` и `Conflict` только для
нарушения уникальности (SQLite и Postgres формулируют по-разному, предикат
один), FK/CHECK по-прежнему 500. Guard стоит на восьми точках записи:
projects/features/components/modules × create/update; блоки TASK-0227
переведены на helper. `FeatureService.update` получил pre-check по slug — до
этого переименование на slug соседа давало 500 без всякой гонки. Живая проба
`delivery-t4-project-slug-update` (класс T4, попадает и в smoke гейта):
до фикса `probabilistic bug 3/5` (3×500), после `clean 0/5`. Тесты: 14
параметризованных (`test_duplicate_slug_write_paths.py`) + 5 юнит-тестов
helper'а, полный бэкенд-сьют **1750 passed**. Стенд погашен в том же заходе.

**Process — роль race-hunter и runbook контура (TASK-0221 + TASK-0224,
2026-11-24, done)**: каталог ролей вырос до десяти. `race-hunter` — чёрный
ящик: гипотезы по `/openapi.json`, запись только в `tests/race/**`,
`approvalMode: plan`; контракт-тест каталога получил третий класс ролей
(`_SCOPED_ROLES`) и парсит машиночитаемый блок «Разрешённые пути записи»,
негатив «backend/app в scope» — красный. Три skills
(`openapi-race-hypotheses`, `concurrency-scenario-generator`,
`flake-triage`) версионированы исключением `.qwen/skills/*/*.md`, строка
роли добавлена в `docs/13-model-routing.md` (Pro для гипотез и триажа,
routine для прогонов). Пробный запуск роли дал 6 гипотез из контракта
(`docs/drafts/race-hypotheses-trial-2026-11-24.yaml`, классы T1/T2/T3/T4/T6;
промоушен не делался — по D7 только после подтверждённой находки).
Runbook `docs/ops/race-hunting.md` покрывает стенд → прогон → чтение
`findings.json` → задачу → промоушен → выключение; навигация догнала
TASK-0223: `docs/INDEX.md`, `docs/09-testing-standards.md` (§6 concurrency),
`docs/ops/ci-quality-gates.md` (tier-таблица, `RC_RACE`, артефакты).
Бэкенд-сьют **1753 passed**, `kb_sync_docs --check` и `gen_contracts
--check` зелёные, `AGENTS.md` не тронут.

**CI — ночная и ручная охота за гонками (TASK-0222, 2026-11-24)**: джоб
`race:hunt` — стадия `quality`, правила только `schedule`/`web`/`trigger`
(ни push, ни MR, ни develop), `--profile nightly --report`. Свой стек:
проект `upcp-race-ci`, env `.env.race-ci`, полоса **3075/38085/35437/36387**
(все четыре порта отличаются от гейта — проверяет контракт-тест), данные
`./data/race-ci-*`, `down -v` в `after_script`, `app`-логи в артефакт. С
гейтом делит `resource_group: quality-gate`, чтобы два тяжёлых эфемерных
стека не поднимались одновременно. Вердикт не маскируется: `RC_RACE`
печатается и выносится `exit`, `allow_failure: true` — чтобы ночь не
блокировала мержи (авторитет для мержей — гейт). `workflow.rules` получили
`web`/`trigger` — безопасно, потому что правила есть у всех джобов и ни одно
не матчит эти источники: on-demand пайплайн содержит ровно `race:hunt`.
Контракт — 6 тестов `test_ci_race_hunt_contract.py` (red на develop:
1 failed + 5 errors).

**Оговорка и первый прогон (2026-11-24):** on-demand через `web`/`api`
оказался вреден — такой пайплайн матчит все веточные правила и запускает
полный набор (пайплайн 745: 19 джобов, `race:hunt` не создан, отменён).
Реализован фолбэк D8: `race:hunt` — **ручной джоб** в develop-пайплайне,
ночью стартует по `schedule`. Первый ручной прогон (пайплайн 747, джоб 6475):
`stack: project=upcp-race-ci ports=UPCP_PORT_BACKEND=38085`, четыре пробы
`clean (0/5)`, `RC_RACE=0`, 70.6 s, артефакт
`tests/race/results/20261124T161426Z-nightly/` + `app-hunt.log`.



**Process — слоты номеров (TASK-0301, 2026-11-16)**: номер задачи выдаётся из
слота её спеки (10 номеров на спеку, при заполнении — следующий свободный
блок, `lane.py slot new|seat`), внеспековые находки и техдолг — в `tail`-блоке
дорожки. `lane.py check` читает `**Spec:**` задачи и падает на несовпадении со
слотом; tail принимает любую спеку. Данные для размера: 209 задач, максимум
10 на спеку, 28 `mini-spec` + 6 без спеки. **Порты стендов, Grafana UID,
префиксы метрик и артефактов сознательно вне объёма** — это ломающие места,
решение отдельное (указание владельца). Реестр: race 270–279 `SPEC-0036` +
290–299 tail, platform 300–309 tail; 23 контрактных теста.

**TASK-0186/0187/0188/0189 DONE 2026-11-08 — обзор проекта, Delivery и
наблюдаемость dev-деплоя**: (0186) виджеты обзора проекта запрашивают
health/tasks/audit по UUID вместо slug — `/api/v1/projects/upcp/health`
возвращал 404, с UUID — 200; live-браузер: Health Score с реальными данными,
`api_errors=[]`. (0187) Delivery открывается канбаном; статусы во фронте
приведены к каноническим snake_case (`in_progress`, `ready_for_review`) —
дефисные значения давали 422, а `in_progress`-задачи падали в Backlog; новый
`POST /api/v1/tasks/{id}/move` проходит кратчайший путь жизненного цикла
(`backlog → ready → claimed → in_progress`), пишет один финальный статус и
одно событие с `path`; человеческие возвраты (Backlog, cancelled,
переоткрытие `done`) — в `HUMAN_TRANSITIONS`, `PATCH` остаётся строгим;
карточка задачи и панель деталей переработаны; доска и виджеты обзора
грузят все задачи проекта (`fetchAllProjectTasks`, страницы по 100, cap
1000) — раньше API-дефолт 20 скрывал 34 из 54 задач. Live `:3073`:
backlog→in_progress→backlog **200**, `in-progress` → **422**, доска — 4
колонки, List view — переключатель. (0188) `deploy:dev` включает профиль
`observability` для `upcp-dev`: Prometheus 39096 / Grafana 33003 / Loki 3103 /
Tempo 3203 / OTLP 4323-4324 / Alertmanager 39097,
`prometheus-dev.yml` (`environment: dev`), метка коллектора `dev`. Live:
13 контейнеров, targets `upcp-app/postgres/redis` **up** с `environment=dev`,
`upcp_http_requests_total` 12→13 после запросов к `:3073`, auth/DB-pool/
redis/tasks_active серии на месте, Grafana 200 (4 dashboards, 3 datasources),
Loki `service_name=upcp-backend`, Tempo 5 трейсов, Alertmanager 200.
Гейты: backend **1650 passed** (coverage gate), ruff/format/mypy (122) чисто;
frontend **493 passed**, lint 0 errors, build OK; quality gate 571 + deploy:dev
success. MRs: !116 (основная реализация), !117/!118/!123 (e2e list-view
helpers), !119 (полная загрузка задач), !121 (e2e timeout 60s), !122
(чистый старт gate). Финальный develop-пайплайн **581**: quality:gate +
deploy:dev — success; TASK-0189 (gate clean start) DONE. Evidence:
`tasks/TASK-0186-project-overview-uuid.md`,
`tasks/TASK-0187-delivery-kanban-lifecycle.md`,
`tasks/TASK-0188-dev-observability-contour.md`,
`tasks/TASK-0189-quality-gate-clean-start.md`.

**TASK-0181 DONE 2026-11-07 — контур наблюдаемости для dev (по образцу
TASK-0180/stage)**: `docker-compose.yml` (проект `upcp`) получил
prometheus/grafana/loki/tempo/otel-collector под профилем `observability` на
dev-портах **39090/33000/3100/3200/4317-4318** (нативные порты образов,
свободны на хосте, disjoint от test 39091/33001/3101/3201/4319-4320 и stage
39093/33002/3102/3202/4321-4322), бинды 127.0.0.1, named volumes
`*-dev-data`; `observability/prometheus-dev.yml` (label `environment: dev`);
app → `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317`. `tracing.py`:
OTLP выбирается при явно заданном endpoint даже в `env=local` (опт-ин dev),
`http://` → insecure gRPC target, console-fallback сохранён. Общий
`otel-collector-config.yaml`: метка окружения стала env-driven
(`${env:OTEL_DEPLOYMENT_ENVIRONMENT:-test}`), dev=`dev`, stage=`stage`
(исправлена прежняя жёсткая метка `test`). Live: 4/4 готовы
(prom 39090/grafana 33000/loki 3100/tempo 3200), targets `upcp-app` **up** с
`environment="dev"`, Grafana datasources Prometheus/Loki/Tempo provisioned,
синтетический OTLP-трейс и метрика дошли (метрика с `environment="dev"`),
после пересборки образа dev-app шлёт реальные трейсы в Tempo
(`service.name=upcp-backend`, 5 шт). Гейты: **1591 passed, coverage
91.41%**, ruff/format/mypy (119) чисто, `docker compose config` dev+stage OK,
конфиг коллектора проходит `validate`. Docs: docs/11 (dev-колонка + запуск),
`docs/ops/observability-stack.md` §8.2, CHANGELOG. Замечание: stage-коллектор
подхватит метку `stage` при следующем пересоздании (`.env.stage` локально
отсутствует, контейнер не трогали). Evidence:
`tasks/TASK-0181-dev-observability.md`.

**TASK-0182 DONE 2026-11-07 — адекватность контура: аудит + фиксы F1–F10**:
проверены 5 дашбордов (Prometheus API до/после нагрузки, путь Grafana
`/api/ds/query`, headless-браузер), `alerts.yml`, Loki/Tempo, сценарий
отказа app. **Починено**: (F1) алерты на реальные `upcp_http_*` (3 правила
были мертвы); (F2) Alertmanager в контуре (dev 39094/stage 39095) + forward
из Prometheus + inhibit AppDown, live: AppDown → `firing` → Alertmanager
`active` → очищено; (F3) rate-limit внутри metrics/tracing — 429 видны
(31 серия) + `upcp_rate_limit_hits_total`; (F4) 8 «мёртвых» метрик
инструментированы (auth/claims/heartbeats/evidence/rate-limit/redis/DB-pool/
tasks_active, сэмплеры 15s/30s); (F5) error-rate = 0% вместо NaN/No data;
(F6) OTLP-логи app → collector → Loki (`service_name=upcp-backend`, панель
логов); (F7) postgres/redis exporters (pg_up/redis_up=1); (F8) Go-панели
заменены; (F9) `dashboards/common` + security только в test; (F10) docs.
Панели — на datasource-переменных (UID-пин откачен: ронял живой Grafana).
Live-браузер: overview 10/10, performance 9/9, resources 8/8, chaos 6/6 с
данными, 0 errors. Гейты: **1617 passed, coverage 91.09%**, ruff/format/mypy
(122) чисто. Замечание: stage подхватит конфиг при следующем запуске контура
(нет `.env.stage`). Evidence: `tasks/TASK-0182-observability-contour-audit.md`.

**TASK-0183 DONE 2026-11-07 — структурный фикс data-path деплоев**: причина
инцидента 2026-11-06 (и повторного опустошения `upcp-dev` 2026-11-07,
44 таблицы / 0 пользователей после `deploy:dev` #558) устранена:
`deploy:dev`/`deploy:stage` больше не используют относительные пути внутри
checkout'а раннера (`/builds/...`, который удаляется при `GIT_STRATEGY:
clone`), а передают абсолютные постоянные пути
**`/var/lib/upcp/data/{postgres,redis}-{stage,dev}`**; в обоих job'ах
pre-flight guard падает до `up -d`, если путь относительный или под
`/builds`. Compose-дефолты `./data/*` сохранены для локального запуска.
Данные stage перенесены (`cp -a` через alpine, 64.8 МБ, uid 999; исходник
оставлен как rollback), stage поднят на новом пути: **2 пользователя /
139 задач / alembic 0023**, app healthy, nginx 200, login 401 (не 500),
prometheus stage `pg_up=1` (`environment=stage`). Контракт:
`backend/tests/test_deploy_data_paths.py` (4 теста, red→green); docs/11
§Data paths + runbook миграции; CHANGELOG. Следующий шаг (по решению
владельца): пересидить dev после деплоя с новым путём. Evidence:
`tasks/TASK-0183-deploy-data-paths.md`.

**TASK-0184 DONE 2026-11-07 — dev пересижен на постоянном пути данных**:
после TASK-0183 деплой перевёл `upcp-dev` на
`/var/lib/upcp/data/postgres-dev` (БД пустая); выполнена чистая
последовательность wipe → initdb → alembic 0023 → `/auth/setup`
(`admin@upcp.dev`, пароль только в untracked `.env.dev.local`) →
`seed_dev` → `seed_full` → `seed_mechanisms` (**negative paths 11/11**) →
`seed_backfill.sql` (**membership 1, analytics 35, stale_claims 1**) →
`verify_seed.py` **56/56 PASS**. Итог: **3 проекта / 11 фич / 54 задачи /
25 audit-событий**, nginx `:3073` 200, login через nginx 200. Попутно
актуализирован seed-тулинг под SPEC-0028: scopes у agent-ключей, MCP-проверка
с `X-Agent-Token`, psql-переменная `seed_email`, детерминированная
probe-задача для forbidden-edge, третий проект. Наблюдение в очередь: у
`upcp-dev` в env остался `OTEL_EXPORTER_OTLP_ENDPOINT`, но коллектора в
проекте нет → OTLP-ретраи в логах (нужен `OTEL_TRACES_EXPORTER=none` для
dev-деплоя). Evidence: `tasks/TASK-0184-dev-reseed.md`.

**TASK-0185 DONE 2026-11-07 — UI-логин: гонка после 200 от `/auth/login`**:
симптом — API отвечает 200, токены в localStorage, `/auth/me` 200, но SPA
остаётся на `/login`; прямой переход на `/` показывает дашборд. Причина:
`LoginPage` вызывает `navigate('/')` до ответа `/auth/me`, `AuthGuard`
видит `isAuthenticated=false` и возвращает на `/login`; `/login` не
редиректил аутентифицированную сессию. Фикс: `AuthContext.setTokens`
держит `isLoading=true` до загрузки пользователя; `LoginPage` редиректит на
`/` при `!isLoading && isAuthenticated`. Регрессия-тест red→green,
`AuthContext` 8/8, `tsc`/`oxlint` чисто. Evidence:
`tasks/TASK-0185-login-race.md`.

Current Task: **ПАЧКА SPEC-0028/0029 DONE 2026-11-04 — Auth rework +
identity layering (TASK-0168…0177, 10 задач) — MR !105 merged**:
default-deny реестр поверхностей + `web_auth`/`agent_auth` зависимости
(`AuthMiddleware`/`PUBLIC_PATHS` удалены; enumeration AC1 — все ручки
web+agent отвечают 401 без кредов), principal-binding в MCP
(`agent_id`/`answered_by`/`created_by_id` == принципал, spoofing →
`-32001`), обязательный TTL ключей + fail-closed scopes (новый ключ без
scopes → `[]`), RBAC **43 гейта** + 19 пар в seed, layering-пилот
(repositories + cache provider + SubjectState/AgentToken сервисы;
`get_current_user`/`get_current_agent`/кеш прав — на них), cross-context
чистка (AgentActivityService и др. — чужих моделей в identity/api нет),
boundary-контракт exact-set (mutation-tested), surface observability
(корреляция `web:`/`agent:` с санитизацией, span/metrics labels) +
двухслойный rate-limit **без path-хардкодов** (fail-open + threadpool).
Aspect-review (независимый read-only): вердикт «merge after fixing
highs» → **8/8 фиксов в ветке** (`510e958`, `f79eead`, `286b006`);
medium/low → **TASK-0178** (в очереди). Финальные гейты: **1565 passed,
coverage 91.40%**, ruff/format/mypy (119) чисто, boundary gate green.
Evidence: `tasks/TASK-0168…0178`; CHANGELOG [Unreleased] заполнен.
MR: **!105 merged** (feature/TASK-0168-api-surface-registry → develop).

**RELEASE 2026-11-06 — develop→main + GitHub publish: ВЕСЬ ЦИКЛ DONE**:
MR **!107** (develop→main) merged → main pipeline **#544 success**
(lint/test/build green); **бэкап stage-БД перед деплоем**:
`backups/postgres-stage_20261106_045726.dump` (pg_dump -Fc,
`pg_restore --list` = TOC 224 ✓) + offline `pgdata-stage_20261106_045612.tar.gz`
+ `redis-stage_20261106_045612.tar.gz` (pre-deploy alembic = **0017**);
`deploy:stage` (manual) **success** → verify: 5/5 контейнеров stage healthy,
alembic **0017 → 0023**, `/health` 200; `publish:github` **success**
(gitleaks: 467 commits, no leaks) → GitHub `main` = scrubbed
**`37aacdb7`** (public, pushed 02:46Z). Prerequisites закрыты владельцем:
masked CI-переменные `UPCP_SECRET_KEY` (deploy:dev retry → success) +
`GITHUB_PUB_TOKEN` (repo+workflow). **Инцидент**: настройка проекта
`remove_source_branch_after_merge: True` + source=develop у MR !107 →
GitLab **удалил develop** при мерже в main (повтор инцидента 2026-10-17) →
восстановлен `git push origin a8751703:refs/heads/develop`; впредь у
develop→main MR снимать «Delete source branch».
**Правило владельца**: `publish:github` push только ПОСЛЕ успешного
`deploy:stage` (первый экспорт 2026-11-06 ушёл до stage — оставлено по
решению владельца; правило действует со следующего релиза; зафиксировано
в memory `public-github-portfolio`).

**Инцидент 2026-11-06 — stage БД уничтожена деплоями (login 500) —
RESOLVED (restore), структурный фикс в очереди**: `./data/*` в
`docker-compose.stage.yml` резолвится в build-директорию CI-раннера
(mount `upcp-stage-db-1` = `/builds/MLCZrzL_C/0/.../data/postgres-stage`),
и деплой-джобы с `GIT_STRATEGY: clone` стирают её целиком:
`deploy:stage` (#544 job 4252, 03:01:39Z, трейс «Created fresh
repository») → `initdb` на пустом каталоге 03:01:45 (alembic схему
пересоздал с нуля, данных нет), затем `deploy:dev` (#547 job 4288,
03:29:26Z, тот же слот `concurrent-0`) → второй wipe → рестарт postgres
03:29:34 на пустом каталоге → **login 500** `relation "user_account"
does not exist` (03:39 попытка `admin@example.com` — этот адрес на
стейдже никогда не существовал; реальные аккаунты `test@test.com`,
`admin@upcp.dev`). **Restore**: `pg_restore` дампа
`backups/postgres-stage_20261106_045726.dump` (0017, 139 tasks, 2
projects, 2 users) → restart app → alembic **0017→0023**; redis
пересоздан (stale mount после wipe — `docker exec` падал; теперь mount
указал на repo-каталог `./data/redis-stage` — дивергенция до фикса);
app/redis healthy, login probe **401** (напрямую и через nginx).
**В очереди (решение владельца: отдельной задачей позже)**: вынести
`UPCP_DATA_POSTGRES`/`UPCP_DATA_REDIS` для deploy:stage/deploy:dev из
`/builds` в постоянный хост-каталог — пока не закрыто, каждый деплой
заново сотрёт данные stage (и dev).
**Проявление на dev 2026-11-06 (доказано)**: каждый джоб с checkout чистит
`/builds/.../data/*`; после гейт-чекаута 04:40 `upcp-dev-db-1` перезапустился
пустым (нет `user_account`/`alembic_version`), у redis удалён mount-каталог
(stale → unhealthy); `deploy:dev` (#552) пересоздал dev-стек → healthy, но
**на свежей пустой БД** — сиды TASK-0166 и аккаунты утеряны. Восстановление:
`/auth/setup` + `seed_*.py`/`verify_seed.py`, либо (предпочтительно) закрытие
самой очередной задачи — данные на постоянный хост-каталог. Stage после
04:13 (переезд данных в repo-каталог) от этих wipe не страдает.

**TASK-0180 DONE 2026-11-06 — контур наблюдаемости для stage (MR !109)**:
запрос владельца «Запусти контур наблюдаемости для стейджа» → 5 сервисов
(prometheus/grafana/loki/tempo/otel-collector) в `docker-compose.stage.yml`
под профилем `observability`, stage-порты **39093/33002/3102/3202/4321/4322**
(изолированы от dev/test, T4-гейт), `app` → `OTEL_EXPORTER_OTLP_ENDPOINT
=http://otel-collector:4317`, новый `observability/prometheus-stage.yml`
(скрейп `app:8080/metrics`, `environment: stage`, без pushgateway),
`opentelemetry-exporter-otlp-proto-grpc` в requirements, секция портов в
`.env.stage.example`. TDD: red `4 failed` → green `11 passed`; локально
**1578 passed / cov 91.44%**, ruff/format/mypy(119) чисто. **Live-верификация**:
targets up ×3, `up{job="upcp-app"}=1`, grafana `/api/health` + provisioned
datasources (admin_stage), loki/tempo `/ready` 200, collector ready, login
**401** (напрямую и через nginx), ноль ERROR-логов app. **Девиация**: трейсы
в Tempo оживут после следующего билда образа (пакета в образе нет —
console-fallback до этого). **Пойманная ловушка**: shell-наследие root
`.env` перебило дефолты (первый запуск — на dev-портах) → создан untracked
`.env.stage` + паттерн `env -u … --env-file .env.stage` (задокументировано
в docs/11 §Observability и observability-stack §8.1); данные stage-БД при
всех пересозданиях целы (0023/2/139). `.gitlab-ci.yml` не менялся;
profiled-контейнеры переживают deploy-style `up --remove-orphans`
(scratch-проверка). **Delivery**: MR **!109** (основной) + **!110**
(follow-up: aspect-review фиксы — env-precedence комментарий, volumes-pin в
T1, CHANGELOG-секция) → develop **#552 quality:gate success —
`RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0`, `quality gate exit: 0`**
(все джобы включая build + deploy:dev). Эпизод CI: #550 (после !109)
отменён по `interruptible` посреди гейта → leftover unhealthy redis в
`upcp-test-ci` → первый старт гейта в #552 упал на
`dependency failed to start` (инфра-стейт, не код) → after_script-очистка +
retry job → зелёный. Evidence: `tasks/TASK-0180-stage-observability.md`.

**TASK-0179 DONE 2026-11-04 — quality-gate fallout (MR !106 merged)**:
первый запуск hard-gate на коде пачки (develop **#536 RED** — MR-пайплайны
gate не запускают): 4 кластера. **authz ×2 + perf ×25**: фикстуры чеканили
agent-токены без scopes → fail-closed дефолт (FIX-1) → **403** на
`agent:mcp`/`agent:self` (**ровно TASK-0178 item 5** — locust
`_ensure_agent_token` со scopes `["agent:self","agent:workflow"]`); **fuzz ×9**: D2-семантика — auth как
route-dependency даёт 404/405/307 **до** auth на фантомных путях/методах
(старый middleware отвечал 401 pre-routing) → реальные пути в NO_AUTH_GET +
method-tricks как отказ `401|405` (никогда 2xx/5xx); **e2e_fe ×2 =
продуктовая регрессия D5** → решение владельца: split — **только**
GET claims/heartbeats/clarifications → web surface (`workflow_read_router`,
registry WEB), writes остаются agent-key-only (domain identity
`get_current_agent`/`claim.agent_id`; UI release/answer с JWT не работали и
до батча — follow-up). **D5 amendment** в SPEC-0028; пины: registry
(reads=web/writes=agent) + agent-surface (web JWT на чтениях → 404 ≠ 401
через production composition). Верификация: develop **#538 quality:gate
success — `RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0`, exit 0**
(+ build/deploy:dev green). Локальные гейты: **1568 passed, coverage
91.44%**, ruff/format/mypy clean. Evidence: `tasks/TASK-0179-quality-gate-fallout.md`.

**TASK-0167 (MR !104, этот merge) — Public GitHub export**:
GitLab source of truth → публикуется **только `main`** → CI-job
`publish:github` (needs build:backend/build:frontend, только main):
mirror-clone → детерминированный `git filter-repo --replace-text` →
gitleaks baseline-гейт → push в **https://github.com/DKovalchuk/upcp**
(история GitLab/локального репо не переписывается). В MR: scrub HEAD
(compose `${UPCP_SECRET_KEY:?hint}` вместо хардкода, `.env.stage`
untracked + example, redact протухших JWT) + 5 контракт-тестов; MIT +
README EN/RU; `scripts/export-public.sh` (shellcheck clean, toy-smoke
доказательства); `.github/workflows/ci.yml` (backend+frontend CI для
GitHub Actions-бейджа). Решение владельца 2026-11-04: мерж !104 →
develop→main релиз → publish:github. Prerequisites: masked CI-переменные
`UPCP_SECRET_KEY` + `GITHUB_PUB_TOKEN` (repo+**workflow** scope).
Evidence: `tasks/TASK-0167-public-github-export.md`.
Prev (TASK-0166): **TASK-0166 DONE 2026-10-31 — dev seed всех механизмов +
верификация компонентов**: dev-БД наполнена через API + SQL-бэкфил так,
что каждый механизм покрыт read-back'ом. Новые артефакты: `seed_common.py`
(пейсинг 90 req/min + 429-retry + auto-refresh), `seed_mechanisms.py`
(workflow-стейт-машина + negative-path контракт-гейт), `seed_backfill.sql`
(домены без write-API: membership/audit/git/deps/analytics-backdate/stale),
`verify_seed.py` (**56/56 PASS, exit 0**). Покрыто: 8 attention-секций
непустые, 11/11 lifecycle-статусов, notifications 21 в bucket `default`,
reaper tick `{"stale":1,"released":0}`, SSE keepalive, MCP `tools/list` 200,
browser-pass (логин → дашборд: колокольчик 21, Needs Attention, Active
Agents). **Попутно найден и починен TDD баг: невалидный переход статуса →
500** (InvalidTransition утекал из PATCH /tasks + 3 утечки в
task_workflow.py: release/blocking-clarification) → **422**;
red `assert 500 == 422` ×4 → green, полный прогон **1097 passed**,
ruff/mypy чисто; на живой dev доставлен docker cp (запечённый образ —
эфемерно до rebuild). Отклонение: фикс 500 — прод-код, вне исходного
Out of scope задачи (обоснование в файле задачи). Наблюдения (не чинилось):
нет write-API для audit_event/git-sync/task-dependency; bucket-mismatch
уведомлений (TASK-0164); reaper-дубли claim.stale событий;
`TaskService.complete` минует validate_transition. Evidence:
`tasks/TASK-0166-dev-mechanisms-seed.md`. Delivery: MR **!102 merged**
(`1ffa7e7`), post-merge **develop #523 quality:gate success** —
`RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0`, `quality gate exit: 0`
(job 4023).
Prev (TASK-0165): **TASK-0165 DONE 2026-10-31 — attention-e2e strict-mode (инцидент
schedule gate #515)**: `e2e_fe=1` в schedule-гейте (develop@185f1b8c) —
заголовок секции vs empty-state ловились case-insensitive substring'ом →
strict-violation при пустой секции (data-dependent флаки; чистый `exact`
сломал бы матч с count-badge). Фикс: card-scoped `attentionTitle()`
(`[data-slot=card] filter hasText` → `card-title` + `toContainText`) в
4 тестах + регресс-тест с принудительно пустыми секциями (canary пинит
ловушку). Evidence: `dashboard.spec.ts` **16/16 ×2**; MR !100 merged;
**develop #519 quality:gate success — `RCs: e2e=0 e2e_fe=0 chaos=0
security=0 perf=0`, exit 0** (job 3985) → инцидент #515 закрыт.
Prev (TASK-0160): **TASK-0160 DONE 2026-10-31 — doc/status sync batch (stale-задачи
M10/M11 + roadmap/versioning + TDD-гэпы)**: 11 pending-задач TASK-0077…0087
закрыты по пер-AC верификации против кода (4 параллельных read-only агента),
все 11 → DONE; гэпы доработаны red→green: HTTP-тесты evidence/review-round
lifecycle + submit-review transition (0078/0079/0080), кнопка Submit-for-review
+ bell-тесты (0082/0086), positive-тесты 4 секций attention + health-route
404 fix (0083/0087), HTTP+route-contract тесты нотификаций (закрыт
audit-finding T2) + фикс мёртвых путей perf-сценария/PRD (0085). Найдены и
исправлены баги: **verdict-эндпоинт 500** (int confidence vs str-аннотация)
и **health 404** для неизвестного проекта; submit-review теперь переводит
задачу → ready_for_review (201-контракт). Доки: ROADMAP (M16/M18/M19 → DONE,
After-M20 п.1-3 закрыты), VERSIONING (0.18.0/0.20.0 закрыты без бампа —
решение Дмитрия 2026-10-31), SPEC-0017 PUT→POST ×3, SPEC-0026 подтверждён
APPROVED. Evidence: backend **1089 passed**/ruff/mypy 114 чисто, frontend
**480/480**/tsc/oxlint чисто. Ветка `feature/TASK-0160-doc-status-sync` → MR.
Prev (TASK-0159): **TASK-0159 DONE 2026-10-25 — CI quality-gate repair (инцидент:
develop красный стабильно с #478)**: «стабильно не проходит quality gate» =
два независимых дефекта + класс xdist-резиду. (1) **security=1**:
`create_access_token` был детерминирован внутри секунды (payload без
случайного клейма; denylist sha256(raw) с TASK-0147 → logout-401 на «свежем»
токене) → фикс `jti: uuid4` + red→green тест с frozen-clock; **live baseline:
authz 55/55 failed=0, RUN_RC=0**. (2) **e2e_fe=1** (с #492, merge TASK-0108):
`BreadcrumbBar` брал первый uuid пути за project-id →
`GET /api/v1/projects/<agentId>` 404 на Agent Detail → фикс: project-id
только из `projects/<uuid>`; red→green, frontend vitest **467**/tsc/oxlint
чисто. (3) **backend:test #508**: **21 файл** с локальной `_db` без
drop-first (xdist делит движок; fe4835d чинил только conftest) → sweep
+1 строка ×21 + классовый контракт-тест → **CI-команда `-n auto` ×2: RC=0/0,
1047 passed**; mypy 114 чисто. Radar: `container:scan` = allow_failure
(trivy DB — внешняя сеть, на гейт не влияет). Ветка
`feature/TASK-0159-ci-quality-gate-repair` → MR; финальная верификация —
quality gate develop после merge (среда воспроизведения).
Prev (Этап 4 / TASK-0156): **Этап 4 ЗАКРЫТ — TASK-0156 DONE 2026-10-25 (bootstrap
port-var modernization)**: все **14** легаси-вхождений в шаблонах
скрафтолдера → канонический `UPCP_PORT_*` (docs/11 ×5, .env.example ×5,
docker-compose ×4: backend/db/prometheus/grafana), дефолты портов и
генерация не менялись. Контракт-тест `backend/tests/test_bootstrap_scaffold.py`
(imпорт `bootstrap_upcp` безопасен): red **3 failed** → **green 3 passed**;
grep-легаси по скрафтолдеру = 0. Тест сам поймал 14-й случай, пропущенный
первичным grep-инвентарём (обрезка `head`) — ловушка отработала. Отклонение:
`UPCP_FRONTEND_DEV_PORT` → `UPCP_PORT_FRONTEND_DEV` (не `..._FRONTEND` —
корневой = nginx:3071, scaffold = vite-dev:35173, слияние семантик
вводило бы в заблуждение; префикс-контракт соблюдён). Полные гейты:
backend **1026 passed**, ruff (backend + сам скрафтолдер) clean,
mypy clean (114 файлов). Ветка `feature/TASK-0156-bootstrap-port-vars` → MR.
**Итог Этапа 4: все4 хвоста закрыты — B-matrix (TASK-0154) ✅, engine dedup
(TASK-0112) ✅, `as any` hygiene (TASK-0155) ✅, bootstrap port-var
(TASK-0156) ✅. Дальше: backlog §8 закрыт (TASK-0157 + TASK-0158).**
Queued (2026-10-31): ~~**Incident 2026-10-31** — schedule quality gate **#515**
(develop@185f1b8c) `e2e_fe=1`: attention-e2e strict-mode (заголовок vs
empty-state, data-dependent флаки) → **TASK-0165**~~ — **закрыт 2026-10-31**
(develop #519 gate success, e2e_fe=0);
**Auth/layering batch (SPEC-0028 + SPEC-0029) — ВСЁ DONE 2026-11-04,
MR !105:** ~~TASK-0168 (реестр поверхностей), TASK-0169 (web_auth +
enumeration + миграция харнесса), TASK-0170 (agent surface + TTL/scopes +
retirement AuthMiddleware), TASK-0171 (MCP principal binding),
TASK-0172 (RBAC 43 гейта), TASK-0173 (surface observability + rate без
хардкодов), TASK-0174 (layering foundation), TASK-0175 (unification),
TASK-0176 (cross-context cleanup), TASK-0177 (boundary contract)~~ —
все 10 закрыты с evidence (red→green + per-task multi-factor);
aspect-review пачки → 8 фиксов в ветке. **В очереди: TASK-0178**
(follow-ups: сканер `db.query` на весь identity, denylist → cache
provider, RBAC subject → сервис, MCP tools → threadpool, locust
scopes-fix); **CI data-path fix (инцидент 2026-11-06, stage wipe)** —
вынести `UPCP_DATA_POSTGRES`/`UPCP_DATA_REDIS` deploy-jobs из `/builds`
(build-директория раннера) в постоянный хост-каталог + перенос текущих
данных; до закрытия каждый деплой стирает stage/dev-данные.
**TASK-0161** (e2e coverage audit + gap closure),
**TASK-0162** (deployment guide), **TASK-0163** (performance baselines),
**TASK-0164** (notifications API contract: user_id bucket + envelope —
auth-sensitive, эскалация до фикса); **TASK-0166 follow-ups** (наблюдения
2026-10-31): write-API для audit_event (фронтовый POST /audit-events мёртв —
Recent Activity только через SQL), HTTP-роут для git sync-веток/коммитов,
эндпоинт task_dependency CRUD, `TaskService.complete` минует
validate_transition (done из любого статуса), reaper-дубли claim.stale
событий на каждом тике; follow-ups: FK-500 на unknown
parent-task в `POST .../review-rounds|evidence` (404 не проверяется),
TaskDetailSheet legacy status-Select (`in-progress`/`review` против
underscore-словаря), bare-`pytest` ломает сбор bootstrap-теста (CI-форма
`.venv/bin/python -m pytest` рабочая — см. TASK-0161).
Blockers: none
Roadmap: See `ROADMAP_UNIFIED.md` (M16-M20) + SPEC-0025/0026 for current batch
Specs: SPEC-0024 (Test Environment — Comprehensive Quality Gate), SPEC-0025 (Dashboard Redesign, APPROVED), SPEC-0026 (Universal Filtering, **APPROVED 2026-10-24**), SPEC-0027 (Security Findings Closure, **ЗАКРЫТ 2026-10-24** — TASK-0145/0146/0147/0148, findings 1-5), SPEC-0028 (AuthN/AuthZ rework: Web API vs Agent API, **ЗАКРЫТ 2026-11-04** — TASK-0168…0173 все DONE, MR !105), SPEC-0029 (Identity layering: services → repository + cache provider, **ЗАКРЫТ 2026-11-04** — TASK-0174-0177 все DONE, MR !105; AC1 amended после aspect-review)

## Status-аудит 2026-10-24 (Этап 0, evidence-based)

Сверка AC задач против реального кода + тесты. Локально: targeted pytest
**130 passed**, targeted vitest **29 passed**, `tsc --noEmit` clean, lint
0 errors; CI 465-469 green.

| Task | Статус | Итог |
|------|--------|------|
| TASK-0097 (S16.4 polish) | ✅ DONE | MR смержен, хелперы есть; hygiene `as any` **закрыт TASK-0155 (2026-10-25): 90 → 0**, enforcement-бюджет, prod-эскейпы ×4 задокументированы |
| TASK-0100 (M16 trigger) | ✅ DONE | 8 event types, event bus, 10 тестов |
| TASK-0101 (M16 channels) | ✅ DONE | откл.: миграция 0020 вместо AC «0019» |
| TASK-0102 (M16 analytics svc) | ✅ DONE | закрыт 2026-10-25: пагинация `/analytics/agents/overview` (limit/offset/total) + API-слой 6 тестов (AC 6+5 → 6+6) |
| TASK-0103 (M16 analytics UI) | ✅ DONE | закрыт 2026-10-25: nav-item `/analytics` (NAV_GROUPS + палитра) + 11 frontend-тестов (red 3/19 → green 22/22, сьют 457/457) |
| TASK-0108 (M18 a11y) | ✅ DONE | закрыт 2026-10-25: name-resolution (useProject, red→green), keyboard/ARIA-тесты +8, nested-button fix; AC SavedViews → removed |
| TASK-0109 (M18 settings) | ✅ DONE | закрыт 2026-10-25: PATCH channel endpoint (200/404/422) + edit-диалог, evidence-чеклист заполнен (1014 backend / 446 frontend); follow-up: create() 500 на invalid config |
| TASK-0110 (M18 notification UX) | ✅ DONE | все AC: фильтры, mark-all, empty state, navigate, 8 тестов |
| TASK-0111 (M18 project dashboard) | ✅ DONE | все компоненты + 9 тестов |
| TASK-0112 (M19 test infra) | ✅ DONE | закрыт 2026-10-25: enforcement-тест (red 17 → green), 17 файлов мигрировано, conftest `db_session` drop+create, fix(quality) upload→404; сьют 1023 |
| TASK-0113 (M19 service tests) | ✅ DONE | 95 тестов 4 файлов; minor-откл. по фикстуре (общий engine) |
| TASK-0114 (M19 event bus) | ✅ DONE | 8 publish-точек, подписки, тесты |

**Ключевая находка:** M16 (S18.1-S18.4) и M18 (S20.1-S20.4) реализованы в
коде значительно глубже, чем отражал roadmap (он обновлён). Реально
закрыто: M16 2/4 + 2 частично, M18 2/4 + 2 частично, M19 2/3 + 1 частично.

**Новые gaps → в очереди:** ~~analytics nav-item + тесты (0103)~~ —
закрыты TASK-0103 (2026-10-25, все M16-gaps аудита закрыты);
~~channel edit API + evidence (0109)~~ — закрыты TASK-0109 (2026-10-25);
~~breadcrumb name-resolution + keyboard
тесты + судьба SavedViews AC (0108)~~ — закрыты TASK-0108 (2026-10-25);
~~engine dedup разбор (0112)~~ — закрыт TASK-0112 (2026-10-25, все
PARTIAL-задачи аудита по M16/M18 закрыты);
~~`as any` hygiene (0097)~~ — закрыт TASK-0155 (2026-10-25: 90 → 0,
enforcement-бюджет; prod ×4 документированы).

## Current Work (2026-10-17)

**Incident 2026-10-17 — dev/stage backend crash-loop (~10h) — RESOLVED:**
`alembic upgrade head` on container start failed on `DuplicateTable:
ix_task_feature_id`. Root causes: migration **0019** recreated 17 indexes
already created by 0008 (could never pass on any real DB — stage/test stuck
at `0017`); migration **0023** re-added columns from 0021 (would fail next).
Latent since August, exposed by the TASK-0136 deploy fix (MR !56) which made
compose run the freshly built image. Masked twice: the old deploy health loop
fell through to "complete", and jobs run on `network_mode=gitlab-local_default`
so host-loopback `wget localhost:38081` was never reachable from a job.
**Fixed via MR !60 (hotfix):** 0019/0023 made idempotent (red→green: empty-DB
full chain 24 upgrades → `0023 (head)`), deploy health checks now fail the job
(`exit 1` + compose logs), new `backend:migrations` CI job runs
`alembic upgrade head` on a fresh postgres:16 in the test stage.
**Fixed via MR !62:** health probe moved inside the app container
(`docker compose exec app`, 40×3s budget). **MR !61** added TASK-0128 Parts
C/D/E. Post-merge: stage healthy (`alembic 0023`, `RestartCount=0`, host 200).

**Merged 2026-10-17:** MR **!60** `hotfix/migrations-idempotent`
(`4a0e647`), MR **!61** `feature/TASK-0128-parts-cde` (`fd5a709`),
MR **!62** `fix/deploy-health-probe` (`ee3c45e`) — all pipelines green.

**Closed 2026-10-17 — TASK-0128 Parts C/D/E:** Part C e2e
(`dashboard-redesign.spec.ts`, 15 tests: 5-row visual+console-errors, KPI
drill-down, donut, attention/View-all, selector URL scoping, responsive
1440/768/375, mocked SSE critical event, dark mode, load <3s), Part D a11y
(+8 D1-D8 tests, aria-labels on KPI/donut), Part E security
(`test_dashboard_security.py`, 32 tests: 401s, SQLi, XSS JSON boundary,
rate-limit 429, CORS — no production gaps). Evidence: new specs 30/30 green;
full e2e vs baseline identical per-file failures (104→102, all pre-existing
mock rot) — no regressions; backend 944 passed; frontend 336/336.
TASK-0128 status → **PARTIAL**: A/B matrix rows (A5 velocity negative/boundary,
A8/A9 portfolio, part of B) remain untested.

### Prior session (2026-10-16) — see task files for detail

**Merged:** MR **!56** `feature/sprint7-polish` (sprint stack + dashboard AC
closure TASK-0120-0127 + CI tag mismatch fix + retention TASK-0136 + SPEC-0024
Phase 1 + npm lock fix; `develop` had been deleted server-side and was
restored first at `d73868e`). MR **!57** TASK-0119 port externalization
(`f79ca77`). MR **!58** docs sync (`126f37f`). MR **!59** version bump 0.22.0
(`3fcae74`, M20 ✅ — S22.1-S22.5 all closed).

**Known discrepancies (to sync):**
- SPEC-0024 Phase 2 ✅ DONE (2026-10-18, TASK-0140 — suite first-ever run, reports/baselines); Phase 3 ✅ (TASK-0141), Phase 4 ✅ (TASK-0142), Phase 5 ✅ (TASK-0143 — hard-гейт в CI).
- ~~Дубль файла TASK-0116~~ — resolved: помечен DUPLICATE (канонический `...-evidence.md`, DONE).

**Queued:**
- ~~TASK-0128 A/B matrix rows~~ — closed 2026-10-17 (see below, branch `feature/TASK-0128-parts-ab`).
- ~~Pre-existing e2e debt~~ — closed 2026-10-17 (TASK-0138): full `frontend/e2e` suite **153 passed / 0 failed** (was 102 failed). Root causes: mock catch-all registered LIFO-shadowing specific mocks, stale route shapes/selectors vs dashboard redesign+filtering, `networkidle` never settles with SSE, live-backend rate limiter 429, non-idempotent create data. 5 deleted tests = removed UI feature (verdict accept/reject buttons) + 1 vacuous stub, justified in TASK-0138.
- ~~Product bug: public pages 401-redirect~~ — closed 2026-10-17 (TASK-0139): background notification infra gated on auth — `NotificationBell` unread-count query `enabled: isAuthenticated`, `useSSE` effect connects only when authenticated (aborts on logout). TDD red→green: root e2e `/setup` regression test, 2 vitest gating tests. Workaround mocks removed from frontend `auth.spec.ts` (heading guards kept). Evidence: root e2e 22/22, frontend e2e 153/153, vitest 433/433, lint/tsc clean. Note: live-stack runs require `docker compose --env-file .env.dev build frontend && up -d frontend` first — `upcp-frontend-1` serves a baked `dist/` (see project memory).
- ~~Root `tests/e2e` suite re-run~~ — closed 2026-10-17: **21 passed / 0 failed** against the live dev stack (3 failures were `waitForLoadState('networkidle')` never settling with SSE open — same root cause fixed in `frontend/e2e/comprehensive-ui.spec.ts`; replaced with `'load'` in `tests/e2e/navigation.spec.ts`).
- ~~SPEC-0024 Phase 5~~ — **закрыт 2026-10-18 (TASK-0143, MR !71–!77)**: quality-gate в CI как hard gate (`allow_failure: false`) после зелёных наблюдений develop ×2 (jobs 3330/3371) + schedule-full ×1 (job 3345); schedule id 1 (03:00 MSK nightly); aggregate reporter + environments/gates docs. Все 4 фикс-раунда (!72–!75) сняли 11 wiring-багов (runner bind-mounts, hostname-vs-name connect, empty-state e2e, chaos URL env ×2, psycopg, timing budget, agent commit-race, env-pollution/collision готчей — в docs §6). Фазы SPEC-0024: **1-5 все ✅**.
- **SPEC-0027 (создан 2026-10-24, APPROVED) — ЗАКРЫТ 2026-10-24**:
  finding 1 **закрыт** (TASK-0145: RBAC-гейты), finding 2 **закрыт**
  (TASK-0146: user-existence в middleware), finding 3 **закрыт**
  (TASK-0147: logout denylist), findings 4-5 **закрыты** (TASK-0148:
  revoke-all refresh при смене пароля, рерайт auth-rbac EN+RU,
  `/mcp/health` из PUBLIC_PATHS); live authz **0 xfail** — 55 passed /
  1 skipped. Вне спеки, backlog §8:
  ~~ZAP authenticated baseline (скрипты image без `-H`)~~ — **закрыт
  TASK-0157 (2026-10-25)**; ~~security results → Grafana~~ — **закрыт
  TASK-0158 (2026-10-25)** — backlog §8 закрыт полностью.
- ~~From TASK-0140 findings: `dashboard/stats` perf task (standalone 1.06–1.33s @394 projects, 117/119 load timeouts, per-project aggregation suspect); 50-user throughput investigation (5.1 req/s, p50 1.1s — anyio threadpool saturation suspect); loki OTLP receiver for 3.4.2 (collector→loki:4317 refused; top-level `otlp:` invalid — reverted); grafana `dashboards/production` missing-dir walk + admin password doc mismatch (`admin_change_me` volume-init vs `.env.test` `admin_test`); Lighthouse frontend perf absent from scaffold.~~ — **все5 закрыты TASK-0149…0153 (2026-10-24/25)**: set-based health (suite 996), throughput 46.7 rps/SLO 2154/2154, `otlphttp/loki` `/otlp`, grafana dirs+precedence, Lighthouse `make lighthouse` budget 0.8; evidence в файлах задач.
- ~~`bootstrap_upcp.py` scaffold port-var modernization (legacy `UPCP_HTTP_PORT`-style names)~~ — **закрыт TASK-0156 (2026-10-25)**: 14 → 0 легаси, контракт-тест green.

**Merged:** MR **!56** `feature/sprint7-polish` → `develop` merged 2026-10-16
(merge commit `96b80ae`, pipeline green). Note: `develop` branch had been
deleted server-side and was restored first at its last known SHA `d73868e`.

**Branch:** `feature/sprint7-polish` — merged; 20 commits включая 5 коммитов
закрытия (dashboard AC, CI/CD fix, docs sync, SPEC-0024 Phase 1, lock fix):

| Batch | Scope | Status |
|-------|-------|--------|
| Dashboard Sprints 1-4 | SPEC-0025 S25.1-S25.8: KPI drill-down, donut, velocity, clickable attention, portfolio table, project selector, SSE activity, responsive + fix | ✅ merged |
| Filtering | SPEC-0026: backend filters + shared FilterBar/URL-sync, StructurePage, AgentCenter fix | ✅ merged (SPEC-0026 APPROVED 2026-10-24, файл синхронизирован TASK-0160; TASK-0129-0135 не создавались — работа шла в !56) |
| Sprint 5 | Core UX: task editing + password change | ✅ merged |
| Sprint 6 | Git-links wiring in TaskDetailSheet | ✅ merged |
| Sprint 7 | Quality tab CRUD + dead code cleanup | ✅ merged |
| Closure batch | TASK-0120-0127 AC gaps, test regressions, CI/CD fix, SPEC-0024 Phase 1, npm lock fix | ✅ merged (MR !56) |

**In progress:** none — next: pick from Queued.

**Known discrepancies (to sync):**
- SPEC-0024 Phase 2 ✅ (TASK-0140), Phase 3 ✅ (TASK-0141), Phase 4 ✅ (TASK-0142), Phase 5 ✅ (TASK-0143) — Phase 1 files в develop после MR !56.
- ~~Дубль файла TASK-0116~~ — resolved 2026-10-16: `TASK-0116-m20-s22-2-file-uploads.md` помечен DUPLICATE (канонический файл — `...-evidence.md`, DONE).

**Closed 2026-10-16 — dashboard tasks TASK-0120…0127 (SPEC-0025):** all 8
tasks DONE after AC gap closure — status-filtered KPI drill-down, donut/velocity
sector click-through, "View all →" in attention, PortfolioTable (Status column,
row click, Show more >5), attention scoping by `?project_id` (backend endpoint
now accepts it), sticky project selector (fixed `main { overflow-x-hidden }`
silently breaking descendant sticky). Deviations recorded in task files:
single-select status filter (no comma-multi), no `week`/`since` params (not
consumed by delivery), portfolio done/total + server-side status not in schema.
Evidence: frontend 47 files / **336/336 tests pass** (34 regressions from
filter/sprint commits fixed in test mocks — verified against develop baseline),
backend 31 dashboard+attention tests pass, ruff/mypy/tsc/lint clean.
TASK-0128 marked **PARTIAL** — unit levels green, Parts C/D/E (e2e, a11y,
security) + dark-mode/responsive visual checks remain.

**Closed 2026-10-16 — CI deploy tag mismatch:** compose referenced port-less
`registry.gitlab.local/...:stage` (stale 2-month local images) while CI's
`upcp-*-stage` aliases were unread — deploys silently served old images. Fixed:
per-branch `FLOAT_TAG` (`:dev` on develop, `:stage` on main — main no longer
overwrites `:dev`), compose images parametrized via `UPCP_BACKEND_IMAGE` /
`UPCP_FRONTEND_IMAGE` (default `:5050/...:stage` for manual runs), deploy jobs
export the exact pulled tag, dead aliases removed. Evidence: CI lint
`valid: true`, `docker compose config` resolves expected refs, docs updated
(`docs/ops/docker-compose.md`, `docs/ops/ci-retention.md`).

**Done 2026-10-16 — CI retention (TASK-0136, variant A):** registry expiration
policy enabled (keep_n=10, SHA-only, dev/stage/latest protected; older_than=null —
OCI-index tags have no created_at), registry tags 81/58 → 11/11, build jobs now
drop local SHA tags + prune dangling after push, manual `maintenance:cleanup` job
added (lint valid), one-time host cleanup: 44 orphaned runner cache volumes
(18.84→11.43GB) + dead stage aliases removed, online GC confirmed automatic.
Docs: `docs/ops/ci-retention.md`.

**Known CI findings:** deploy tag mismatch и коллизия `:dev` исправлены
2026-10-16 (см. выше «Closed 2026-10-16 — CI deploy tag mismatch»).
Дополнительно в MR !56: `frontend/package-lock.json` синхронизирован с
recharts-деревом (npm ci в CI падал на рассинхроне lock-файла).

**Closed 2026-10-17 — TASK-0119 port externalization (S22.5):** all 14 AC
verified against real files. Gaps closed this session: `docker-compose.yml`
legacy vars (`UPCP_HTTP_PORT`/`UPCP_REDIS_PORT`/`UPCP_PROMETHEUS_PORT`/
`UPCP_GRAFANA_PORT`) renamed → `UPCP_PORT_*`; `docker-compose.stage.yml`
hardcoded redis `36382` + backend `38081` → `${UPCP_PORT_*:-default}`;
`.env.example` + local `.env` renamed to match. Evidence:
`docker compose --env-file .env.{dev,test,stage} config` resolves expected
ports for all three envs; backend 912 passed, frontend 336/336, tsc clean.
Follow-up: `bootstrap_upcp.py` scaffold templates still use legacy names
(internally consistent — separate modernization task).

**Merged 2026-10-17:** MR **!57** `feature/TASK-0119-port-externalization` →
`develop` (merge commit `f79ca77`, pipeline success).

**Queued:**
- ~~Version bump~~ — done 2026-10-17: **0.22.0** (M20 ✅).
- ~~Component-gap follow-ups from B-matrix blocked rows (6)~~ — **закрыты
  TASK-0154 (2026-10-25)**: B3.5 health clamp, B6.4 donut rounding,
  B12.7/B13.7 `tasks_done/tasks_total` (type+backend+render),
  B18.10 agent nav, B19.7 progress cap, B15.3/B15.4 ProjectSelector
  fallback-to-All; evidence в TASK-0154 (red 9FE+2BE → green,
  сьюты 464/464 + 1022).
- SPEC-0024 Phase 5 (integration → CI) — TASK-0143; Phases 2 ✅ (TASK-0140), 3 ✅ (TASK-0141), 4 ✅ (TASK-0142) закрыты. TASK-0140 finding follow-ups (stats perf, throughput, loki OTLP, grafana docs, Lighthouse) — **все закрыты TASK-0149…0153 (2026-10-24/25)**.
- ~~`bootstrap_upcp.py` scaffold port-var modernization (legacy `UPCP_HTTP_PORT`-style names)~~ — **закрыт TASK-0156 (2026-10-25)**.

## M17 Summary — Security & Stability

All 4 sprints completed and merged:

| Sprint | TASK | Focus | Status |
|--------|------|-------|--------|
| S19.1 | TASK-0104 | Critical bug fixes (5 frontend bugs) | ✅ Done |
| S19.2 | TASK-0105 | Security hardening (MCP auth, LLM, CSP, ownership, env flags) | ✅ Done |
| S19.3 | TASK-0106 | Database hardening (17 indexes, 26 ondelete, N+1 fix) | ✅ Done |
| S19.4 | TASK-0107 | Architecture cleanup (logging, dead code, inbox, lifespan, target) | ✅ Done |

**Evidence:** 732 tests pass, ruff + mypy clean, all pipelines green

## Test Environment — Comprehensive Quality Gate (SPEC-0024)

Three pillars: **Performance**, **Chaos Engineering**, **Security Testing**.

### Phase 1: Foundation ✅ Complete (2026-08-18)

| Component | Status | Files |
|-----------|--------|-------|
| docker-compose.test.yml | ✅ Expanded | Redis, Locust (master+workers), ZAP, Kali, seeder, observability stack |
| .env.test | ✅ Updated | 14 ports: core + perf + security + observability |
| Metrics middleware | ✅ Created | `backend/app/shared/metrics.py`, `metrics_middleware.py` |
| /metrics endpoint | ✅ Added | `backend/app/main.py` |
| Prometheus config | ✅ Created | `observability/prometheus-test.yml` |
| Loki config | ✅ Created | `observability/loki-config.yaml` |
| Tempo config | ✅ Created | `observability/tempo-config.yaml` |
| OTel Collector config | ✅ Created | `observability/otel-collector-config.yaml` |
| Grafana provisioning | ✅ Created | datasources + dashboards provisioning |
| Grafana dashboard | ✅ Created | `test/overview.json` — request rate, latency, errors, DB pool |
| Test data seeder | ✅ Created | `tests/infrastructure/seeder.py` — small/medium/large profiles |
| Locust mixed scenario | ✅ Created | `tests/performance/locustfiles/scenario_mixed.py` |
| Locust base class | ✅ Created | `tests/performance/locustfiles/common.py` — UPCPBaseUser |
| SPEC-0024 | ✅ Created | Full spec in `specs/SPEC-0024-test-environment.md` |

**Verification:** ruff clean, mypy clean, docker-compose valid, 16 existing tests pass.

### Test Environment Ports

| Service | Port | Purpose |
|---------|------|---------|
| Frontend | 3071 | Nginx → frontend |
| Backend API | 38082 | FastAPI + /metrics |
| PostgreSQL | 35434 | Database |
| Redis | 36383 | Cache/rate-limit |
| Locust | 38089 | Load testing UI |
| OWASP ZAP | 38090 | DAST security |
| Kali | 38091 | Pentest agent |
| Prometheus | 39091 | Metrics |
| Grafana | 33001 | Dashboards (8 total) |
| Loki | 3101 | Logs |
| Tempo | 3201 | Traces |
| OTel Collector | 4319/4320 | Telemetry |

### Phase Roadmap

| Phase | Scope | Status |
|-------|-------|--------|
| Phase 1: Foundation | docker-compose, metrics, seeder, basic Locust | ✅ Done |
| Phase 2: Performance | All Locust scenarios, concurrency, SLI/SLO, analyzer | ✅ Done (TASK-0140) |
| Phase 3: Chaos | Docker chaos scripts, assertions, cascade failures | ✅ Done (TASK-0141) |
| Phase 4: Security | SAST, DAST, API fuzzing, auth tests, Kali pentest agent | ✅ Done (TASK-0142) |
| Phase 5: Integration | Aggregate reporter, CI/CD, Makefile targets, docs | ✅ Done (TASK-0143) |

## UPCP v2 Project (Stage)

**Project ID:** d9313eae-7e0b-4060-85ca-2e5591faefd2
**Stage URL:** http://localhost:3070
**API:** http://localhost:38081

### Population Summary

| Entity | Count | Status |
|--------|-------|--------|
| Project | 1 | active |
| Components | 13 | all active |
| Modules | 81 | all active |
| Features | 26 | all active |
| Tasks | 56 | 34 done, 42 backlog |
| DoD Items | 105 | per done task |
| Acceptance Criteria | 33 | per done task |

### Overall Completion: **44.7%** (34/76 tasks done)

### Component Completion

| Component | Done | Total | % |
|-----------|------|-------|---|
| Auth Pages & Dashboard | 3 | 3 | 100% |
| Board View & Task Detail | 2 | 2 | 100% |
| MCP Server & REST API | 3 | 3 | 100% |
| Project Views | 2 | 2 | 100% |
| Settings & Accessibility | 2 | 2 | 100% |
| Task Claim & Heartbeat | 3 | 3 | 100% |
| Clarification Flow | 2 | 2 | 100% |
| Evidence Attachment & Verification | 2 | 2 | 100% |
| Review Rounds | 2 | 2 | 100% |
| User Registration & Login | 7 | 14 | 50% |
| RBAC & Authorization | 3 | 6 | 50% |
| Agent CRUD & Tokens | 2 | 4 | 50% |
| Redis Integration & Rate Limiting | 2 | 4 | 50% |
| Secret Management | 2 | 4 | 50% |
| Structured Logging & Metrics | 2 | 4 | 50% |
| Reports & Analytics | 0 | 2 | 0% |
| Notification System | 0 | 1 | 0% |
| Notification Channels | 0 | 2 | 0% |

## Sprint History (M15)

- [x] S17.1 (done) — Backend gaps: clarification REST, stale reaper, inbox events, lifecycle enforcement, agent metrics, agent detail endpoints
- [x] S17.2 (done, !35) — Agent Center page + Agent Detail page with metrics, claims, activity, clarifications
- [x] S17.3 (done, !36) — TaskDetailSheet dedicated tabs: Clarifications, Evidence, Reviews
- [x] S17.4 (done, !37) — Evidence/Review UI, Playwright E2E (23 tests), bugfixes

## Sprint History (M14)

- [x] S16.1 (done) — Performance: bundle, staleTime, BoardView. A11y: aria, touch targets
- [x] S16.2 (done) — Performance: lazy mount, dnd-kit, responsive. UX: password toggle, search, CommandPalette
- [x] S16.3 (done, !30) — Tests: ProjectList, TopBar, AppShell, AuthContext, api/client, e2e integration
- [x] S16.4 (done, !31) — Polish: transitions, micro-interactions. Test cleanup: 32→0 `as any`, shared helpers

## Stage Deployment

- **MR !15**: develop → main merged (2026-07-30)
- **Stage**: deployed and healthy (ports from `.env.stage`)
- **Backend**: healthy, DB + Redis connected
- **Fixes**: Redis port conflict resolved, hardcoded UPCP_SECRET_KEY

## Roadmap

```
0.17.0 ✅ → 0.18.0 ✅ → 0.19.0 ✅ → 0.20.0 ✅ → 0.21.0 ✅ → 0.22.0 ✅ → ...
   M15         M16        M17         M18         M19         M20
```

See `ROADMAP_UNIFIED.md` for full plan with sprint breakdown.

### M16: 0.18.0 — Notifications & Reporting ✅ DONE (gaps закрыты 2026-10-25)
### M17: 0.19.0 — Security & Stability ✅ DONE
### M18: 0.20.0 — UX Polish, Accessibility & Settings ✅ DONE (gaps закрыты 2026-10-25, SPEC-0021)
### M19: 0.21.0 — Test Quality & Architecture ✅ DONE
### M20: 0.22.0 — Extended Features ✅ DONE (S22.1-S22.5 закрыты 2026-10-17)

### Comprehensive Audit (2026-08-12)

Full audit across all dimensions. See `AUDIT_M16_COMPREHENSIVE.md`.

**Scorecard:** 6.5/10
- Stability: 7/10 | Reliability: 7/10 | Code Quality: 6/10
- UX: 6/10 | Architecture: 7/10 | Completeness: 6/10

**Key findings:** 2 Critical, 14 High, 28 Medium, 16 Low
- Critical: query string bug, MCP auth bypass
- High: LLM stubs, broken Project Settings route, TopBar no-ops, missing indexes
- All findings mapped to M17-M20 tasks

## S15.1 Progress (Complete)

- [x] TASK-0091: S15.1 Quick Wins (2.4, 2.8, 2.10, 3.2, 3.4, 3.5)

### S15.1 Summary

**Backend:**
- PATCH endpoint for git providers (`/git-providers/{provider_id}`)
- `GitProviderUpdate` schema with optional fields
- `update_provider()` service method with partial update support
- OpenAPI documentation: summary + description on all 12 routers
- OpenAPI tags with descriptions in `main.py`
- 5 new PATCH endpoint tests (all passing)

**Frontend:**
- Settings page with theme toggle, API info, and about section
- `useProjectId` deduplication: 6 components refactored to use hook
- CommandPalette cleanup: removed inline projectId extraction
- Dead code removal: HealthScore, PageHeader, unused type definitions, stale assets
- **Delivery bug fixes (MR !17):**
  - Task counter: always fetch tasks regardless of expanded state
  - Drag-and-drop: explicit queryClient.invalidateQueries for all feature task queries after mutation; prevent onClick during drag
  - Feature status badge: compute from actual task statuses (done/in-progress/review) instead of stored API value
- TypeScript: 0 errors

**Verification:**
- Backend: 615/615 tests passed
- Frontend: 161/161 tests passed
- Ruff: All checks passed
- Mypy: 0 errors
- TypeScript: 0 errors

**Files Changed:** 34 files (722 insertions, 258 deletions)

## S15.2 Progress (Complete)

- [x] TASK-0092: S15.2 Backend N+1/Eager Loading/Pagination + Frontend api.ts Split (2.1, 2.2, 2.3, 3.1)

### S15.2 Summary

**Backend:**
- PortfolioService: batch queries (41→10 queries, 75% reduction)
- AttentionDashboardService: new `get_projects_health_batch()` method for batch health calculation
- Quality endpoints: added PaginationParams to AC, DoD, evidence, review-rounds list APIs
- Service methods return `(items, total)` tuples for pagination support
- MCP tools updated for new return type

**Frontend:**
- Split api.ts (600+ lines) into 10 domain modules:
  - `api/client.ts` — Core API client
  - `api/projects.ts`, `api/components.ts`, `api/modules.ts` — Structure CRUD
  - `api/features.ts`, `api/tasks.ts` — Delivery CRUD + agent workflow
  - `api/quality.ts` — AC, DoD, Evidence, Review
  - `api/dashboard.ts` — Dashboard, Stats, Notifications
  - `api/git.ts` — Git providers, branches, commits
  - `api/index.ts` — Re-exports all
- Backward-compatible re-exports via original api.ts

**Tests:**
- 17 new tests (N+1 query count, batch health, pagination)
- Backend: 632/632 tests passed
- Frontend: 161/161 tests passed
- Ruff: All checks passed
- Mypy: 0 errors
- TypeScript: 0 errors

**Files Changed:** 22 files (1553 insertions, 849 deletions)
**MR:** !18

## M11 Progress (Complete)

- [x] TASK-0083: Attention Dashboard API
- [x] TASK-0084: Attention Dashboard Frontend
- [x] TASK-0085: Notification Model & API
- [x] TASK-0086: Notification Frontend
- [x] TASK-0087: Project Health & Portfolio API
- [x] TASK-0088: Project Drill-down UX

### M11 Summary

**Backend:**
- AttentionDashboardService: 9 sections (needs_review, open_questions, blocked_tasks, stale_claims, failed_dod, rejected_tasks, agent_verdicts_waiting, low_health_projects, recent_activity)
- Project health score calculation (weighted formula)
- PortfolioService: aggregate stats across all projects
- Notification model + migration 0016
- NotificationService: create, list, mark_read, mark_all_read, unread_count
- API: /dashboard/attention, /projects/{id}/health, /portfolio/overview, /notifications CRUD

**Frontend:**
- Attention Dashboard: 7 sections with real data from API, auto-refresh 30s
- Notification Bell: unread count badge, dropdown with mark-as-read
- Saved Views: localStorage-backed filter persistence
- Keyboard Navigation: j/k, Enter, Esc, [/]
- TypeScript compiles, 140+ tests passing

## M10 Progress (Complete)

- [x] TASK-0077: Evidence + ReviewRound + ReviewFinding models + migration
- [x] TASK-0078: Evidence service + API endpoints
- [x] TASK-0079: Review service + API endpoints
- [x] TASK-0080: Submit-for-review gate
- [x] TASK-0081: MCP tools for evidence & review
- [x] TASK-0082: Evidence & review frontend (types + API functions)

### M10 Summary

**Backend:**
- Models: Evidence, ReviewRound, ReviewFinding with state machines
- DoDItem.required_evidence_type for evidence-gated quality
- Migration: 0015_create_evidence_review
- Services: EvidenceService, ReviewRoundService, ReviewGateService
- API: Evidence CRUD, review rounds, submit-for-review gate
- MCP: 4 new tools (list_evidence, attach_evidence, list_review_rounds, submit_review_verdict)
- Tests: 50 new, 537 total passing

**Frontend:**
- Types: Evidence, ReviewRound, ReviewFinding TypeScript interfaces
- API functions: evidence CRUD, review round operations
- TypeScript compiles, 140 tests passing

## M9 Progress (Complete)

- [x] TASK-0070: TaskClaim + Heartbeat Models
- [x] TASK-0071: ClarificationRequest Model
- [x] TASK-0072: Task Lifecycle State Machine
- [x] TASK-0073: Task Dependencies
- [x] TASK-0074: Agent Workflow Endpoints (claim, release, heartbeat, progress)
- [x] TASK-0075: Agent Inbox + Playbook (me, inbox, playbook endpoints)
- [x] TASK-0076: MCP Workflow Tools (8 tools: claim, release, heartbeat, clarification, review, inbox, playbook)

### M9 Summary

**Backend:**
- Models: TaskClaim, Heartbeat, ClarificationRequest, TaskDependency
- Lifecycle: state machine with 10 states, valid transitions enforced
- Dependencies: DFS cycle detection, no-self-dep check constraint
- API: 4 workflow endpoints + 3 agent self-service endpoints
- MCP: 8 new workflow tools
- Migrations: 0012 (claim/heartbeat), 0013 (clarification), 0014 (dependencies)
- Tests: 479 passing (was 396)

**Frontend:**
- Types: TaskClaim, Heartbeat, ClarificationRequest, AgentMe, AgentEvent
- API functions: claimTask, releaseTask, sendHeartbeat, updateProgress, getAgentMe, getAgentInbox, getAgentPlaybook
- TypeScript compiles, 140 tests passing

## M7 Progress (Complete)

- [x] TASK-0062: User/Org/Membership/LoginAudit models
- [x] TASK-0063: JWT Token Service
- [x] TASK-0064: Auth Middleware
- [x] TASK-0065: RBAC Models
- [x] TASK-0066: Auth Endpoints
- [x] TASK-0067: Auth Middleware for All Routes
- [x] TASK-0068: Agent Model + Tokens
- [x] TASK-0069: Seed Default Roles

## M8 Progress (Complete)

- [x] Redis integration (docker-compose, client, health check)
- [x] Structured JSON logging + correlation IDs
- [x] Sliding window rate limiter (per-route limits)
- [x] SecretProvider abstraction (env/file/composite)
- [x] Git adapter hardening + input validation
- [x] Security headers (CSP, HSTS, X-Frame-Options)
- [x] CORS configuration

## Comprehensive Audit (2026-07-25)

Full audit across API, UI, MCP, Security dimensions.

### Audit Results
- **API**: 20 findings (2C, 4H, 7M, 4L) — see COMPREHENSIVE_API_AUDIT_REPORT.md
- **UI/UX**: 44 findings (2C, 9H, 19M, 14L) — see frontend audit agent
- **Security**: 11 findings (3C, 3H, 3M, 2L) — OWASP Top 10
- **MCP**: 6 observations, 12 tools functional, 79 tests pass

### Issues Fixed (26 total)
- Test isolation bug (5 failing search tests)
- Mypy type errors (dashboard.py, quality.py)
- Docker frontend missing deps (cmdk, @dnd-kit)
- Health page proxy (/api/v1/health endpoint)
- Missing /reports route + empty projectId handler
- Breadcrumb showing UUID → filtered with label map
- ProjectTable rows not clickable → navigate on click
- ProjectTable not using StatusBadge → replaced
- New Project button non-functional → EntityFormDialog wired
- Edit/Delete buttons on ProjectDetail → handlers added
- Settings tab renamed to Reports
- TaskDetailSheet: AC/DoD/Subtask creation added
- TaskDetailSheet: responsive width (w-full sm:max-w)
- TaskDetailSheet: ListSection keys by item.id
- ConfirmDialog async-aware (doesn't close before mutation)
- PriorityDot accessibility (role=img, aria-label, tabIndex)
- useProjectId hook extracted (eliminates 7x duplication)
- formatRelativeTime utility extracted (eliminates 2x duplication)
- API sort_by whitelist (prevents injection)
- Security headers: CSP, Referrer-Policy, Permissions-Policy
- Vite proxy target fixed for local dev
- docker-compose.yml: VITE_API_URL + vite.config.ts mount

### Remaining (documented in COMPREHENSIVE_AUDIT_REPORT.md)
- No authentication (Critical — known, deferred to TASK-0062+)
- No rate limiting (High)
- Hardcoded secrets in defaults (Critical)
- Missing /settings page (Medium)
- Dead CSS custom properties (Medium)

## Last Result

TASK-0061 completed: Global Search.

- Backend /api/v1/search endpoint (projects, features, tasks)
- Frontend searchGlobal API function
- CommandPalette debounced search with results group
- 6 backend tests, 140 frontend tests, build passes

TASK-0060 completed: Git Integration UI.

- Git types, API functions, React hooks for git endpoints
- GitIntegrationPage with providers, branches, commits tables
- Git tab added to ProjectDetail, route /projects/:id/git
- 5 new tests, 140 total passing

TASK-0059 completed: Drag-and-drop for Board View.

- @dnd-kit/core for draggable cards + droppable columns
- DragOverlay shows card being dragged
- Column highlights on drag-over
- Dropping card on different column updates task status
- 2 new tests, 135 total passing

TASK-0058 completed: Command Palette (Cmd+K).

- Installed cmdk, created shadcn Command components
- CommandPalette with navigation + project-specific commands
- Global Cmd+K / Ctrl+K shortcut, TopBar search trigger
- Fuzzy search, keyboard navigation
- 7 new tests, 133 total passing

TASK-0056 completed: Pagination wired into all list pages.

- DataTablePagination integrated into ProjectList, DeliveryPage, AuditPage, ReportsPage
- useUrlPagination hook manages page/pageSize URL search params
- All API hooks pass offset/limit to backend
- Build passes, 126 tests passing

TASK-0057 completed: Board/Kanban view for Delivery page.

- BoardView component with 4 status columns (Backlog, In Progress, Review, Done)
- View toggle (List / Board) in DeliveryPage header
- Tasks fetched via useQueries for all features in parallel
- Click status badge to cycle task status
- Click task card to open TaskDetailSheet
- Search filter works in board view
- 7 new tests, 126 total passing

### Phase 0 (Foundation) — DONE
- TASK-0043: Fix type mismatches + sidebar navigation
- TASK-0044: Skeleton loading + toast system
- TASK-0056: Pagination component + URL sync (integrated into all list pages)

### Phase 1 (Core Pages) — DONE
- TASK-0045: Dashboard page with stats cards, recent projects, activity feed
- TASK-0046: Project detail page with tabbed layout (Overview, Structure, Delivery, Quality, Audit, Settings)
- TASK-0047: Create/edit form dialogs (EntityFormDialog for all entities)
- TASK-0048: Structure page (components + modules with expand)
- TASK-0049: Delivery page (features + task tables with search)
- TASK-0050: Task detail sheet (slide-over with tabs: Details, AC, DoD, Subtasks)

### Phase 2 (Extended) — DONE
- TASK-0051: Quality page (stats cards, progress bars, quality gate)
- TASK-0052: Audit timeline page (filterable timeline)
- TASK-0053: Reports page (list, generate daily, export markdown)
- TASK-0054: Health page (backend status with auto-refresh)

### Phase 3 (Polish) — DONE
- TASK-0055: Dark mode toggle (Sun/Moon/Monitor via next-themes)

### Key Decisions (ADRs)
- DEC-0006: Use URL pathname parsing instead of useParams for sub-routes
- DEC-0007: Sheet component for task detail (not a route)
- DEC-0008: Tabbed layout for project detail (URL-synced tabs)
- DEC-0009: EntityFormDialog pattern for all CRUD forms
- DEC-0010: 6-color palette with CSS variables for dark mode
- DEC-0011: sonner for toast notifications
- DEC-0012: PageSkeleton for loading states
- DEC-0013: URL-synced pagination with search params
- DEC-0014: Design system components (StatusBadge, PriorityDot, EmptyState, ErrorState, ConfirmDialog)

### Test Coverage (updated 2026-08-07)
- Frontend: 238 tests across 34 test files, all passing
- E2E: 12 Playwright tests (auth, integration)
- Backend: 189 tests, 90% coverage

## M5 Completed (Previous)
- MCP server scaffold with JSON-RPC endpoint
- MCP tools: project_list, project_get, task_list, task_get, feature_list, feature_get
- MCP write tools: feature_update, task_update (TASK-0042)
- Context pack generator
- CLI with project, task, status commands
- Dashboard Stats, Quality Stats, Audit List API endpoints

## Remaining Work

### Future Backlog (from SPEC-0013 §6)
- Notifications system
- Auth/RBAC UI

## UPCP v2 Planning (2026-07-27)

Full v2 planning completed. Documentation, UPCP population, and design.

### What was created

- **Kickoff doc**: `docs/planning/upcp-v2-kickoff.md`
- **Planning report**: `docs/planning/upcp-v2-planning-report.md`
- **PRD docs**: 4 files in `docs/prd/`
- **Architecture docs**: 11 files in `docs/architecture/`
- **Security docs**: 7 files in `docs/security/`
- **Agent docs**: 7 files in `docs/agent/`
- **UX docs**: 8 files in `docs/ux/`
- **Ops docs**: 7 files in `docs/ops/`
- **Testing docs**: 4 files in `docs/testing/`
- **ADRs**: DEC-0015 through DEC-0026 in `docs/decisions.md`

### UPCP populated

- Project: UPCP v2
- Components: 13
- Modules: 81
- Features: 26
- Tasks: ~50 with full metadata (milestone, priority, size, dependencies)

### Milestones defined

- **M7**: Identity, Access & Agent Foundation (Critical)
- **M8**: Runtime Foundation (Critical/High)
- **M9**: Agent Workflow MVP (High)
- **M10**: Evidence & Review Engine (High)
- **M11**: Human Control UX, Project Drill-down & Portfolio Insights (Medium)

### Next implementation

Start M7+M8 in parallel. First task: Add User model and migration.
See `docs/planning/upcp-v2-planning-report.md` §18 for full task list.

## Important Notes

- Use non-standard Docker ports.
- Use TDD.
- Keep context small.
- Read `AGENTS.md` before any task.
- All work via feature branches → merge to `develop`.
