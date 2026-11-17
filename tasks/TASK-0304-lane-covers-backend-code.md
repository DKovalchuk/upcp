# TASK-0304 — `lane.py check` не покрывает `backend/**`: любая правка кода — «unowned»

**Spec:** — (механизм параллельной работы, TASK-0300)
**Design:** `## Micro-design` ниже
**Status:** backlog
**Level:** micro
**Branch:** —
**Created:** 2026-11-17
**Source:** TASK-0227 — `lane check` на реальной задаче дал 5 предупреждений «unowned path»

## Находка

`parallel/lanes.yaml` описывает `paths` дорожек только для своих
артефактов (`tests/race/**`, `tests/performance/**`, `parallel/**`,
`.qwen/**`, …). Продакшн-код и его тесты не принадлежат никому: правка
`backend/app/projects/service.py` (TASK-0227) дала `WARN … unowned path —
add it to a lane or to shared` — предупреждение, а не ошибку, поэтому
проверка «OK», но сигнал потерян: любая будущая правка кода выглядит
одинаково бесхозной, и предупреждение перестаёт что-либо значить.
Так же ведут себя `backend/tests/**` и сгенерированные `docs/contracts/**`.

## Micro-design

- Что: добавить в реестр явное владение для кода — либо секцию `shared`
  (`backend/app/**`, `backend/tests/**`, `docs/contracts/**`), либо
  отдельную дорожку `core`.
- Где: `parallel/lanes.yaml`, при необходимости `docs/ops/parallel-work.md`.
- Как проверить: `python scripts/lane.py check --base origin/develop` на
  ветке, меняющей `backend/app` и `docs/contracts`, — предупреждений
  «unowned» нет; чужой путь по-прежнему ловится ошибкой.

## Open question

`shared` даёт «edit only your lane's entry» и конфликты ожидаемы — верно
для кода? Если да, отдельная дорожка не нужна; если нет — `core` с
`paths: backend/app/**` и своим диапазоном номеров.

## Дополнено 2026-11-17 (из TASK-0223)

- `parallel/lanes.yaml` уже переведён в `shared` (TASK-0223: объявление
  слота/`extra_tasks` — часть взятия работы), но
  `docs/ops/parallel-work.md` §2 всё ещё перечисляет `shared` без него.
  Доки — этой дорожки: дописать `parallel/lanes.yaml` в список и строку про
  файл, которым владеют две дорожки (`tests/quality_gate/aggregate.py`
  объявлен и в race, и в perf).
