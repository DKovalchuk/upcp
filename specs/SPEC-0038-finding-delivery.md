# SPEC-0038 — Доставка находки контура владельцу: issue-карточка + человеческое уведомление

**Status:** done (оформлено ретроспективно 2026-12-02 по факту реализации)
**Created:** 2026-12-02
**Owner:** Dmitry
**Source:** требование владельца в чате 2026-12-02; продолжение SPEC-0036 (§14)
**Vision:** `docs/14-dev-infra-vision.md`
**Design:** `design/DESIGN-0038-finding-delivery.md`
**Tasks:** TASK-0295 (ancestor: TASK-0220 — первый канал Telegram)

> Agent reading guide: IDs are stable — § section, R requirement, AC acceptance
> criterion, D decision (in the DESIGN doc), TS test in §8. Never renumber after
> review; retire with `~~strikethrough~~`. Depth lives in the DESIGN doc.

## 1. Problem

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| 1 | Находка контура жила только в артефактах CI (`findings.json`, `repro.sh`) и в строке лога `event=race_notify` | TASK-0220: уведомление было одной строкой «T6 claim — probabilistic bug 4/5», без объяснения | Владелец не в контексте прогона: сообщение не отвечает «что случилось / почему плохо / что делать» |
| 2 | Разбирать находку приходилось с нуля | TASK-0293: класс «2xx без записи» выяснялся запросом в Postgres руками; лог и `request_id` лежали отдельно от находки | Агент, которому дали находку, не имел самодостаточной карточки |
| 3 | Не было трекера: находка не была задачей | за день 2 находки (0293/0294) заводились вручную | Забывание, дубли, потеря связи «находка → фикс» |
| 4 | Уведомление без номера карточки | требование владельца: «В уведомлении пусть будет номер issue или work item» | Нельзя дать агенту номер и получить контекст |

## 2. Goal

- **G1.** Подтверждённая находка (`bug` / `probabilistic bug`) создаёт **самодостаточный GitLab issue**: по номеру агент получает всё для фикса без пересказа.
- **G2.** Уведомление в Telegram объясняет находку человеку вне контекста и называет номер issue.
- **G3.** Повторная находка того же fingerprint не плодит карточки — дописывает note.
- **G4.** Сбой доставки (нет токена, API/Telegram недоступны) не меняет вердикт и код выхода.

## 3. Non-goals

- Не двигать задачи и не назначать приоритеты (`AGENTS.md` §4.1 — решает владелец).
- Не заменять `quality:gate` как источник истины по мержу.
- Не отправлять issue по `env`-сбоям (стенд/логин) — это операционка, а не дефект.
- Не хранить секреты в репозитории.

## 4. Methods

- **Issue как рабочая карточка, Telegram как пинок** — у каналов разные функции; issue переживает прогон, сообщение читается за 20 секунд.
- **Один открытый issue на fingerprint** — маркер `<!-- race-fingerprint:… -->` + метка `race-finding`; повтор → note. *Почему:* ночная находка иначе превращается в поток дублей.
- **Детерминированные тексты в коде, не в модели** — `tests/race/explain.py` по (класс, оракул). *Почему:* одно и то же должно читаться одинаково каждую ночь.
- **Вложения через uploads** — `repro.sh`, `findings.json`, лог; markdown-ссылки в описании. *Почему:* issue не должен зависеть от срока жизни артефактов джоба.
- **Уведомление после артефактов** — `--notify-run` вызывается после сбора app-логов. *Почему:* без трейсбека карточка повторяет слепое пятно TASK-0303.
- Отклонено: отправлять issue из самого runner-а инлайном (нет лога) и складывать всё в одно сообщение (Telegram обрезает и не ищется).

## 5. Architecture and design

```text
findings.json ──> explain.py (что случилось / почему плохо / что делать)
       │                 │
       │                 ├──> gitlab.py  ──> POST /issues (или /notes), /uploads
       │                 └──> notify.py  ──> sendMessage (HTML, номер issue)
       └──> runner.py --notify-run <run_dir>   (CI: после сбора app-логов)
```

Контракты:

```text
GitLab: private token; GET /projects/:id/issues?labels=race-finding&search=<fp>
        POST /projects/:id/issues | /issues/:iid/notes | /uploads
Message: parse_mode=HTML, ≤3500 символов, ссылка на issue, ветка/коммит/пайплайн
Env: GITLAB_TOKEN, GITLAB_URL|CI_SERVER_URL, GITLAB_PROJECT_ID|CI_PROJECT_ID,
     RACE_APP_LOG, RACE_ISSUE_ASSIGNEE, RACE_ISSUE_MENTION
```

Модули: `tests/race/explain.py` (тексты), `tests/race/gitlab.py` (клиент,
дедуп, описание), `tests/race/notify.py` (решение «это новость?», HTML,
оркестрация), `tests/race/runner.py` (`context` прогона, `--notify-run`),
`.gitlab-ci.yml` (шаги notify в `quality:gate` и `race:hunt`).

## 6. Requirements (Given/When/Then)

- **R1.** Given подтверждённая находка, When `--notify-run`, Then issue создаётся с описанием, evidence-таблицей, командой воспроизведения и вложениями. → AC1
- **R2.** Given issue уже открыт по fingerprint, When новая ночь даёт ту же находку, Then добавляется note и второй issue не создаётся. → AC2
- **R3.** Given `GITLAB_TOKEN` отсутствует, When находка, Then issue не создаётся, Telegram уходит с честной пометкой. → AC3
- **R4.** Given `env`-прогон (стенд/логин), When notify, Then сообщение уходит, issue не создаётся. → AC4
- **R5.** Given Telegram/GitLab недоступны, When notify, Then вердикт и код выхода не меняются, в логе `status=failed`. → AC5
- **R6.** Given CI-джоб, When notify-шаг, Then он стоит после сбора app-логов и не маскирует код выхода джоба. → AC6
- **R7.** Given текст с `<script>` в endpoint/detail, When сообщение, Then HTML экранирован. → AC7

## 7. Acceptance criteria

- **AC1.** Issue содержит marker fingerprint, «ожидали/получили», repro-команду, лог-хвост, чеклист, ветку/коммит/пайплайн; `repro.sh` и `findings.json` слинкованы. Тест: `test_issue_carries_everything_a_fix_needs`.
- **AC2.** Повтор → ровно один note, ноль новых issue. Тест: `test_a_repeat_adds_a_note_instead_of_a_second_issue`.
- **AC3.** Без токена `issue=failed`, сообщение содержит «Issue не создан». Тест: `test_no_token_degrades_to_telegram_only`.
- **AC4.** `stand_unhealthy` → сообщение, issue нет. Тест: `test_an_env_run_speaks_but_files_no_issue`.
- **AC5.** Доставка best-effort: `failed`/`skipped` без исключения. Тесты: `test_a_telegram_outage_is_reported_not_raised`, `test_missing_credentials_skip_instead_of_raising`.
- **AC6.** CI-контракт: notify после `app-${CI_JOB_ID}.log` в гейте и после `app-hunt.log` в охоте, `|| true`. Тесты: `test_the_gate_race_run_notifies_after_the_logs`, `test_hunt_notifies_after_the_logs`.
- **AC7.** HTML-экранирование динамики. Тест: `test_dynamic_text_is_html_escaped`.

## 8. Testing and verification

| AC | Level | Test |
|----|-------|------|
| AC1–AC3, AC7 | unit | `tests/race/test_issue.py`, `tests/race/test_notify.py` |
| AC4, AC5 | unit | `tests/race/test_notify.py` |
| AC6 | CI-check | `tests/quality_gate/test_ci_gate_race_contract.py`, `test_ci_race_hunt_contract.py` |

- **Red evidence:** модулей `explain.py` / `gitlab.py` не существовало — тесты
  падали на импорте. **Отклонение от red-first зафиксировано:** реализация
  написана до тестов (TASK-0295), красная фаза = отсутствие модулей; регресс
  держат 17 тестов + живая read-only проверка API.
- **Verify:** `.venv/bin/python -m pytest tests/race tests/quality_gate -q -o addopts= -o pythonpath=`;
  `GITLAB_TOKEN=… python -c "from race.gitlab import from_env; …"` (read-only),
  живой прогон T6 на стенде с `--notify-run`.
- **Observability:** `event=race_notify run=… reason=… issue=… telegram=…`,
  `event=race_issue created|noted iid=… fingerprint=…`, `status=skipped|failed`.

## 9. Practices

- Находка → issue → ссылка в отчёте прогона; журнал — `docs/ops/journal/race.md`.
- Ранбук §7.1 — единственное место, где описаны каналы и конфиг.
- Issue-текст пишется для агента: expected/observed, repro, evidence — обязательны.

## 10. Token economy

Тексты собираются из `findings.json` (1 файл), без модели в петле; сообщение
≤3500 символов; issue создаётся один раз на fingerprint (note вместо дубля);
в CI секреты не печатаются.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| В issue попадают данные из логов (PII) | утечка | хвост ≤200 строк, только app-лог; секреты в логи не пишутся (TASK-0226) |
| GitLab недоступен | находка без карточки | Telegram всё равно уходит, `issue=failed` в логе |
| Поток дублей | шум | один issue на fingerprint, note вместо нового |
| Ссылка на артефакты протухает | потеря контекста | вложения загружаются в проект (uploads) |

## 12. Definition of Done

- [x] AC с evidence (§7).
- [x] Дизайн утверждён до кода (ретро-фиксация: реализация предшествовала
      документу; approval по требованию владельца 2026-12-02).
- [x] Тесты зелёные, lint чистый.
- [x] Документация, `PROJECT_STATUS.md`, задачи обновлены.
- [x] Секретов нет.
- [x] Многофакторный анализ (TASK-0295).
- [x] Решение по рефакторингу записано (DESIGN §5).

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0295 | issue + человеческое уведомление, CI-шаг после логов | TASK-0220 (Telegram-канал) |

## Design gate

- Level: feature
- Design: `design/DESIGN-0038-finding-delivery.md`
- Red evidence: модули отсутствовали (ImportError); отклонение red-first
  записано в §8
- Open questions: 0
- Review: Dmitry 2026-12-02 — требование в чате (три пункта: человечные
  уведомления, issue с деталями, номер в уведомлении)
- Approved: Dmitry 2026-12-02 — «Сделай уведомления в телеграм более
  человечными… Создавай issue в GitLab… В уведомлении пусть будет номер issue
  или work item»
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval
