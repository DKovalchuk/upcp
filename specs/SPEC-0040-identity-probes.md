# SPEC-0040 — Покрытие контура: область identity (агент → токен → использование)

**Status:** approved (оформлено 2026-12-02 до кода сценариев)
**Created:** 2026-12-02
**Owner:** Dmitry
**Source:** таскономия `docs/ops/race-taxonomy.md` (пробел P2: область identity), историческое падение гейта 3296 (`POST /agents → /tokens` 404)
**Vision:** `docs/14-dev-infra-vision.md`
**Design:** `design/DESIGN-0040-identity-probes.md`
**Tasks:** TASK-0280

> Agent reading guide: IDs stable — §, R, AC, D (DESIGN). Depth in DESIGN.

## 1. Problem

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| 1 | Класс T1 исторически ломал identity: агент создан, токен не выдаётся — 404 | gate job 3296 (`POST /agents → /tokens` 404), упомянут в SPEC-0036 §1 и черновике контура | Регрессия вернёт 404/500 и никто не заметит до ручного прогона |
| 2 | Вторая половина класса — «токен выдан, но ещё не работает» | TASK-0143: commit перед ответом нужен, потому что auth читает строку токена в другой сессии | Свежий ключ бесполезен в первую секунду; клиент получает 401 |
| 3 | Область identity не покрыта ни одной пробой | матрица покрытия `race-taxonomy.md`: все 6 проб — `delivery` | Класс ловится только руками (так и было в 3296) |

## 2. Goal

- **G1.** Проба `identity`: создание агента → выдача токена даёт 2xx на обоих шагах (регресс-защита gate 3296).
- **G2.** Проба `identity`: выданный токен работает на следующем запросе (`/agent/me` с `X-Agent-Token`).
- **G3.** Обе пробы — в smoke гейта (класс T1), находка попадает в issue через общий канал (SPEC-0038).

## 3. Non-goals

- ~~Гонка уникальности имени агента (T4/O4) — отдельная проба, отдельное
  решение.~~ **Снято 2026-12-02:** владелец решил брать T4 в этой спеке (R6).
- MCP-поверхность, RBAC-кеш, отзыв токена (T11/O10).
- Изменение продукта: если проба красная — заводится отдельная задача (правило контура).

## 4. Methods

- **Переиспользовать O1**: проба даёт ровно два наблюдения — «запись» и «зависимый запрос»; новых оракулов не нужно. *Почему:* одна пара — один инвариант, проще триаж.
- **N цепочек за барьером, O1 судит представительную пару.** Замер 2026-12-02: одна последовательная цепочка окно «ответ → teardown-commit» не открывает (мутант без `commit` остался clean 0/5 даже при 50 воркерах). Проба запускает N цепочек одновременно и отдаёт O1 пару «первая сломанная, иначе первая» — контракт из двух наблюдений сохраняется, окно используется. *Почему:* иначе проба нечувствительна к классу.
- **Один логин на прогон.** Веб-JWT из `ctx.token` (лимит `/auth/login` 5/мин). *Почему:* TASK-0220/`login-rate-limit-single-sign-in`.
- **Уникальные имена** (`race-<seed>-<uuid>`) — иначе повтор упирается в unique-name агента.
- Отклонено: проба на `/agents` с общим токеном-агентом (нужен JWT с `manage:agent`); проверка БД (чёрный ящик).

## 5. Architecture and design

```text
identity_t1_agent_then_token:  POST /api/v1/agents (JWT)      ──obs1──┐
                               POST /api/v1/agents/{id}/tokens ──obs2──┴─> O1
identity_t1_token_then_use:    POST /api/v1/agents (setup)
                               POST /agents/{id}/tokens (JWT)  ──obs1──┐
                               GET  /api/v1/agent/me (X-Agent-Token) ──obs2┴─> O1
```

Контракты:

```text
POST /api/v1/agents            {"name","description"} -> 201 {"id",...}   (manage:agent)
POST /api/v1/agents/{id}/tokens {"name","scopes"}     -> 201 {"token",...} (manage:agent)
GET  /api/v1/agent/me          header X-Agent-Token   -> 200 (scope agent:self)
scopes: fail-closed; пустой список = deny-all
```

Файлы: `tests/race/scenarios/identity_t1_agent_then_token.py`,
`identity_t1_token_then_use.py`, `tests/race/hypotheses/identity.yaml`,
контракт-тест в `tests/race/test_contour_contract.py`.

## 6. Requirements (Given/When/Then)

- **R1.** Given веб-JWT, When создаю агента и сразу выдаю токен, Then второй шаг 2xx. → AC1
- **R2.** Given агент и scope `agent:self`, When выдаю токен и сразу вызываю `/agent/me` с ним, Then 200. → AC2
- **R3.** Given создание агента ответило не-2xx, When классификация, Then `env` (проба не смогла завести агента), не находка. → AC3
- **R4.** Given имя агента уже существует, When проба, Then имена уникальны и повтор не мешает (детерминизм). → AC4
- **R5.** Given любая из проб красная, When notify, Then находка идёт общим путём (issue + Telegram). → AC5
- **R6.** Given N параллельных `POST /agents` с одним именем, When гонка, Then ровно один 201, остальные 409 (не 500): уникальный индекс не должен выходить наружу как `IntegrityError`. → AC6

## 7. Acceptance criteria

- **AC1.** `identity-t1-agent-then-token` clean на здоровой сборке (проверено). Красный на мутанте без `commit` — **не воспроизведён** в однопроцессном стенде (0/5 при 8 и 50 воркерах, зафиксировано): класс закрывается статическим аудитом TASK-0211, проба остаётся регресс-защитой ручки.
- **AC2.** `identity-t1-token-then-use` clean на здоровой сборке (проверено). Мутант — по той же причине не краснеет; проба ловит регрессии scope/auth (`/agent/me` 401/404).
- **AC3.** O1 на не-2xx create даёт `env` (`test_o1_treats_a_failed_create_as_environment` уже есть).
- **AC4.** Имена уникальны: повторный прогон не падает на unique constraint (наблюдаемо в живом прогоне).
- **AC5.** Находка проходит через `findings.json` → issue/Telegram без изменений в канале (общий тест канала).
- **AC6.** `identity-t4-agent-name` clean на здоровой сборке: один победитель, остальные 409; красный на сборке без `conflict_on_unique` вокруг `flush` в `create_agent`. Тест: контракт + живой прогон до/после фикса.

## 8. Testing and verification

| AC | Level | Test / check |
|----|-------|--------------|
| AC1, AC2 | unit | `test_contour_contract.py::test_identity_probes_are_wired` (гипотеза → O1 → сценарий) |
| AC1, AC2 | manual pilot | стенд: обе пробы clean; мутант без commit → красный |
| AC3 | unit | `test_oracles.py::test_o1_treats_a_failed_create_as_environment` |
| AC4 | manual pilot | два прогона подряд без 409 на имени |
| AC5 | unit | `test_notify.py` (канал не меняется) |

- **Red evidence:** контракт-тест падает до появления `identity.yaml` и сценариев.
- **Verify:** `RACE_BASE_URL=… .venv/bin/python tests/race/runner.py --profile nightly --only identity-t1-agent-then-token --report`;
  то же для `identity-t1-token-then-use`; мутант — `docker cp` правки `agent_endpoints.py` + restart.
- **Observability:** стандартные `findings.json` + `event=race_notify` (SPEC-0038).

## 9. Practices

- Область identity добавлена в матрицу `docs/ops/race-taxonomy.md`.
- Находка в identity → отдельная задача в продукте (контур не чинит).
- Следующий кандидат области: T4 на уникальность имени агента (отдельное решение).

## 10. Token economy

Две пробы по 5 повторов, каждая — 2 запроса; в smoke попадают автоматически (T1).
Контекст исполнителя не растёт: гипотезы — YAML, сценарии — один файл.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Агенты/токены копятся на стенде | мусор в БД | стенд одноразовый; имена с `race-` префиксом |
| Токен в логах | утечка | raw token не печатается и не попадает в observations (только в заголовок) |
| Мутант не воспроизводит 3296 | ложная «зелёная» калибровка | если мутант не краснеет — зафиксировать как evidence и не выдавать за проверку |

## 12. Definition of Done

- [ ] AC с evidence (§7–§8).
- [ ] Дизайн утверждён до кода сценариев (approval в задаче).
- [ ] Тесты зелёные, lint чистый.
- [ ] Таксономия и `PROJECT_STATUS.md` обновлены.
- [ ] Секретов нет.
- [ ] Многофакторный анализ (TASK-0280).
- [ ] Решение по рефакторингу записано (DESIGN §5).

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0280 | две пробы identity (agent→token, token→use), контракт-тест, живой прогон | SPEC-0039 (O1-инфраструктура) |
| TASK-0281 | проба T4 на имя агента (+ фикс 500→409, если находка подтвердится) | TASK-0280 |

## Design gate

- Level: feature (новая область покрытия)
- Design: `design/DESIGN-0040-identity-probes.md`
- Red evidence: контракт-тест падает до появления YAML/сценариев
- Open questions: 0
- Review: Dmitry 2026-12-02 — «Начинай identity-пробу agent → token»
- Approved: Dmitry 2026-12-02 — «Начинай identity-пробу agent → token»
- **REOPENED 2026-12-02** — снят non-goal «T4 имя агента», добавлены R6/AC6
- Approved (reopen): Dmitry 2026-12-02 — «Бери T4 на уникальность имени агента»
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval
