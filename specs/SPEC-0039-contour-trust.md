# SPEC-0039 — Доверие к контуру гонок: порог шума, изоляция, оракул персистентности, канарейка

**Status:** done (оформлено ретроспективно 2026-12-02 по факту реализации)
**Created:** 2026-12-02
**Owner:** Dmitry
**Source:** анализ зрелости `docs/drafts/race-contour-analysis-2026-12-02.md` (P1)
**Vision:** `docs/14-dev-infra-vision.md`
**Design:** `design/DESIGN-0039-contour-trust.md`
**Tasks:** TASK-0296, TASK-0297, TASK-0298, TASK-0299

> Agent reading guide: IDs stable — § section, R requirement, AC acceptance
> criterion, D decision (DESIGN). Depth in the DESIGN doc, not here.

## 1. Problem

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| 1 | Ложные тревоги: 1 нарушение из 5 = `probabilistic bug` | `runner.classify`: `violated*5 >= len` при 5 повторах; первый живой прогон T6 дал «probabilistic 5/5» из-за одного класса | issue и Telegram по случайному сбою стенда → контур перестанут читать |
| 2 | Зависший сценарий держал ночь до часа; исключение сценария роняло весь прогон | `run_hypothesis` ловил только `httpx.HTTPError`; в джобе `timeout: 1 hour` | прогон не доходит до остальных гипотез, частичного отчёта нет |
| 3 | Класс «2xx без записи» невидим чёрному ящику | TASK-0293: 8×2xx claim, `task_claim`=0 — выяснено запросом в Postgres вручную | находка зависит от того, догадался ли человек заглянуть в БД |
| 4 | Чувствительность проверялась руками и разово | калибровки TASK-0219 (2026-11-16) и TASK-0298 (2026-12-02) | ослепшая проба выглядит как зелёная ночь |
| 5 | Ошибки транспорта выдавались за нарушения и за detail | первый живой прогон: detail = «transport error» при реальных 500 | находка вводит в заблуждение |

## 2. Goal

- **G1.** Тревога появляется только на воспроизведённом нарушении (≥2 из выборки ≥10), одиночное — `flake` без issue.
- **G2.** Одна проба не может остановить ночь: таймаут попытки, изоляция сбоев, бюджет прогона с честным частичным отчётом.
- **G3.** «2xx без записи» ловится чёрным ящиком (follow-up GET по id).
- **G4.** Раз в неделю автоматическая канарейка доказывает, что контур видит известный дефект и не залип красным.

## 3. Non-goals

- Новые классы T2/T3 и области `identity`/`structure`/`quality` — это P2-покрытие, отдельные спеки.
- История находок, метрики, очистка `results/` — P3.
- Fault injection в приложение (пауза между check и insert) — не в этой спеке.

## 4. Methods

- **Шумовой порог.** Классификация только по содержательным попыткам; `bug` — все провалились (≥2); `probabilistic` — ≥2 и ≥20 %; иначе `flake`. При первом нарушении — авто-добор выборки 5→10 (+5, максимум 2 блока). *Почему:* решение принимает выборка, а не первый сбой.
- **Изоляция.** `asyncio.wait_for` на попытку (90 с), любое исключение → `env`, отмена не глотается. *Почему:* сломанная проба не должна отменять остальные.
- **Бюджет.** `RACE_RUN_BUDGET` (45 мин) проверяется перед гипотезой; после — `outcome: budget_exhausted` + `skipped_hypotheses`. *Почему:* частичный прогон обязан выглядеть частичным.
- **Оракул O6.** Сценарий размечает `check="write"`/`"readback"`; readback не-2xx → «success was not persisted». *Почему:* коды без чтения не доказывают запись.
- **Канарейка.** Мутация по якорю в контейнере + две половины (`clean` на честной, `bug` на мутанте), запуск по флагу `RACE_CANARY=1`. *Почему:* дёшево (внутри `race:hunt`), доказывает чувствительность.
- Отклонено: снижать шум удалением данных (флаки остаются в отчёте), поднимать повторы всем гипотезам (дорого), мутант копией файла (устаревает молча).

## 5. Architecture and design

```text
runner.run ── budget ──> for each hypothesis ──> _judge
                                            ├─ attempt (wait_for, isolated)
                                            ├─ needs_more_evidence → +5
                                            └─ classify(conclusive only)
oracles.O6 ←─ Observation(check=write|readback) ←─ scenarios/*_persisted
canary.py mutate/verify ── race:hunt (RACE_CANARY=1) ── GitHub? нет: GitLab issue/Telegram on failure
```

Контракты:

```text
Observation(method, path, status, connection, detail, check="")
classify(verdicts) -> clean|flake|env|probabilistic bug|bug
needs_more_evidence(verdicts) -> bool          # violation & conclusive < 10 & not bug
_judge(hypothesis, ctx, attempt, *, timeout) -> list[Verdict]
report: outcome=ran|budget_exhausted|..., skipped_hypotheses=[...]
canary mutate <service.py> | verify <run_dir> --expect clean|bug [--notify]
```

## 6. Requirements (Given/When/Then)

- **R1.** Given 1 нарушение из 5, When классификация, Then `flake`, без issue и Telegram. → AC1
- **R2.** Given 2 нарушения из 10, When классификация, Then `probabilistic bug`; 1 из 10 → `flake`. → AC2
- **R3.** Given все содержательные попытки провалились (≥2), When классификация, Then `bug` без добивки. → AC3
- **R4.** Given первое нарушение при выборке <10, When прогон, Then выборка добирается до 10 (максимум +10 попыток). → AC4
- **R5.** Given зависшая попытка, When таймаут, Then `env`, прогон продолжается. → AC5
- **R6.** Given исключение сценария, When попытка, Then `env`, остальные гипотезы выполняются. → AC6
- **R7.** Given исчерпанный бюджет, When прогон, Then новые гипотезы не стартуют, отчёт `budget_exhausted` + `skipped_hypotheses`, exit 0 без находок. → AC7
- **R8.** Given 2xx-запись, When follow-up GET 404, Then O6 красный «not persisted»; без разметки — `env`. → AC8
- **R9.** Given честная сборка и мутант, When канарейка, Then `clean` и `bug` соответственно; иначе джоб красный + Telegram. → AC9
- **R10.** Given `env`-попытки и реальное нарушение, When detail, Then detail из нарушения, доля = реальные нарушения/попытки. → AC10

## 7. Acceptance criteria

- **AC1.** 1/5 → `flake`: `test_one_violation_in_five_is_a_flake`.
- **AC2.** 2/10 → probabilistic, 1/10 → flake: `test_two_violations_in_ten_are_a_probabilistic_bug`, `test_one_violation_in_ten_is_still_a_flake`.
- **AC3.** 5/5 и 3 содержательных из 5 → `bug`: `test_every_attempt_violated_is_a_bug`, `test_all_conclusive_attempts_violated_is_a_bug_despite_env_noise`.
- **AC4.** Добор 5→10 и потолок: `test_judge_extends_the_sample_after_the_first_violation`, `test_a_clean_hypothesis_keeps_its_five_repeats`.
- **AC5.** Таймаут → env: `test_a_hung_attempt_times_out_as_env`.
- **AC6.** Исключение → env: `test_a_crashing_attempt_is_isolated`.
- **AC7.** Бюджет: `test_a_spent_budget_writes_a_partial_report`.
- **AC8.** O6: `test_o6_flags_a_success_that_was_not_persisted`, `test_o6_needs_a_tagged_write_and_a_readback`; живой мутант — §8.
- **AC9.** Канарейка: `test_verify_passes_a_caught_mutant`, `test_verify_rejects_a_blind_contour`, `test_the_weekly_canary_is_guarded_and_ordered`; живой прогон — §8.
- **AC10.** detail/доля: `test_the_detail_prefers_a_real_violation_over_transport_noise`.

## 8. Testing and verification

| AC | Level | Test / check |
|----|-------|--------------|
| AC1–AC4, AC10 | unit | `tests/race/test_classifier.py` |
| AC5–AC7 | unit | `tests/race/test_isolation.py` |
| AC8 | unit + live | `tests/race/test_oracles.py`; стенд: honest clean 0/5, мутант bug 5/5 |
| AC9 | unit + CI-contract + live | `tests/race/test_canary.py`, `test_ci_race_hunt_contract.py`; стенд: `canary[clean]`, `canary[bug]` |

- **Red evidence:** классификатор — 10 падений; изоляция — 6 падений; O6 —
  collection error (оракула нет); канарейка — collection error (модуля нет),
  плюс red-проверка через `git stash` модуля.
- **Verify:** `.venv/bin/python -m pytest tests/race tests/quality_gate -q -o addopts= -o pythonpath=`;
  живой стенд: `runner --only delivery-t1-project-persisted --report` → verify.
- **Observability:** `event=race_canary notify=…`, строка `canary[clean|bug]: …`,
  `WARN: run budget … exceeded`, `scenario crashed: …` в detail.

## 9. Practices

- Красная проба → зелёная: мутация в контейнере при чувствительности (TASK-0298,
  TASK-0299) — стандарт для новых оракулов.
- `flake` остаётся в `findings.json` и отчёте — шум не удаляем.
- Канарейка — недельно; провал разбирается как инцидент контура (§9 runbook).

## 10. Token economy

Добор выборки только при нарушении (не удорожает зелёную ночь); канарейка — две
короткие пробы внутри существующего джоба; тексты — код, без модели.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Порог скрывает редкий дефект (1/20) | недолов | `flake` виден в отчёте; порог пересматривается по данным, не на глаз |
| Бюджет маскирует непроверенное | ложное «чисто» | `outcome=budget_exhausted` + `skipped_hypotheses` + Telegram |
| Якорь мутанта устарел | канарейка «зелёная» впустую | `mutate` падает с кодом 2 и текстом «update the mutant» |
| Канарейка с `allow_failure` | красный джоб не блокирует | Telegram-сообщение о провале; статус джоба виден в пайплайне |

## 12. Definition of Done

- [x] AC с evidence (§7, §8).
- [x] Дизайн утверждён (ретро-фиксация: реализация предшествовала документу;
      approvals по каждой задаче 2026-12-02).
- [x] Тесты зелёные (178 в `tests/race`+`tests/quality_gate`), ruff clean.
- [x] Документация: runbook §4, таксономия, `PROJECT_STATUS.md`, задачи.
- [x] Секретов нет.
- [x] Многофакторный анализ (в задачах 0296–0299).
- [x] Рефакторинг: `runner.py` растёт — вынести `_judge`/классификатор при
      следующем росте (DESIGN §5).

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0296 | шумовой порог + авто-добор | — |
| TASK-0297 | таймаут попытки, изоляция, бюджет | 0296 |
| TASK-0298 | оракул O6 + проба персистентности | 0297 |
| TASK-0299 | недельная мутация-канарейка | 0298 |

## Design gate

- Level: feature
- Design: `design/DESIGN-0039-contour-trust.md`
- Red evidence: 10 / 6 падений, два collection error (§8)
- Open questions: 0
- Review: Dmitry 2026-12-02 — анализ P1 принят, работы выбраны по одной
- Approved: Dmitry 2026-12-02 — «Оформи шумовой порог отдельной задачей и
  сделай», «Оформи таймаут и изоляцию гипотез», «Оракул follow-up GET после
  2xx — давай», «Оформи недельную мутация-канарейку»
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval
