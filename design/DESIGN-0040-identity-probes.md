# DESIGN-0040 — Пробы identity: агент → токен → использование

**Spec:** `specs/SPEC-0040-identity-probes.md`
**Level:** feature
**Status:** approved
**Owner:** Dmitry
**Approved:** Dmitry 2026-12-02 — «Начинай identity-пробу agent → token»

> Контракты и решения. Код — только контракты, ≤10 строк.

## 1. Current state (verified against real files 2026-12-02)

### 1.1 Code map

| File | Key symbols | Responsibility |
|---|---|---|
| `backend/app/identity/agent_endpoints.py` | `create_agent` (flush+commit, comment «404 in gate 3296»), `create_agent_token` (flush+commit, TASK-0143) | создание агента и выдача ключа |
| `backend/app/identity/agents.py` | `Agent.name` unique, `AgentToken.token_hash` unique | модель |
| `backend/app/api/v1/agent_self.py` | `GET /agent/me`, `require_agent_scope("agent:self")` | агентская поверхность |
| `backend/app/identity/agent_auth.py` | `get_current_agent` (header `X-Agent-Token`) | проверка ключа |
| `tests/race/oracles.py` | `o1_created_row_is_visible` | O1: два наблюдения |
| `tests/race/scenarios/_agents.py` | `provision_agent(s)` | вспомогательное создание (использует JWT) |

### 1.2 Flow

`POST /agents` (JWT, `manage:agent`) → `db.flush()` → `db.commit()` → 201.
`POST /agents/{id}/tokens` (JWT) → `AgentToken(hash)` → `db.flush()` →
`db.commit()` → 201 `{"token": raw}`. `GET /agent/me` (`X-Agent-Token`) →
`get_current_agent` → scope `agent:self`.

### 1.3 Data and external calls

`agent(name unique)`, `agent_token(token_hash unique, scopes, expires_at)`;
`get_session` коммитит в teardown — источник класса «ответ раньше commit».

### 1.4 Existing tests

`tests/race/test_claim_probe.py` (provision helpers), `test_oracles.py` (O1),
`backend/tests` покрывают эндпоинты напрямую. Для контура identity-проб нет.

### 1.5 Smells

`create_agent` и `create_agent_token` уже содержат явный `commit` — прoba будет
зелёной; ценность — регресс-защита двух исторических дефектов (3296, 0143).

## 2. Target design

### 2.1 Components

- `identity_t1_agent_then_token.py` — цепочка 2 запросов, возвращает 2 наблюдения.
- `identity_t1_token_then_use.py` — setup (агент) не наблюдается; наблюдения —
  выдача токена и `GET /agent/me` с `X-Agent-Token`.
- `hypotheses/identity.yaml` — три гипотезы: две T1/O1 и одна T4/O4
  (`identity-t4-agent-name`, добавлена 2026-12-02 по решению владельца).

### 2.2 Interfaces and contracts

```text
scenario.run(client, ctx) -> list[Observation]   # ровно 2 для O1
create:  Observation("POST", "/api/v1/agents", status, connection="w")
dependent: Observation(...)                      # tokens или /agent/me
O1: create 2xx и dependent 2xx -> ok; не-2xx create -> env
```

Имена: `race-id-<seed>-<uuid[:8]>`; токен: `scopes=["agent:self"]`, срок по
умолчанию.

### 2.3 Data model

Без изменений.

### 2.4 Sequences

- **Honest:** create 201 → token 201 → (вторая проба) /agent/me 200.
- **Дефект 3296:** create 201, token 404 → O1 красный «POST …/tokens answered
  404 after a successful create».
- **Дефект 0143:** token 201, /agent/me 401 → O1 красный.
- **Сбой создания:** create 5xx → `env` (проба не завела агента).

### 2.5 Config, security, observability

Env: те же `RACE_*`; JWT — `ctx.token` (один логин). Секретность: raw token не
логируется и не попадает в `findings.json` (только заголовок запроса).
Наблюдаемость: стандартные `findings.json` и `event=race_notify` (SPEC-0038).

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | Переиспользовать O1, новых оракулов нет | контракт «write → зависимый запрос» уже есть |
| D2 | N цепочек за барьером, O1 судит представительную пару | одна последовательная цепочка окно не открывает (замер: мутант clean 0/5 при 8 и 50 воркерах); контракт O1 (2 наблюдения) сохранён |
| D3 | Две пробы (agent→token, token→use) | два разных исторических дефекта: 3296 и 0143 |
| D4 | Класс T1 → smoke автоматически | обе пробы дешёвые (2 запроса), гейт мержей их получит |
| D5 | Уникальные имена агентов | `agent.name` unique; повтор не должен падать на 409 |
| D6 | Scope `agent:self` для второй пробы | `/agent/me` — минимальная защищённая ручка |
| D7 | T4 на имя агента — N воркеров, одно имя, O4 | `agent.name` unique, а `create_agent` не ловит `IntegrityError` — ожидаемый класс 500 вместо 409 (TASK-0227) |

### Alternatives

| Alternative | Why rejected |
|---|---|
| барьер из N агентов за один прогон | 2N наблюдений ломают O1 |
| новый оракул «токен активен» | дублирует O1 |
| проверка БД (`agent_token` row) | чёрный ящик запрещён контрактом контура |
| мутация по env-флагу приложения | продукт-код не должен знать о пробе |

## 4. Tests

### 4.1 AC ↔ test

| AC | Test | Type |
|----|------|------|
| AC1, AC2 | `test_contour_contract.py::test_identity_probes_are_wired` | unit |
| AC1, AC2 | живой прогон honest clean + мутант red | manual pilot |
| AC3 | `test_oracles.py::test_o1_treats_a_failed_create_as_environment` | unit |
| AC4 | два живых прогона подряд | manual pilot |
| AC5 | `test_notify.py` (канал общий) | unit |

### 4.2 Red evidence and calibration (2026-12-02, stand `upcp-race`)

- Контракт-тест написан до `hypotheses/identity.yaml` и сценариев: падал на
  отсутствии файлов. Оракульных изменений нет — O1 покрыт.
- Живой прогон honest: обе пробы `clean (0/5)`.
- Калибровка мутантами: `create_agent` и `create_agent_token` без `commit`
  перед ответом — обе пробы остались `clean (0/5)` при 8 и 50 воркерах.
  Причина: однопроцессный uvicorn (`--host --port`, без `--workers`),
  teardown-commit выполняется сразу после ответа и раньше следующего запроса.
  Вывод: класс «ответ раньше commit» на этом стенде поведенчески не наблюдаем;
  его первичная защита — статический аудит TASK-0211, пробы служат регресс-
  защитой ручек (404/401/500), а не доказательством класса.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---|---|---|
| `_agents.provision_agent` дублируется в сценарии | да | сценарий использует helper, а не копию |
| Две похожие пробы | да (осознанно) | разные дефекты; объединять только если появится третья |
| `agent_endpoints.py` 468 строк | да | не сейчас; вне объёма пробы |

## 6. Rollout and rollback

- Rollout: merge → пробы в smoke гейта; находки идут общим каналом.
- Rollback: удалить две гипотезы из `identity.yaml` (проба исчезает из гейта);
  сценарии оставить или удалить; схема не менялась.
