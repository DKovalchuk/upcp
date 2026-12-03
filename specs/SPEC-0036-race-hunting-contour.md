# SPEC-0036 — Контур охоты за гонками и конкурентными дефектами

**Status:** approved (2026-11-13)
**Created:** 2026-11-13
**Owner:** Dmitry
**Source:** предложение владельца 2026-11-13 + `docs/drafts/race-hunting-contour.md`
**Vision:** `docs/14-dev-infra-vision.md` (контуры качества), `docs/09-testing-standards.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md`
**Tasks:** TASK-0219 … TASK-0224

> Agent reading guide: ID стабильны — § = раздел, R = требование,
> AC = критерий приёмки, TS = тест в §8, D = решение в DESIGN. Не
> перенумеровывать после ревью; выводить через `~~зачёркивание~~`.

## 1. Problem

Дефекты, которые не воспроизводятся последовательным клиентом, трижды
пробивали `quality:gate` и остаются невидимыми для текущих наборов.

| # | Проблема | Evidence | Следствие |
|---|----------|----------|-----------|
| 1 | Ответ уходит раньше `commit`; цепочка «создал → использовал» бьёт FK | gate **#661** `POST /projects/<id>/features → 500`; job 3296 `POST /agents → /tokens 404`; TASK-0140/0142/0210 | интермиттентные 500 у API-клиентов; ретрай гейта маскирует |
| 2 | У гейта нет оракула конкурентности | профиль `concurrency` есть (`tests/performance/config/profiles.yaml:113-123`), но гейт берёт `smoke\|load` (`.gitlab-ci.yml:590-596`); `race_claim` принимает `200/201/409/403` (`tests/performance/locustfiles/scenario_concurrency.py:57-69`), `error_rate_pct: 15.0` | даже включённый сценарий не отличает гонку от нормы |
| 3 | Check-then-insert без атомарности | `backend/app/delivery/service.py:40-45` (slug), `backend/app/delivery/workflow.py:34-54` (claim); `IntegrityError`/`FOR UPDATE` в `backend/app` не встречаются | два успеха вместо одного 409; 500 вместо 409 |
| 4 | Нет источника гипотез и провокаций | `docs/contracts/openapi.json` (102 пути / 138 операций) никем не используется для генерации экспериментов | находки зависят от везения и памяти разработчика |

## 2. Goal

- **G1.** ~~Контур обязан поймать известный дефект T1 на сборке без фикса.~~
  Чувствительность метода проверяется **мутационной калибровкой**: на сборке
  с намеренно сломанным контрактом (`2xx create` без записи) контур обязан
  выдать находку с `repro.sh`; на честной сборке — «чисто». Причина правки:
  на pre-fix сборке TASK-0210 дефект **не воспроизводится** — FastAPI
  закрывает yield-зависимости до отправки ответа (калибровка 2026-11-16,
  TASK-0219).
- **G2.** После M2 — ≥ 6 подтверждённых находок за месяц, из них ≥ 2 не
  класса T1.
- **G3.** Ночной прогон ≤ 60 мин; доля флаков ≤ 10 %; вердикт воспроизводим
  3 прогонами подряд.
- **G4.** В `quality:gate` появляется smoke-подмножество (T1/T4/T5),
  блокирующее `build/deploy` только при подтверждённом баге; 2 недели без
  флаков.
- **G5.** Агент работает чёрным ящиком по конструкции: ни один сценарий не
  импортирует `app.*`, `backend/app` нет в его allowlist — проверяется
  контракт-тестом.

## 3. Non-goals

- Не менять транзакционную модель, пул, изоляцию БД продукта.
- Не заменять chaos / perf / security / e2e — контур их дополняет.
- Не автоматизировать исправления: находка → черновик TASK, утверждает человек.
- Не строить UI; отчёт — markdown/JSON + артефакт джоба.
- Не проверять прод/stage: только выделенный стенд.

## 4. Methods

- **М1. Гипотезы из контракта.** `openapi.json` × карта инвариантов → ранжированный
  список гипотез (класс Tn, эндпоинт, провокация, оракул). Рациональ: контракт —
  единственный источник, не требующий чтения кода.
- **М2. Провокация.** asyncio + `Barrier`, N воркеров, фиксированный seed,
  повторы; никаких `sleep` как синхронизации. Рациональ: без барьера
  «одновременность» превращается в последовательность.
- **М3. Оракулы.** Инварианты O1–O13 (DESIGN §2.2), проверяемые только по
  ответам API. Рациональ: оракул — то, чего сейчас нет у `race_claim`.
- **М4. Классификация.** `bug` (детерминированно), `probabilistic bug`
  (доля ≥ 1/5), `flake`, `env`, `expected`. Рациональ: иначе гейт красный навсегда.
- **М5. Дедуп и repro.** fingerprint + `repro.sh` (seed, воркеры, порядок).
  Рациональ: находка без repro не чинится.
- **Отклонено:** «включить `concurrency` профиль в гейт» — нет оракула,
  флак-репутация; «расширить `quality:gate` полным набором» — +30–60 мин на
  батч, противоречит §4.2 AGENTS.

## 5. Architecture and design

```text
openapi.json + стенд (изолированный)
  H hypothesis-engine   tests/race/hypotheses/*.yaml      (знание, версионируется)
  S scenario-generator  tests/race/scenarios/test_*.py    (pytest + barrier + seed)
  X executor            tests/race/runner.py --profile smoke|nightly
  O oracles             tests/race/oracles.py             (O1..O13)
  R reporter            tests/race/results/<run-id>/      (findings.json, repro.sh, logs)
```

- Контракт исполнителя: `runner.py --profile <smoke|nightly> [--area <name>]
  --report` → exit 0/1 + артефакты; одинаково для ночного джоба и гейта.
- Интеграция: `tests/quality_gate/aggregate.py` получает ключ `race`
  (`build_report`, `suites`), гейт печатает `RC_RACE` рядом с `RC_CHAOS`.
- Черный ящик: вход агента — `openapi.json`, URL стенда, `tests/race/`;
  `backend/app`, `alembic/`, `frontend/src` запрещены allowlist'ом роли.

## 6. Requirements (Given/When/Then)

- **R1.** Given сборка без фикса commit-до-ответа, When ночной профиль T1,
  Then находка класса T1 с `repro.sh` → AC1.
- **R2.** Given `develop` с фиксом, When тот же прогон, Then 0 находок T1 и
  отчёт «чисто» (проверка ложноположительных) → AC1, AC6.
- **R3.** Given `POST /tasks/{id}/claim` и N=8 параллельных претендентов,
  When барьер отпускает всех, Then ровно один 2xx, остальные 409/403, ни
  одного 500 → AC2.
- **R4.** Given два `POST` с одинаковым slug одновременно, When оба
  доходят до вставки, Then один 201 и один 409 (не 500) → AC2.
- **R5.** Given находка в двух прогонах подряд, When пишется отчёт, Then
  один fingerprint, счётчик повторов инкрементится, дубль не создаётся → AC4.
- **R6.** Given находка с долей воспроизведения < 1/20, When классификатор,
  Then `flake`, в гейт не попадает → AC5.
- **R7.** Given сценарий, импортирующий `app.*` или читающий `backend/app`,
  When контракт-тест, Then красный → AC7.
- **R8.** Given стенд не поднялся или отвечает 5xx на `/health`, When
  прогон, Then вердикт `env`, exit 0 (не маскируется под баг) → AC3.
- **R9.** Given гейт на `develop`, When smoke-подмножество находит
  подтверждённый баг, Then джоб красный и `RC_RACE` в строке вердикта → AC8.
- **R10.** Given ночной прогон, When он превышает 60 мин, Then джоб
  останавливает новые гипотезы и отдаёт частичный отчёт → AC3.

## 7. Acceptance criteria

- **AC1.** Калибровка: T1 на pre-fix сборке — находка; на `develop` — чисто.
  Проверка: `tests/race/` + артефакт двух прогонов.
- **AC2.** Оракулы O1/O4/O5 ловят подставной дефект в тестовом двойнике
  (unit-тест оракула), и T6 на claim даёт ≥ 1 находку или доказанное «чисто».
- **AC3.** Ночной профиль: ≤ 60 мин, exit-коды по классификации,
  детерминизм 3 прогонов (одинаковый вердикт).
- **AC4.** Дедуп: повторный прогон не создаёт второй fingerprint (тест).
- **AC5.** Классификатор: `flake`/`probabilistic`/`bug`/`env` на фикстурах
  (тест на 5 кейсах).
- **AC6.** 0 ложноположительных находок на `develop` за 2 недели (журнал).
- **AC7.** Роль `race-hunter` в каталоге: нет `backend/app` в allowlist,
  запись ограничена `tests/race/`, контракт-тест зелёный.
- **AC8.** `quality:gate` печатает `RC_RACE` и агрегирует `race` в
  `quality-report.json`; красный только при подтверждённом баге.

## 8. Testing and verification

| AC | Уровень | Тест/артефакт |
|----|---------|----------------|
| AC1 | integration (стенд) | `tests/race/` два прогона + `findings.json` |
| AC2 | unit + integration | `tests/race/test_oracles.py`, `test_t6_claim.py` |
| AC3 | CI-check | джоб `race:hunt`, лог времени и exit-код |
| AC4 | unit | `tests/race/test_dedup.py` |
| AC5 | unit | `tests/race/test_classifier.py` |
| AC6 | manual pilot | журнал `docs/ops/race-hunting.md` |
| AC7 | CI-check | `backend/tests/test_agent_role_catalog.py` |
| AC8 | CI-check | `quality:gate` строка `RCs:` + `quality-report.json` |

- **Red evidence:** `tests/race/test_contour_contract.py` — 5 failed
  (`runner.py`, `oracles.py`, `hypotheses/*.yaml` отсутствуют; `race` нет в
  маркерах и в `build_report`). Прогон: `python -m pytest tests/race -q`.
- **Verification:** `python -m pytest tests/race -q`;
  `python tests/race/runner.py --profile smoke --report`; `python
  tests/quality_gate/aggregate.py --help` и `quality-report.json` после гейта.
- **Observability:** артефакты `tests/race/results/<run-id>/` (findings,
  repro, логи), строка `RC_RACE` в гейте, длительность прогона в отчёте.

## 9. Practices

- Находка → черновик `tasks/TASK-XXXX` (агент), утверждение и уровень —
  владелец (`AGENTS.md` §4.1).
- Подтверждённый баг → регрессионный тест в постоянном наборе (`AGENTS.md` §6);
  промоушен отдельным коммитом со ссылкой на находку.
- Неиспользованные сценарии удаляются через 30 дней (по образцу
  `maintenance:cleanup`).
- Документы: `docs/ops/race-hunting.md` (runbook, таксономия, журнал),
  `docs/INDEX.md`, `docs/09-testing-standards.md`, `docs/ops/ci-quality-gates.md`.

## 10. Token economy and efficiency

- Пилот M0–M1 идёт **без потолка токенов** (решение владельца
  2026-11-13), но каждый прогон пишет `tokens_used`/`duration` в
  `findings.json`; до M2 потолок фиксируется по замеренному baseline.
- Контекст агента: `openapi.json` + URL стенда + `tests/race/` (гипотезы и
  оракулы), стабильный префикс — таксономия и контракт выхода.
- После пилота: ≤ 40 гипотез и 2 попытки на сценарий за прогон;
  ранжирование по «новизна × ожидаемая тяжесть».

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Флак-репутация гейта | гейт перестанут читать | в гейт только `bug`; `flake` и `probabilistic` ниже порога — report-only |
| Разрушительные сценарии | порча данных/стенда | только выделенный стенд, host-allowlist, префикс `race-<run-id>-`, лимит запросов |
| Ложные находки из-за 409-семантики | шум | оракул формулируется по контракту (R3/R4), а не по «нет ошибки» |
| Стоимость ночного прогона | бюджет | пилот без потолка + замер; потолок до M2 |
| GitLab на ноутбуке выключен | пропуск прогонов | отчёт по факту запуска; on-demand режим как fallback |

## 12. Definition of Done

- [ ] AC1–AC8 с evidence.
- [ ] Design approved до production-кода сценариев и CI-правок.
- [ ] Red-тесты существовали до реализации.
- [ ] `ruff`/`mypy`/`pytest` зелёные; гейт и develop-пайплайн зелёные.
- [ ] Документация и `PROJECT_STATUS.md` обновлены.
- [ ] Секретов нет; стенд изолирован.
- [ ] Многофакторный анализ (AGENTS §12) и решение по рефакторингу записаны.

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0219 | harness + оракул O1 + T1-калибровка на pre-fix сборке | — |
| TASK-0220 | оракулы O4/O5 + T4 (slug) и T6 (claim) | 0219 |
| TASK-0221 | роль `race-hunter` + skills (чёрный ящик по allowlist) | — |
| TASK-0222 | джоб `race:hunt`: ночной + on-demand, изолированный стенд | 0219–0221 |
| TASK-0223 | smoke-подмножество в `quality:gate` (`RC_RACE`, aggregate) | 0222 |
| TASK-0224 | runbook `docs/ops/race-hunting.md`, INDEX, журнал, промоушен-правила | 0223 |

## 14. Amendment — уведомление владельца (2026-12-02)

Находка контура, которая живёт только в CI-артефактах, не доходит до
владельца. Требование Дмитрия («при обнаружении состояний гонки или других
значимых проблем — уведомление в Telegram») реализовано детерминированно, в
коде, а не моделью:

- `tests/race/notify.py` — решение «это новость?» (подтверждённая находка или
  `env`), текст сообщения, отправка `sendMessage`; креденшелы — те же, что у
  perf-отчётов (env → файл 0600 вне репозитория);
- `runner.py --notify` вызывается из `quality:gate` и `race:hunt`; доставка
  best-effort и не влияет на вердикт/код выхода;
- `clean` и `flake` молчат — шум недопустим (принцип perf-отчётов).

Границы прежние: контур — чёрный ящик по HTTP, уведомление не читает код и не
двигает задачи; разбор находки — §5 runbook.

## 15. Таксономия (2026-12-02)

Классы T1–T15 и оракулы O1–O13 перенесены из черновика 2026-11-13 в
репозиторий: **`docs/ops/race-taxonomy.md`** — действующий источник по
«класс → провокация → контракт → оракул → проба» и матрица покрытия. Проба без
класса и оракула в контур не принимается; класс без пробы — пробел.

Поправка к §2.2: оракул **O6** переопределён TASK-0298 (approved 2026-12-02) —
«запись, ответившая 2xx, читается по id на следующем запросе». Инвариант
черновика «нет 5xx и таймаутов» отдельным оракулом не является: 5xx — нарушение
в O1/O4/O5, таймаут попытки — `env` (TASK-0297). Слот O6 отдан персистентности,
потому что класс «2xx без записи» иначе виден только запросом в БД.

## Design gate

- Level: feature
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: `tests/race/test_contour_contract.py` — 5 failed (см. §8)
- REOPENED 2026-11-16: G1 переформулирован на мутационную калибровку по
  результату AC1 TASK-0219; scope не менялся
- Open questions: 0 — Q1–Q4 закрыты владельцем 2026-11-13; G1 — 2026-11-16 (место, роль,
  бюджет, пилот); промоушен и триггеры зафиксированы решениями D7/D8
- Review: Dmitry 2026-11-13 — Q1–Q4 отвечены
- Approved: Dmitry 2026-11-13 — «Согласен. Подтверждаю.»
- Approved (reopen, G1): Dmitry 2026-11-16 — «1 + 2» (мутационная калибровка +
  задача на истинный корень #661)
- Approved (§14 amendment, Telegram): Dmitry 2026-12-02 — «Убедись, что при
  обнаружении состояний гонки или других значимых проблем происходит
  уведомление меня в телеграм»
- Approved (§14 amendment, T6 findings fixed): Dmitry 2026-12-02 —
  «Чиним сейчас (TASK-0293)» / «Починить сейчас (TASK-0294)»
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval
