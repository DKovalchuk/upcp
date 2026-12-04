# TASK-0304 — `lane.py check` не покрывает `backend/**`: любая правка кода — «unowned»

**Spec:** — (механизм параллельной работы, TASK-0300)
**Design:** `## Design` ниже
**Status:** design
**Level:** standard
**Branch:** `feature/TASK-0304-lane-covers-backend`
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

## Design

Черновик 2026-11-17 предлагал либо `shared`, либо дорожку `core`; оба
варианта отклонены ниже (D1, «Альтернативы»).

### Текущее состояние (карта кода)

- `parallel/lanes.yaml`: `race` объявляет четыре файла `backend/**`
  (`app/delivery/{lifecycle,service,workflow}.py`,
  `tests/test_task_state_cas.py`), `platform` — `backend/tests/test_parallel_lanes.py`;
  остальные 308 файлов дерева `backend/**` не принадлежат никому.
- `scripts/lane.py`: `which_owns()` возвращает список владельцев, `classify()`
  на путь без владельца печатает `WARN … unowned path`; `Registry` знает
  `shared` и `neutral`, но не знает областей, где владелец обязателен.
- `backend/tests/test_parallel_lanes.py`: 25 контрактных тестов реестра и
  `classify`; `docs/ops/parallel-work.md` §2/§4 описывает поля и чтение вывода.

### Решения

**D1 — `backend/**` принадлежит `platform`** (папка-глоб). Platform уже
владеет `scripts/lane.py` и контрактом `backend/tests/test_parallel_lanes.py`,
у неё `stand: none` (не тянет общий стенд). Новая дорожка `core` потребовала
бы диапазон номеров, который наезжает на `extra_tasks` race 340/341 — лишняя
работа ради названия. Когда появится продуктовая дорожка со своим диапазоном,
она забирает папку, а `backend/**` у platform сужается — обычная правка
реестра (рецепт F).

**D2 — политика «папка даёт владельца по умолчанию, дорожка называет свои
файлы поимённо; совладение допустимо».** Дорожка, правящая файл в чужой
папке, добавляет этот файл в свои `paths` (так race владеет
`backend/app/delivery/*`). `which_owns` возвращает все совпадения, поэтому
`backend/app/delivery/service.py` принадлежит и platform (папка), и race
(файл): править может каждая из них, а `perf`, не объявившая файл, получает
`ERROR`. Приоритет «файл побеждает папку» сознательно **не** вводится: он
ломал бы уже существующее совладение `tests/quality_gate/aggregate.py`
(race + perf) и добавлял бы код без выигрыша. Цель — чтобы у каждой правки
бэкенда было имя в реестре, а не идеальная таксономия.

**D3 — новый ключ реестра `must_own: [backend/**]`:** путь без владельца в
такой области — `ERROR`, не `WARN`. Это и есть «молчание запрещено»: если
`backend/**` у platform однажды сузят или появится `backend/<newdir>`, гейт
покраснеет и попросит объявить путь. Текст:

```text
ERROR backend/<path>: unowned path in a must-own area (backend/**) — declare it
      in your lane or add a folder glob to parallel/lanes.yaml
```

Вне `must_own` поведение прежнее (`WARN`), поэтому `Makefile.unknown`,
`frontend/**` и прочие неразмеченные области не ломаются; расширение списка —
отдельное решение, не эта задача.

**D4 — `docs/contracts/**` тоже platform** (генерируется из `backend/app`,
иначе правка контрактов снова даёт «unowned»). В `must_own` не входит: это
артефакт, а не код.

**D5 — документация:** `docs/ops/parallel-work.md` — поле `must_own` в §2,
`parallel/lanes.yaml` в списке `shared` (хвост из «Дополнено 2026-11-17»),
новый §2a «Владение кодом» и рецепт «как читать ошибку и как добавить путь».

### AC ↔ тест

| AC | Чем проверено |
|---|---|
| AC1 `backend/app/projects/service.py` → только platform; `backend/app/delivery/service.py` → platform+race; `backend/tests/test_parallel_lanes.py` → только platform | `test_real_registry_gives_the_backend_tree_an_owner` |
| AC2 у каждого трекаемого файла `backend/**` есть владелец | `test_every_tracked_backend_file_has_an_owner` |
| AC3 unowned внутри `must_own` → ERROR с текстом; вне — WARN как раньше | `test_unowned_path_inside_a_must_own_area_is_an_error`, `…_outside_must_own_stays_a_warning`, `test_owned_paths_inside_must_own_are_silent` |
| AC4 реестр объявляет `must_own: [backend/**]` | `test_real_registry_declares_backend_as_must_own` |
| AC5 объявившая файл дорожка правит его без ошибки, чужая — ERROR | `test_a_domain_lane_may_edit_a_file_it_names_beside_the_folder_owner` |
| AC6 `lane.py check` на ветке зелёный, чужой путь ловится | evidence: команды в Stage log |
| AC7 доки обновлены | ревью diff `docs/ops/parallel-work.md` |

### Альтернативы

- **A. `shared`** (черновик): `shared` означает «правят все, конфликт ожидаем»
  и не даёт владельца для `check` — путь снова «ничей»; отклонено.
- **B. Дорожка `core`**: нужен свободный диапазон номеров, 340/341 уже заняты
  race; выигрыш только в названии; отклонено (D1).
- **C. Приоритет «файл побеждает папку»**: см. D2 — ломает совладение
  quality_gate; отклонено.

### Риски и откат

- **Риск:** platform становится дефолтной дорожкой для бэкенда, параллельные
  правки кода конфликтуют. Это и было фактическим состоянием — теперь оно
  названо; общий стенд не появляется (`stand: none`).
- **Откат:** убрать `must_own` и `backend/**` из platform — код читает
  отсутствующий ключ как пустой набор и возвращается к `WARN`.

## Design gate

Approved: Dmitry 2026-12-04 — «Давай добивать остатки» (выбран блок
«TASK-0304 + concurrency-оракул»).

## Дополнено 2026-11-17 (из TASK-0223)

- `parallel/lanes.yaml` уже переведён в `shared` (TASK-0223: объявление
  слота/`extra_tasks` — часть взятия работы), но
  `docs/ops/parallel-work.md` §2 всё ещё перечисляет `shared` без него.
  Доки — этой дорожки: дописать `parallel/lanes.yaml` в список и строку про
  файл, которым владеют две дорожки (`tests/quality_gate/aggregate.py`
  объявлен и в race, и в perf).
